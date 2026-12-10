"""Bedrock through our Lambda function in Mumbai: the function itself, and the backend's side of it.

Students can't create AWS keys in the course account, so the backend on Vercel has none. It sends its
Bedrock Converse request to the function's URL with a shared secret; the function's role may call the model.
No test talks to AWS: Bedrock and the network are stand-ins.
"""

import base64
import importlib.util
import io
import json
import urllib.error
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from app.config import Settings
from app.drafter import MAX_TOKENS, BedrockDrafter, BedrockProxy, build_drafter

FUNCTION_FILE = Path(__file__).resolve().parents[2] / "infra" / "bedrock_proxy" / "lambda_function.py"
SECRET = "test-secret-0123456789"


@pytest.fixture
def function(monkeypatch):
    """The Lambda function's code, loaded the way Lambda loads it, with its secret set."""
    spec = importlib.util.spec_from_file_location("bedrock_proxy_function", FUNCTION_FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setenv("PROXY_SECRET", SECRET)
    monkeypatch.delenv("MODEL_ID", raising=False)
    return module


class StubBedrock:
    """Answers like gpt-oss through Converse: its reasoning first, then the reply."""

    def __init__(self, error=None):
        self.requests = []
        self.error = error

    def converse(self, **request):
        self.requests.append(request)
        if self.error:
            raise self.error
        return {
            "output": {"message": {"role": "assistant", "content": [
                {"reasoningContent": {"reasoningText": {"text": "A lost card. Block it first."}}},
                {"text": "We have blocked your card. A new one is on its way."},
            ]}},
            "stopReason": "end_turn",
            "usage": {"inputTokens": 50, "outputTokens": 40, "totalTokens": 90},
            "ResponseMetadata": {"HTTPStatusCode": 200},
        }


def converse_request(**changes) -> dict:
    """What BedrockDrafter sends."""
    request = {
        "modelId": "openai.gpt-oss-120b-1:0",
        "system": [{"text": "You are a bank agent."}],
        "messages": [{"role": "user", "content": [{"text": "I lost my card on the bus."}]}],
        "inferenceConfig": {"maxTokens": MAX_TOKENS, "temperature": 0.2},
    }
    return {**request, **changes}


def url_event(body, secret=SECRET, base64_body=False) -> dict:
    """A request to the function's URL, as Lambda hands it over (header names in lower case)."""
    text = body if isinstance(body, str) else json.dumps(body)
    headers = {"content-type": "application/json"}
    if secret is not None:
        headers["x-proxy-secret"] = secret
    if base64_body:
        text = base64.b64encode(text.encode()).decode()
    return {"headers": headers, "body": text, "isBase64Encoded": base64_body}


def call(function, event, bedrock) -> tuple[int, dict]:
    result = function.lambda_handler(event, None, bedrock=bedrock)
    return result["statusCode"], json.loads(result["body"])


def test_function_calls_the_model_and_sends_back_only_the_reply_text(function):
    bedrock = StubBedrock()

    status, body = call(function, url_event(converse_request()), bedrock)

    assert status == 200
    assert body["output"]["message"]["content"] == [{"text": "We have blocked your card. A new one is on its way."}]
    assert body["stopReason"] == "end_turn"
    [sent] = bedrock.requests
    assert sent["modelId"] == "openai.gpt-oss-120b-1:0"
    assert sent["system"] == [{"text": "You are a bank agent."}]
    assert sent["messages"] == [{"role": "user", "content": [{"text": "I lost my card on the bus."}]}]
    assert sent["inferenceConfig"] == {"maxTokens": MAX_TOKENS, "temperature": 0.2}


@pytest.mark.parametrize("secret", [None, "", "wrong-secret", "tëst-secret"])
def test_function_refuses_a_missing_or_wrong_secret(function, secret):
    bedrock = StubBedrock()

    status, body = call(function, url_event(converse_request(), secret=secret), bedrock)

    assert status == 403
    assert "x-proxy-secret" in body["error"]
    assert bedrock.requests == []


def test_function_refuses_everyone_when_its_own_secret_is_not_set(function, monkeypatch):
    monkeypatch.delenv("PROXY_SECRET")
    bedrock = StubBedrock()

    status, _ = call(function, url_event(converse_request(), secret=""), bedrock)

    assert status == 403
    assert bedrock.requests == []


def test_function_only_calls_its_own_model_and_caps_the_length(function):
    bedrock = StubBedrock()

    other_model = call(function, url_event(converse_request(modelId="global.anthropic.claude-haiku-5-5")), bedrock)
    long_answer = call(function, url_event(converse_request(inferenceConfig={"maxTokens": 50_000})), bedrock)

    assert other_model[0] == 400 and "openai.gpt-oss-120b-1:0" in other_model[1]["error"]
    assert long_answer[0] == 200
    [sent] = bedrock.requests  # only the second request reached the model
    assert sent["inferenceConfig"]["maxTokens"] == MAX_TOKENS


@pytest.mark.parametrize("body", ["not json", "[]", json.dumps({"system": []})])
def test_function_refuses_requests_that_are_not_converse_requests(function, body):
    bedrock = StubBedrock()

    status, _ = call(function, url_event(body), bedrock)

    assert status == 400
    assert bedrock.requests == []


def test_function_refuses_very_long_requests(function):
    bedrock = StubBedrock()
    huge = converse_request(messages=[{"role": "user", "content": [{"text": "x" * 50_000}]}])

    status, _ = call(function, url_event(huge), bedrock)

    assert status == 413
    assert bedrock.requests == []


def test_function_reads_a_base64_body(function):
    status, _ = call(function, url_event(converse_request(), base64_body=True), StubBedrock())

    assert status == 200


def test_function_passes_on_bedrock_errors_with_their_code(function):
    denied = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "not authorized"}}, "Converse")

    status, body = call(function, url_event(converse_request()), StubBedrock(error=denied))

    assert status == 502
    assert "AccessDeniedException" in body["error"]


class FakeResponse(io.BytesIO):
    """What urlopen returns: read() inside a with-block."""


class RecordingUrlopen:
    def __init__(self, answer: dict):
        self.answer = answer
        self.calls = []

    def __call__(self, request, timeout):
        self.calls.append((request, timeout))
        return FakeResponse(json.dumps(self.answer).encode())


def test_backend_posts_the_converse_request_with_the_secret():
    urlopen = RecordingUrlopen({"output": {"message": {"content": [{"text": "Hi"}]}}})
    proxy = BedrockProxy("https://abc.lambda-url.ap-south-1.on.aws/", SECRET, urlopen=urlopen)

    answer = proxy.converse(**converse_request())

    assert answer == {"output": {"message": {"content": [{"text": "Hi"}]}}}
    [(request, timeout)] = urlopen.calls
    assert request.full_url == "https://abc.lambda-url.ap-south-1.on.aws/"
    assert request.get_method() == "POST"
    assert request.get_header("X-proxy-secret") == SECRET
    assert request.get_header("Content-type") == "application/json"
    assert json.loads(request.data) == converse_request()
    assert timeout >= 45  # the function may take up to 45 s


def test_backend_turns_an_error_from_the_function_into_a_clear_message():
    def refuse(request, timeout):
        body = io.BytesIO(b'{"error": "missing or wrong x-proxy-secret header"}')
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, body)

    proxy = BedrockProxy("https://abc.lambda-url.ap-south-1.on.aws/", "wrong", urlopen=refuse)

    with pytest.raises(RuntimeError, match=r"403.*x-proxy-secret"):
        proxy.converse(**converse_request())


class FunctionUrl:
    """Plays the part of AWS between the two: the HTTP request becomes a Lambda event, the result an HTTP answer."""

    def __init__(self, function, bedrock):
        self.function = function
        self.bedrock = bedrock

    def __call__(self, request, timeout):
        event = {
            "headers": {name.lower(): value for name, value in request.header_items()},
            "body": request.data.decode(),
            "isBase64Encoded": False,
        }
        result = self.function.lambda_handler(event, None, bedrock=self.bedrock)
        body = result["body"].encode()
        if result["statusCode"] >= 400:
            raise urllib.error.HTTPError(request.full_url, result["statusCode"], "error", {}, io.BytesIO(body))
        return FakeResponse(body)


def test_a_draft_goes_through_the_function_and_comes_back_without_the_reasoning(function):
    bedrock = StubBedrock()
    proxy = BedrockProxy("https://abc.lambda-url.ap-south-1.on.aws/", SECRET, urlopen=FunctionUrl(function, bedrock))

    text = BedrockDrafter("openai.gpt-oss-120b-1:0", client=proxy).complete("You are a bank agent.", "Lost card.")

    assert text == "We have blocked your card. A new one is on its way."
    assert bedrock.requests[0]["modelId"] == "openai.gpt-oss-120b-1:0"


def test_backend_uses_the_function_when_its_url_is_set_and_needs_no_aws_key(monkeypatch):
    import boto3

    monkeypatch.setattr(boto3, "client", lambda *a, **k: pytest.fail("no boto3 client when the function is used"))
    settings = Settings(drafter="bedrock", bedrock_proxy_url="https://abc.lambda-url.ap-south-1.on.aws/",
                        bedrock_proxy_secret=SECRET)

    drafter = build_drafter(settings)

    assert isinstance(drafter.client, BedrockProxy)
    assert (drafter.client.url, drafter.client.secret) == (settings.bedrock_proxy_url, SECRET)
    assert drafter.model_id == "openai.gpt-oss-120b-1:0"


def test_without_the_function_url_the_backend_calls_bedrock_directly(monkeypatch):
    import boto3

    made = []
    monkeypatch.setattr(boto3, "client", lambda *a, **k: made.append(k) or StubBedrock())

    build_drafter(Settings(drafter="bedrock", bedrock_access_key_id="AKIAEXAMPLE", bedrock_secret_access_key="s"))

    assert made[0]["region_name"] == "ap-south-1"
    assert made[0]["aws_access_key_id"] == "AKIAEXAMPLE"
