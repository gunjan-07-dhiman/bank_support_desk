"""Upload model.tar.gz to S3 and create the SageMaker endpoint.

AWS STEP: this creates billable resources. Run it only when the runbook says so
(infra/aws-runbook.md, step 4), and delete the endpoint after the presentation:

    python model/deploy_endpoint.py --delete

Usage:
    pip install -r model/requirements-deploy.txt
    python model/deploy_endpoint.py \
        --bucket sagemaker-bank-desk-<yourname> \
        --role-arn arn:aws:iam::<account>:role/bank-desk-sagemaker-role \
        [--serverless]          # cheaper for the demo: scales to zero, slower first call
        [--instance-type ml.m5.large]
"""

import argparse
from pathlib import Path

import boto3

REGION = "ap-south-1"
ENDPOINT_NAME = "bank-desk-bert"
TAR_PATH = Path(__file__).resolve().parent / "artifacts" / "model.tar.gz"

# Hugging Face inference container on SageMaker. It installs code/requirements.txt
# (onnxruntime, tokenizers) at start-up and calls code/inference.py.
TRANSFORMERS_VERSION = "4.37.0"
PYTORCH_VERSION = "2.1.0"
PY_VERSION = "py310"


def upload(bucket: str) -> str:
    if not TAR_PATH.exists():
        raise SystemExit(f"{TAR_PATH} not found. Run: bash model/package_model.sh")
    key = "bank-desk/model.tar.gz"
    boto3.client("s3", region_name=REGION).upload_file(str(TAR_PATH), bucket, key)
    uri = f"s3://{bucket}/{key}"
    print("Uploaded", uri)
    return uri


def deploy(model_uri: str, role_arn: str, serverless: bool, instance_type: str) -> None:
    import sagemaker
    from sagemaker.huggingface import HuggingFaceModel
    from sagemaker.serverless import ServerlessInferenceConfig

    session = sagemaker.Session(boto_session=boto3.Session(region_name=REGION))
    model = HuggingFaceModel(
        model_data=model_uri,
        role=role_arn,
        transformers_version=TRANSFORMERS_VERSION,
        pytorch_version=PYTORCH_VERSION,
        py_version=PY_VERSION,
        sagemaker_session=session,
    )
    if serverless:
        model.deploy(
            endpoint_name=ENDPOINT_NAME,
            serverless_inference_config=ServerlessInferenceConfig(memory_size_in_mb=2048, max_concurrency=5),
        )
    else:
        model.deploy(endpoint_name=ENDPOINT_NAME, initial_instance_count=1, instance_type=instance_type)
    print(f"Endpoint '{ENDPOINT_NAME}' is in service.")


def delete() -> None:
    sm = boto3.client("sagemaker", region_name=REGION)
    config = sm.describe_endpoint(EndpointName=ENDPOINT_NAME)["EndpointConfigName"]
    models = [v["ModelName"] for v in sm.describe_endpoint_config(EndpointConfigName=config)["ProductionVariants"]]
    sm.delete_endpoint(EndpointName=ENDPOINT_NAME)
    sm.delete_endpoint_config(EndpointConfigName=config)
    for name in models:
        sm.delete_model(ModelName=name)
    print("Deleted endpoint, its config and model. Billing for the endpoint stops now.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bucket")
    parser.add_argument("--role-arn")
    parser.add_argument("--serverless", action="store_true")
    parser.add_argument("--instance-type", default="ml.m5.large")
    parser.add_argument("--delete", action="store_true")
    args = parser.parse_args()

    if args.delete:
        delete()
    else:
        if not (args.bucket and args.role_arn):
            parser.error("--bucket and --role-arn are required")
        deploy(upload(args.bucket), args.role_arn, args.serverless, args.instance_type)
