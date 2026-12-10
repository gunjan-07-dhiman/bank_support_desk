"""All settings come from environment variables (see backend/.env.example).

Locally nothing needs to be set: the app uses SQLite and stand-in model/LLM.
On Lambda, the function's environment variables switch on the AWS services.
"""

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy.engine import URL


def _load_dotenv() -> None:
    """Read backend/.env if it exists (local development only)."""
    path = Path(__file__).resolve().parent.parent / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./local.db"
    classifier: str = "fake"  # onnx | fake | sagemaker
    onnx_model_dir: str = "../model/artifacts/onnx-int8"
    model_repo: str = ""  # Hugging Face repo with the model files, e.g. yourname/bank-desk-distilbert-int8
    hf_token: str = field(default="", repr=False)  # only for a private model repo
    sagemaker_endpoint: str = "bank-desk-bert"
    confidence_threshold: float = 0.5
    drafter: str = "fake"  # bedrock | fake
    aws_region: str = "ap-south-1"
    # gpt-oss-120b runs in-Region in Mumbai (no cross-region profile, so requests stay in ap-south-1)
    # and is on the faculty's list of allowed models.
    bedrock_region: str = "ap-south-1"
    bedrock_model_id: str = "openai.gpt-oss-120b-1:0"
    # Students can't create AWS keys, so on Vercel the backend reaches Bedrock through our Lambda function in
    # Mumbai (infra/bedrock_proxy/). With these two set, no BEDROCK_* key is needed.
    bedrock_proxy_url: str = ""
    bedrock_proxy_secret: str = field(default="", repr=False)
    # Only if someone gives us a key instead (the faculty, say).
    bedrock_access_key_id: str = ""
    bedrock_secret_access_key: str = field(default="", repr=False)
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])


def _database_url_from_secret(env, region: str, client=None) -> str:
    """Build the Postgres URL from the RDS password kept in Secrets Manager.

    URL.create escapes the password, so characters like @ : / # in it are safe.
    """
    if client is None:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "secretsmanager",
            region_name=region,
            config=Config(connect_timeout=5, read_timeout=10, retries={"total_max_attempts": 2}),
        )
    creds = json.loads(client.get_secret_value(SecretId=env("DB_SECRET_ARN"))["SecretString"])
    return URL.create(
        "postgresql+psycopg",
        username=creds["username"],
        password=creds["password"],
        host=env("DB_HOST") or creds.get("host"),
        port=int(env("DB_PORT") or creds.get("port") or 5432),
        database=env("DB_NAME") or creds.get("dbname") or "bankdesk",
        query={"sslmode": "require"},
    ).render_as_string(hide_password=False)


def get_settings(environ: Mapping[str, str] | None = None, secrets_client=None) -> Settings:
    """Read settings from `environ` (default: the process environment plus backend/.env)."""
    if environ is None:
        _load_dotenv()
        environ = os.environ
    env = environ.get
    region = env("AWS_REGION") or "ap-south-1"

    database_url = env("DATABASE_URL") or ""
    if not database_url and env("DB_SECRET_ARN"):
        database_url = _database_url_from_secret(env, region, secrets_client)
    if not database_url and env("VERCEL"):
        raise RuntimeError(
            "DATABASE_URL is not set. In this Vercel project open Storage, add Neon Postgres, then redeploy."
        )
    for plain in ("postgres://", "postgresql://"):
        if database_url.startswith(plain):
            database_url = "postgresql+psycopg://" + database_url[len(plain):]

    origins = [o.strip() for o in (env("CORS_ORIGINS") or "http://localhost:5173").split(",") if o.strip()]

    return Settings(
        database_url=database_url or "sqlite:///./local.db",
        classifier=(env("CLASSIFIER") or "fake").lower(),
        sagemaker_endpoint=env("SAGEMAKER_ENDPOINT") or "bank-desk-bert",
        onnx_model_dir=env("ONNX_MODEL_DIR") or "../model/artifacts/onnx-int8",
        model_repo=(env("MODEL_REPO") or "").strip(),
        hf_token=env("HF_TOKEN") or "",
        confidence_threshold=float(env("CONFIDENCE_THRESHOLD") or 0.5),
        drafter=(env("DRAFTER") or "fake").lower(),
        aws_region=region,
        bedrock_region=env("BEDROCK_REGION") or Settings.bedrock_region,
        bedrock_model_id=env("BEDROCK_MODEL_ID") or Settings.bedrock_model_id,
        bedrock_proxy_url=(env("BEDROCK_PROXY_URL") or "").strip(),
        bedrock_proxy_secret=(env("BEDROCK_PROXY_SECRET") or "").strip(),
        bedrock_access_key_id=(env("BEDROCK_ACCESS_KEY_ID") or "").strip(),
        bedrock_secret_access_key=(env("BEDROCK_SECRET_ACCESS_KEY") or "").strip(),
        cors_origins=origins,
    )
