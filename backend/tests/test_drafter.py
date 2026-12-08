from app.drafter import BedrockDrafter, build_draft_prompt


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


def test_prompt_contains_message_type_and_faq_but_tells_llm_not_to_invent():
    faq = [{"group": "refunds", "question": "How do refunds work?", "answer": "Ask the shop."}]

    system, prompt = build_draft_prompt("Where is my refund?", "request_refund", faq)

    assert "Where is my refund?" in prompt
    assert "Request refund" in prompt
    assert "Ask the shop." in prompt
    assert "only" in system.lower()  # use only the FAQ facts
