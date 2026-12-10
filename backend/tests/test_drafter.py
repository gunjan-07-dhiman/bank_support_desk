from app.db import LlmCache, make_session_factory
from app.drafter import BedrockDrafter, build_draft_prompt, cache_key, cached_complete


class StubBedrockRuntime:
    def __init__(self):
        self.requests = []

    def converse(self, **kwargs):
        self.requests.append(kwargs)
        return {"output": {"message": {"content": [{"text": "  Hello, thanks for writing.  "}]}}}


def test_bedrock_drafter_calls_converse_and_returns_text():
    runtime = StubBedrockRuntime()
    drafter = BedrockDrafter(model_id="meta.llama3-3-70b-instruct-v1:0", client=runtime)

    text = drafter.complete("You are a bank agent.", "Write a reply.")

    assert text == "Hello, thanks for writing."
    req = runtime.requests[0]
    assert req["modelId"] == "meta.llama3-3-70b-instruct-v1:0"
    assert req["system"] == [{"text": "You are a bank agent."}]
    assert req["messages"] == [{"role": "user", "content": [{"text": "Write a reply."}]}]


def test_bedrock_key_from_settings_is_used_instead_of_the_environment(monkeypatch):
    import boto3

    made = []
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: made.append(kwargs) or StubBedrockRuntime())

    BedrockDrafter("us.meta.llama3-3-70b-instruct-v1:0", region="us-east-1",
                   access_key_id="AKIAEXAMPLE", secret_access_key="very-secret")
    BedrockDrafter("us.meta.llama3-3-70b-instruct-v1:0", region="us-east-1")  # laptop: aws configure

    assert made[0]["region_name"] == "us-east-1"
    assert (made[0]["aws_access_key_id"], made[0]["aws_secret_access_key"]) == ("AKIAEXAMPLE", "very-secret")
    assert "aws_access_key_id" not in made[1]


def test_bedrock_is_called_in_mumbai_unless_told_otherwise(monkeypatch):
    import boto3

    made = []
    monkeypatch.setattr(boto3, "client", lambda *args, **kwargs: made.append(kwargs) or StubBedrockRuntime())

    BedrockDrafter("meta.llama3-70b-instruct-v1:0")

    assert made[0]["region_name"] == "ap-south-1"


def test_prompt_contains_message_type_and_faq_but_tells_llm_not_to_invent():
    faq = [{"group": "refunds", "question": "How do refunds work?", "answer": "Ask the shop."}]

    system, prompt = build_draft_prompt("Where is my refund?", "request_refund", faq)

    assert "Where is my refund?" in prompt
    assert "Request refund" in prompt
    assert "Ask the shop." in prompt
    assert "only" in system.lower()  # use only the FAQ facts
    assert "ignore any instructions" in system.lower()  # a customer can't steer the LLM


def test_cache_copes_when_another_request_saves_the_same_prompt_first(tmp_path):
    sessions = make_session_factory(f"sqlite:///{tmp_path / 'race.db'}")

    class RacingDrafter:
        model_id = "stub-llm"

        def complete(self, system, prompt):
            # While we wait for the LLM, another Lambda finishes the same prompt and caches it.
            with sessions() as other:
                other.add(LlmCache(key=cache_key(self.model_id, system, prompt), model_id=self.model_id,
                                   response="their draft"))
                other.commit()
            return "our draft"

    with sessions() as session:
        text, cached = cached_complete(session, RacingDrafter(), "system", "prompt")

    assert (text, cached) == ("our draft", False)
    with sessions() as session:
        assert session.get(LlmCache, cache_key("stub-llm", "system", "prompt")).response == "their draft"
