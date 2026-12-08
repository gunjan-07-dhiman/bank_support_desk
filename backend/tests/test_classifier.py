import io
import json

from app.classifier import FakeClassifier, SageMakerClassifier


class StubSageMakerRuntime:
    def __init__(self, payload):
        self.payload = payload
        self.requests = []

    def invoke_endpoint(self, **kwargs):
        self.requests.append(kwargs)
        return {"Body": io.BytesIO(json.dumps(self.payload).encode())}


def test_sagemaker_classifier_sends_text_and_reads_label():
    runtime = StubSageMakerRuntime({"label": "failed_transfer", "score": 0.88})
    clf = SageMakerClassifier(endpoint_name="bank-desk-bert", client=runtime)

    pred = clf.predict("My transfer failed")

    assert pred.label == "failed_transfer"
    assert pred.confidence == 0.88
    sent = runtime.requests[0]
    assert sent["EndpointName"] == "bank-desk-bert"
    assert sent["ContentType"] == "application/json"
    assert json.loads(sent["Body"]) == {"inputs": "My transfer failed"}


def test_fake_classifier_returns_a_real_label():
    pred = FakeClassifier().predict("I lost my card yesterday")
    assert pred.label == "lost_or_stolen_card"
    assert 0 <= pred.confidence <= 1
