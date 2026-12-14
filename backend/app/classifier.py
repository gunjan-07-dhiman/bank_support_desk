"""Sorting a message into one of the 77 query types.

Three interchangeable classifiers, chosen with the CLASSIFIER setting:
  onnx       the fine-tuned DistilBERT (8-bit ONNX) run inside the backend - what we deploy
  fake       keyword rules, for building screens before the model exists
  sagemaker  the same model on a SageMaker endpoint (the full-AWS option C, not used)
"""

import json
import os
import shutil
import tempfile
import threading
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

MODEL_FILES = ("model.onnx", "tokenizer.json", "labels.json")  # what the training notebook writes
HF_FILE_URL = "https://huggingface.co/{repo}/resolve/main/{name}"


@dataclass
class Prediction:
    label: str
    confidence: float


class Classifier(Protocol):
    name: str

    def predict(self, text: str) -> Prediction: ...


class FakeClassifier:
    """Not a model. Gives the screens something sensible before BERT is deployed."""

    name = "fake"
    RULES = [
        (("lost", "stolen"), "lost_or_stolen_card"),
        (("arrive", "delivery", "hasn't come", "not received my card"), "card_arrival"),
        (("pin",), "change_pin"),
        (("refund",), "request_refund"),
        (("transfer", "sent money"), "failed_transfer"),
        (("top up", "top-up", "topup"), "top_up_failed"),
        (("identity", "verify"), "verify_my_identity"),
        (("declined",), "declined_card_payment"),
        (("exchange", "rate"), "exchange_rate"),
        (("fee", "charged"), "card_payment_fee_charged"),
    ]

    def predict(self, text: str) -> Prediction:
        lowered = text.lower()
        for words, label in self.RULES:
            if any(w in lowered for w in words):
                return Prediction(label=label, confidence=0.8)
        return Prediction(label="card_not_working", confidence=0.3)


class SageMakerClassifier:
    """Calls the SageMaker endpoint. Expects {"label": ..., "score": ...} back
    (see model/sagemaker/code/inference.py)."""

    name = "sagemaker"

    def __init__(self, endpoint_name: str, region: str = "ap-south-1", client=None):
        if client is None:
            import boto3
            from botocore.config import Config

            # A serverless endpoint waking up can take ~10-20 s; after 20 s we give up and
            # the message goes to a person instead (see create_message in main.py).
            client = boto3.client(
                "sagemaker-runtime",
                region_name=region,
                config=Config(connect_timeout=3, read_timeout=20, retries={"total_max_attempts": 1}),
            )
        self.client = client
        self.endpoint_name = endpoint_name

    def predict(self, text: str) -> Prediction:
        response = self.client.invoke_endpoint(
            EndpointName=self.endpoint_name,
            ContentType="application/json",
            Accept="application/json",
            Body=json.dumps({"inputs": text}),
        )
        result = json.loads(response["Body"].read())
        return Prediction(label=result["label"], confidence=float(result["score"]))


def ensure_model_files(model_dir: str, repo: str = "", token: str = "", cache_dir: Path | None = None) -> Path:
    """Return a folder that holds the three model files.

    On a laptop they are in model_dir. On Vercel they are downloaded once from the
    Hugging Face Hub repo MODEL_REPO into a temporary folder.
    """
    local = Path(model_dir)
    if all((local / name).is_file() for name in MODEL_FILES):
        return local
    if not repo:
        raise FileNotFoundError(f"Model files not found in {local}, and MODEL_REPO is not set")
    folder = Path(cache_dir) if cache_dir else Path(tempfile.gettempdir()) / "bank-desk-model"
    folder.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        final = folder / name
        if final.is_file():
            continue
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        request = urllib.request.Request(HF_FILE_URL.format(repo=repo, name=name), headers=headers)
        partial = folder / f"{name}.{uuid.uuid4().hex}.part"
        try:
            with urllib.request.urlopen(request, timeout=60) as response, open(partial, "wb") as out:
                shutil.copyfileobj(response, out)
            os.replace(partial, final)  # the file appears only once it is complete
        finally:
            partial.unlink(missing_ok=True)
    return folder


class OnnxClassifier:
    """Runs the 8-bit ONNX DistilBERT inside the backend, with onnxruntime + tokenizers.

    Nothing is loaded at start-up: the model is loaded (and downloaded if needed) when
    the first message arrives. If that fails, the API keeps the message as "unclassified".
    """

    name = "onnx"

    def __init__(self, model_dir: str, repo: str = "", token: str = "", max_length: int = 64):
        self.model_dir, self.repo, self.token, self.max_length = model_dir, repo, token, max_length
        self.session = None
        self._lock = threading.Lock()  # two first messages at once load the model only once

    def _load(self) -> None:
        with self._lock:
            if self.session is not None:
                return
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer

            folder = ensure_model_files(self.model_dir, self.repo, self.token)
            tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
            tokenizer.enable_truncation(max_length=self.max_length)
            tokenizer.no_padding()
            session = ort.InferenceSession(str(folder / "model.onnx"), providers=["CPUExecutionProvider"])
            self.np, self.tokenizer = np, tokenizer
            self.labels = json.loads((folder / "labels.json").read_text())
            self.input_names = {i.name for i in session.get_inputs()}
            self.session = session  # set last: from here on the model counts as loaded

    def predict(self, text: str) -> Prediction:
        self._load()
        np = self.np
        enc = self.tokenizer.encode(text)
        feeds = {
            "input_ids": np.array([enc.ids], dtype=np.int64),
            "attention_mask": np.array([enc.attention_mask], dtype=np.int64),
        }
        feeds = {k: v for k, v in feeds.items() if k in self.input_names}
        logits = self.session.run(None, feeds)[0][0]
        probs = np.exp(logits - logits.max())
        probs /= probs.sum()
        best = int(probs.argmax())
        return Prediction(label=self.labels[best], confidence=float(probs[best]))


def build_classifier(settings) -> Classifier:
    if settings.classifier == "sagemaker":
        return SageMakerClassifier(settings.sagemaker_endpoint, settings.aws_region)
    if settings.classifier == "onnx":
        return OnnxClassifier(settings.onnx_model_dir, settings.model_repo, settings.hf_token)
    return FakeClassifier()
