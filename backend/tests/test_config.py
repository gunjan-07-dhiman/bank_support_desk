"""Settings come from environment variables; a wrong one is the likeliest Lambda failure."""

import json

from sqlalchemy.engine import make_url

from app.config import get_settings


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


def test_bedrock_region_defaults_to_the_aws_region():
    s = get_settings(environ={"AWS_REGION": "ap-south-1", "DRAFTER": "Bedrock"})
    assert (s.drafter, s.bedrock_region) == ("bedrock", "ap-south-1")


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
