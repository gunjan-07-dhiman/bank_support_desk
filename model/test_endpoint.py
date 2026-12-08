"""Send a few made-up messages to the SageMaker endpoint and print the labels.

    python model/test_endpoint.py
    python model/test_endpoint.py --local model/artifacts/onnx-int8   # no AWS: run the file on your laptop
"""

import argparse
import json
import time

SAMPLES = [
    "My new card still hasn't arrived and it's been ten days.",
    "I think someone stole my card, what do I do?",
    "Why was I charged a fee for taking out cash?",
    "The money I sent to my friend never reached them.",
    "How do I change my PIN?",
]


def via_endpoint(text: str) -> dict:
    import boto3

    runtime = boto3.client("sagemaker-runtime", region_name="ap-south-1")
    response = runtime.invoke_endpoint(
        EndpointName="bank-desk-bert", ContentType="application/json", Body=json.dumps({"inputs": text})
    )
    return json.loads(response["Body"].read())


def via_local(model_dir: str):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parent / "sagemaker" / "code"))
    import inference

    model = inference.model_fn(model_dir)
    return lambda text: inference.predict_fn({"inputs": text}, model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", help="folder with model.onnx, tokenizer.json, labels.json")
    args = parser.parse_args()
    predict = via_local(args.local) if args.local else via_endpoint

    for text in SAMPLES:
        start = time.perf_counter()
        result = predict(text)
        ms = (time.perf_counter() - start) * 1000
        print(f"{result['label']:<40} {result['score']:.2f}  {ms:6.0f} ms  {text}")
