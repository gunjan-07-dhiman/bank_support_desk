"""Bank Support Desk: the backend's way to Amazon Bedrock, as an AWS Lambda function in Mumbai.

Students can't create AWS access keys in the course account, so the backend on Vercel has none. Instead it
sends its Bedrock Converse request to this function's URL, with a shared secret in the x-proxy-secret header.
The function's role may call one model in Mumbai. It sends back the reply without the model's reasoning.

Settings (the function's environment variables):
  PROXY_SECRET  required: a long random string; the backend sends the same one (BEDROCK_PROXY_SECRET)
  MODEL_ID      optional: the only model this function calls, default openai.gpt-oss-120b-1:0

Runtime Python 3.13; boto3 comes with it, so this one file is the whole function.
How to deploy it from CloudShell: infra/deploy.md, step 3.
"""

import base64
import hmac
import json
import os

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

DEFAULT_MODEL_ID = "openai.gpt-oss-120b-1:0"
MAX_TOKENS = 2000  # as in the backend: room for gpt-oss's reasoning plus a short reply
MAX_REQUEST_CHARS = 20_000  # a draft request is about 2,000 characters, an evaluation request about 3,000

_bedrock = None


def bedrock_client():
    global _bedrock
    if _bedrock is None:
        _bedrock = boto3.client(
            "bedrock-runtime",
            region_name=os.environ.get("AWS_REGION", "ap-south-1"),
            # One attempt with a 40 s limit, as in the backend; the function itself stops at 45 s.
            config=Config(connect_timeout=3, read_timeout=40, retries={"total_max_attempts": 1}),
        )
    return _bedrock


def answer(status: int, body: dict) -> dict:
    return {"statusCode": status, "headers": {"content-type": "application/json"}, "body": json.dumps(body)}


def lambda_handler(event, context, bedrock=None):
    expected = os.environ.get("PROXY_SECRET", "")
    given = (event.get("headers") or {}).get("x-proxy-secret", "")
    if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
        return answer(403, {"error": "missing or wrong x-proxy-secret header"})

    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        body = base64.b64decode(body).decode("utf-8", errors="replace")
    if len(body) > MAX_REQUEST_CHARS:
        return answer(413, {"error": f"request longer than {MAX_REQUEST_CHARS} characters"})

    model_id = os.environ.get("MODEL_ID") or DEFAULT_MODEL_ID
    try:
        request = json.loads(body)
        system, messages = request["system"], request["messages"]
        config = request.get("inferenceConfig") or {}
        max_tokens = min(int(config.get("maxTokens", MAX_TOKENS)), MAX_TOKENS)
        temperature = float(config.get("temperature", 0.2))
        wanted_model = request.get("modelId", model_id)
    except (ValueError, KeyError, TypeError, AttributeError):
        return answer(400, {"error": "send a Bedrock Converse request as JSON: system, messages, inferenceConfig"})
    if wanted_model != model_id:
        return answer(400, {"error": f"this function only calls {model_id}"})

    try:
        response = (bedrock or bedrock_client()).converse(
            modelId=model_id,
            system=system,
            messages=messages,
            inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
        )
    except ClientError as exc:  # AccessDeniedException, ThrottlingException, ValidationException, ...
        error = exc.response.get("Error", {})
        return answer(502, {"error": f"{error.get('Code')}: {error.get('Message')}"})
    except BotoCoreError as exc:  # no answer in time, or no connection
        return answer(504, {"error": f"{type(exc).__name__}: {exc}"})

    # Only the reply goes back. The model's reasoning stays here: it isn't part of the reply.
    content = [block for block in response["output"]["message"]["content"] if "text" in block]
    return answer(200, {
        "output": {"message": {"role": "assistant", "content": content}},
        "stopReason": response.get("stopReason"),
        "usage": response.get("usage"),
    })
