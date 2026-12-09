import io
import json

from app.classifier import FakeClassifier, SageMakerClassifier


class StubSageMakerRuntime:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def invoke_endpoint(self, **kwargs):
        self.requests.append(kwargs)
        return {"Body": io.BytesIO(json.dumps(self.payload).encode())}


def test_sagemaker_classifier_sends_text_and_reads_label():
    runtime = StubSageMakerRuntime({"label": "failed_transfer", "score": 0.88})
    clf = SageMakerClassifier(endpoint_name="bank-desk-bert", client=runtime)

    pred = clf.predict("My transfer failed")

    assert pred.label == "failed_transfer"
    assert pred.confidence == 0.88
    sent = runtime.requests[0]
    assert sent["EndpointName"] == "bank-desk-bert"
    assert sent["ContentType"] == "application/json"
    assert json.loads(sent["Body"]) == {"inputs": "My transfer failed"}


def test_fake_classifier_returns_a_real_label():
    pred = FakeClassifier().predict("I lost my card yesterday")
    assert pred.label == "lost_or_stolen_card"
    assert 0 <= pred.confidence <= 1


# ---------- the real model running inside the backend (Vercel) ----------

import numpy as np  # noqa: E402
import onnx  # noqa: E402
import pytest  # noqa: E402
from onnx import TensorProto, helper, numpy_helper  # noqa: E402
from tokenizers import Tokenizer, models, pre_tokenizers, processors  # noqa: E402

from app.classifier import MODEL_FILES, OnnxClassifier, ensure_model_files  # noqa: E402
from app.labels import LABELS  # noqa: E402

WINNER = 3  # the tiny test model always picks LABELS[3]


def write_tiny_model(folder):
    """A 3-file model folder shaped exactly like the notebook's output, but tiny:
    it reads input_ids and attention_mask and always scores LABELS[WINNER] highest."""
    bias = np.zeros((1, len(LABELS)), dtype=np.float32)
    bias[0, WINNER] = 5.0
    nodes = [
        helper.make_node("Cast", ["input_ids"], ["ids_f"], to=TensorProto.FLOAT),
        helper.make_node("Cast", ["attention_mask"], ["mask_f"], to=TensorProto.FLOAT),
        helper.make_node("Add", ["ids_f", "mask_f"], ["both"]),
        helper.make_node("ReduceSum", ["both"], ["total"], keepdims=1),
        helper.make_node("Mul", ["total", "zero"], ["nothing"]),
        helper.make_node("Add", ["bias", "nothing"], ["logits"]),
    ]
    graph = helper.make_graph(
        nodes, "tiny",
        [helper.make_tensor_value_info("input_ids", TensorProto.INT64, [1, None]),
         helper.make_tensor_value_info("attention_mask", TensorProto.INT64, [1, None])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [1, len(LABELS)])],
        initializer=[numpy_helper.from_array(bias, "bias"),
                     numpy_helper.from_array(np.zeros((1, 1), np.float32), "zero")],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    model.ir_version = 8
    onnx.save(model, str(folder / "model.onnx"))

    vocab = {"[PAD]": 0, "[UNK]": 1, "[CLS]": 2, "[SEP]": 3, "my": 4, "card": 5}
    tok = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.post_processor = processors.TemplateProcessing(single="[CLS] $A [SEP]",
                                                       special_tokens=[("[CLS]", 2), ("[SEP]", 3)])
    tok.save(str(folder / "tokenizer.json"))
    (folder / "labels.json").write_text(json.dumps(LABELS))
    return folder


def test_onnx_classifier_runs_the_model_files(tmp_path):
    clf = OnnxClassifier(str(write_tiny_model(tmp_path)))

    pred = clf.predict("my card has not arrived " * 40)  # longer than 64 tokens: truncated, not an error

    assert pred.label == LABELS[WINNER]
    assert pred.confidence == pytest.approx(np.exp(5) / (np.exp(5) + len(LABELS) - 1), rel=1e-4)


def test_onnx_classifier_loads_nothing_until_the_first_message(tmp_path):
    clf = OnnxClassifier(str(tmp_path / "missing"))  # no files and no MODEL_REPO: still starts

    with pytest.raises(FileNotFoundError, match="MODEL_REPO"):
        clf.predict("hello")  # the API turns this into an "unclassified" message


class FakeHub:
    """Stands in for huggingface.co: serves files from a folder and records requests."""

    def __init__(self, folder, fail_on=None):
        self.folder, self.fail_on, self.requests = folder, fail_on, []

    def urlopen(self, request, timeout=None):
        self.requests.append(request)
        name = request.full_url.rsplit("/", 1)[1]
        if name == self.fail_on:
            raise OSError("connection reset")
        return io.BytesIO((self.folder / name).read_bytes())


def test_model_files_are_downloaded_once_from_the_hugging_face_hub(tmp_path, monkeypatch):
    (tmp_path / "hub").mkdir()
    hub = FakeHub(write_tiny_model(tmp_path / "hub"))
    monkeypatch.setattr("urllib.request.urlopen", hub.urlopen)
    cache = tmp_path / "cache"

    folder = ensure_model_files(str(tmp_path / "not-here"), repo="someone/bank-desk-model", cache_dir=cache)
    ensure_model_files(str(tmp_path / "not-here"), repo="someone/bank-desk-model", cache_dir=cache)

    assert folder == cache
    assert sorted(p.name for p in cache.iterdir()) == sorted(MODEL_FILES)
    assert [r.full_url for r in hub.requests] == [
        f"https://huggingface.co/someone/bank-desk-model/resolve/main/{name}" for name in MODEL_FILES
    ]  # the second call found the files and downloaded nothing
    assert all(r.get_header("Authorization") is None for r in hub.requests)  # public repo: no token sent
    assert OnnxClassifier(str(folder)).predict("my card").label == LABELS[WINNER]


def test_a_private_repo_gets_the_token(tmp_path, monkeypatch):
    hub = FakeHub(write_tiny_model(tmp_path))
    monkeypatch.setattr("urllib.request.urlopen", hub.urlopen)

    ensure_model_files(str(tmp_path / "x"), repo="someone/private", token="hf_secret", cache_dir=tmp_path / "c")

    assert hub.requests[0].get_header("Authorization") == "Bearer hf_secret"


def test_a_failed_download_leaves_no_half_written_file(tmp_path, monkeypatch):
    hub = FakeHub(write_tiny_model(tmp_path), fail_on="tokenizer.json")
    monkeypatch.setattr("urllib.request.urlopen", hub.urlopen)
    cache = tmp_path / "cache"

    with pytest.raises(OSError):
        ensure_model_files(str(tmp_path / "x"), repo="someone/repo", cache_dir=cache)

    assert sorted(p.name for p in cache.iterdir()) == ["model.onnx"]  # nothing partial left behind
