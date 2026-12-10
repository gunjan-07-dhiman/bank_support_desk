"""The deploy files must match the settings: Bedrock in Mumbai, the backend on Vercel in Mumbai."""

import json
from pathlib import Path

from app.config import Settings

BACKEND = Path(__file__).resolve().parent.parent
REPO = BACKEND.parent


def test_bedrock_key_may_only_call_the_default_model_in_mumbai():
    policy = json.loads((REPO / "infra" / "bedrock-user-policy.json").read_text())
    s = Settings()

    [statement] = policy["Statement"]
    assert statement["Effect"] == "Allow"
    assert statement["Action"] == "bedrock:InvokeModel"
    assert statement["Resource"] == f"arn:aws:bedrock:{s.bedrock_region}::foundation-model/{s.bedrock_model_id}"


def test_vercel_runs_the_backend_in_mumbai():
    config = json.loads((BACKEND / "vercel.json").read_text())
    assert config["regions"] == ["bom1"]
