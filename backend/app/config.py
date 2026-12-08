"""All settings come from environment variables (see backend/.env.example).

Locally nothing needs to be set: the app uses SQLite and stand-in model/LLM.
On Lambda, the function's environment variables switch on the AWS services.
"""

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote_plus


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
    classifier: str = "fake"  # fake | sagemaker | onnx
    sagemaker_endpoint: str = "bank-desk-bert"
    onnx_model_dir: str = "../model/artifacts/onnx-int8"
    confidence_threshold: float = 0.5
    drafter: str = "fake"  # fake | bedrock
    aws_region: str = "ap-south-1"
    bedrock_region: str = "ap-south-1"
    bedrock_model_id: str = "meta.llama3-3-70b-instruct-v1:0"
    cors_origins: list[str] = field(default_factory=lambda: ["http://localhost:5173"])


def _database_url_from_secret(secret_arn: str, host: str, port: str, name: str, region: str) -> str:
    """Build the Postgres URL from the RDS password kept in Secrets Manager."""
    import boto3

    secret = boto3.client("secretsmanager", region_name=region).get_secret_value(SecretId=secret_arn)
    creds = json.loads(secret["SecretString"])
    user = quote_plus(creds["username"])
    password = quote_plus(creds["password"])
    host = creds.get("host", host)
    return f"postgresql+psycopg://{user}:{password}@{host}:{port}/{name}?sslmode=require"


def get_settings() -> Settings:
    _load_dotenv()
    env = os.environ.get
    region = env("AWS_REGION") or "ap-south-1"

    database_url = env("DATABASE_URL") or ""
    if not database_url and env("DB_SECRET_ARN"):
        database_url = _database_url_from_secret(
            env("DB_SECRET_ARN"), env("DB_HOST", ""), env("DB_PORT") or "5432", env("DB_NAME") or "bankdesk", region
        )
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]

    origins = [o.strip() for o in (env("CORS_ORIGINS") or "http://localhost:5173").split(",") if o.strip()]

    return Settings(
        database_url=database_url or "sqlite:///./local.db",
        classifier=(env("CLASSIFIER") or "fake").lower(),
        sagemaker_endpoint=env("SAGEMAKER_ENDPOINT") or "bank-desk-bert",
        onnx_model_dir=env("ONNX_MODEL_DIR") or "../model/artifacts/onnx-int8",
        confidence_threshold=float(env("CONFIDENCE_THRESHOLD") or 0.5),
        drafter=(env("DRAFTER") or "fake").lower(),
        aws_region=region,
        bedrock_region=env("BEDROCK_REGION") or region,
        bedrock_model_id=env("BEDROCK_MODEL_ID") or "meta.llama3-3-70b-instruct-v1:0",
        cors_origins=origins,
    )
