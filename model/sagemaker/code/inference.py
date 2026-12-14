"""SageMaker inference handler for the 8-bit ONNX DistilBERT.

SageMaker unpacks model.tar.gz into model_dir:
    model_dir/model.onnx         8-bit model from the training notebook
    model_dir/tokenizer.json
    model_dir/labels.json        the 77 query types, in model order
    model_dir/code/inference.py  this file
    model_dir/code/requirements.txt

Request:  {"inputs": "My card hasn't arrived"}
Response: {"label": "card_arrival", "score": 0.97, "top_k": [{"label": ..., "score": ...}, ...]}
"""

import json
import os

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

MAX_LENGTH = 64


def model_fn(model_dir, context=None):
    session = ort.InferenceSession(os.path.join(model_dir, "model.onnx"), providers=["CPUExecutionProvider"])
    tokenizer = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
    tokenizer.enable_truncation(max_length=MAX_LENGTH)
    tokenizer.no_padding()
    with open(os.path.join(model_dir, "labels.json")) as f:
        labels = json.load(f)
    input_names = {i.name for i in session.get_inputs()}
    return {"session": session, "tokenizer": tokenizer, "labels": labels, "input_names": input_names}


def input_fn(input_data, content_type, context=None):
    if isinstance(input_data, (bytes, bytearray)):
        input_data = input_data.decode("utf-8")
    if content_type == "application/json":
        return json.loads(input_data)
    return {"inputs": input_data}  # plain text


def _predict_one(text, model):
    enc = model["tokenizer"].encode(text)
    feeds = {
        "input_ids": np.array([enc.ids], dtype=np.int64),
        "attention_mask": np.array([enc.attention_mask], dtype=np.int64),
    }
    feeds = {k: v for k, v in feeds.items() if k in model["input_names"]}
    logits = model["session"].run(None, feeds)[0][0]
    probs = np.exp(logits - logits.max())
    probs /= probs.sum()
    top = np.argsort(probs)[::-1][:3]
    labels = model["labels"]
    return {
        "label": labels[int(top[0])],
        "score": float(probs[top[0]]),
        "top_k": [{"label": labels[int(i)], "score": float(probs[i])} for i in top],
    }


def predict_fn(data, model, context=None):
    inputs = data["inputs"] if isinstance(data, dict) else data
    if isinstance(inputs, list):
        return [_predict_one(t, model) for t in inputs]
    return _predict_one(inputs, model)


def output_fn(prediction, accept, context=None):
    return json.dumps(prediction)
