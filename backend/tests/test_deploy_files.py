"""The deploy files must match the settings: Bedrock in Mumbai, the backend on Vercel in Mumbai."""

import importlib.util
import json
from pathlib import Path

from app.config import Settings

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent


def test_bedrock_policy_allows_only_the_default_model_in_mumbai():
    # The role of our Lambda function gets this policy (infra/deploy.md, step 3).
    policy = json.loads((REPO / "infra" / "bedrock-invoke-policy.json").read_text())
    s = Settings()

    [statement] = policy["Statement"]
    assert statement["Effect"] == "Allow"
    assert statement["Action"] == "bedrock:InvokeModel"
    assert statement["Resource"] == f"arn:aws:bedrock:{s.bedrock_region}::foundation-model/{s.bedrock_model_id}"


def test_the_lambda_function_calls_the_same_model_as_the_backend():
    spec = importlib.util.spec_from_file_location("bedrock_proxy_function",
                                                  REPO / "infra" / "bedrock_proxy" / "lambda_function.py")
    function = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(function)

    assert function.DEFAULT_MODEL_ID == Settings().bedrock_model_id


def test_vercel_runs_the_backend_in_mumbai():
    config = json.loads((BACKEND / "vercel.json").read_text())
    assert config["regions"] == ["bom1"]
