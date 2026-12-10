"""Settings come from environment variables; a wrong one is the likeliest Lambda failure."""

import json

import pytest
from sqlalchemy.engine import make_url

from app.config import Settings, get_settings


def test_defaults_need_no_aws():
    s = get_settings(environ={})
    assert s.database_url == "sqlite:///./local.db"
    assert (s.classifier, s.drafter) == ("fake", "fake")
    assert s.cors_origins == ["http://localhost:5173"]


def test_plain_postgres_urls_use_the_psycopg_driver():
    s = get_settings(environ={"DATABASE_URL": "postgres://u:p@db.example.internal:5432/bankdesk"})
    assert s.database_url == "postgresql+psycopg://u:p@db.example.internal:5432/bankdesk"


def test_cors_origins_are_split_on_commas():
    s = get_settings(environ={"CORS_ORIGINS": "https://bank-desk.vercel.app, http://localhost:5173 ,"})
    assert s.cors_origins == ["https://bank-desk.vercel.app", "http://localhost:5173"]


def test_bedrock_defaults_to_gpt_oss_120b_inside_mumbai_whatever_the_aws_region():
    # gpt-oss-120b runs in-Region in Mumbai, so requests never leave ap-south-1. It is also on the
    # faculty's list of allowed models (tapmi-guardrails), unlike Llama and Mistral.
    # Vercel sets AWS_REGION by itself; it must not change where Bedrock is called.
    s = get_settings(environ={"AWS_REGION": "us-east-1", "DRAFTER": "Bedrock"})
    assert s.drafter == "bedrock"
    assert (s.bedrock_region, s.bedrock_model_id) == ("ap-south-1", "openai.gpt-oss-120b-1:0")
    assert (Settings().bedrock_region, Settings().bedrock_model_id) == (s.bedrock_region, s.bedrock_model_id)


def test_model_and_bedrock_key_settings_are_read_and_secrets_never_printed():
    s = get_settings(environ={
        "CLASSIFIER": "onnx", "MODEL_REPO": "someone/bank-desk-model", "HF_TOKEN": "hf_secret",
        "BEDROCK_ACCESS_KEY_ID": "AKIAEXAMPLE", "BEDROCK_SECRET_ACCESS_KEY": "very-secret",
    })
    assert (s.classifier, s.model_repo, s.hf_token) == ("onnx", "someone/bank-desk-model", "hf_secret")
    assert (s.bedrock_access_key_id, s.bedrock_secret_access_key) == ("AKIAEXAMPLE", "very-secret")
    assert "very-secret" not in repr(s) and "hf_secret" not in repr(s)


def test_bedrock_function_settings_are_read_and_the_secret_never_printed():
    # Students can't create AWS keys, so on Vercel Bedrock is reached through our Lambda function in Mumbai.
    s = get_settings(environ={
        "DRAFTER": "bedrock",
        "BEDROCK_PROXY_URL": " https://abc.lambda-url.ap-south-1.on.aws/ ",
        "BEDROCK_PROXY_SECRET": "proxy-secret-123 ",
    })
    assert s.bedrock_proxy_url == "https://abc.lambda-url.ap-south-1.on.aws/"
    assert s.bedrock_proxy_secret == "proxy-secret-123"
    assert "proxy-secret-123" not in repr(s)
    assert (Settings().bedrock_proxy_url, Settings().bedrock_proxy_secret) == ("", "")


def test_on_vercel_a_missing_database_gives_a_clear_error():
    with pytest.raises(RuntimeError, match="Neon"):
        get_settings(environ={"VERCEL": "1"})


class StubSecretsManager:
    def __init__(self, secret):
        self.secret = secret
        self.asked = []

    def get_secret_value(self, SecretId):
        self.asked.append(SecretId)
        return {"SecretString": json.dumps(self.secret)}


def test_database_url_is_built_from_the_rds_secret_even_with_odd_characters():
    secrets = StubSecretsManager({"username": "bankdesk_admin", "password": "p@ss:w/rd#1?"})

    s = get_settings(
        environ={"DB_SECRET_ARN": "arn:aws:secretsmanager:secret", "DB_HOST": "db.example.internal",
                 "DB_NAME": "bankdesk"},
        secrets_client=secrets,
    )

    assert secrets.asked == ["arn:aws:secretsmanager:secret"]
    url = make_url(s.database_url)
    assert url.drivername == "postgresql+psycopg"
    assert (url.username, url.password) == ("bankdesk_admin", "p@ss:w/rd#1?")
    assert (url.host, url.port, url.database) == ("db.example.internal", 5432, "bankdesk")
    assert url.query["sslmode"] == "require"
