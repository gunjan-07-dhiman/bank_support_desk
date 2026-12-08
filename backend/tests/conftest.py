"""Shared test setup: an in-memory database plus stand-in model and LLM.

No test talks to AWS. The real SageMaker and Bedrock clients are tested with
stubbed boto3 clients in test_classifier.py and test_drafter.py.
"""

import pytest
from fastapi.testclient import TestClient

from app.classifier import Prediction
from app.config import Settings
from app.main import create_app


class StubClassifier:
    """Returns whatever label and confidence the test sets."""

    name = "stub"

    def __init__(self):
        self.label = "card_arrival"
        self.confidence = 0.95
        self.error = None  # set to an exception to act like a broken endpoint

    def predict(self, text: str) -> Prediction:
        if self.error:
            raise self.error
        return Prediction(label=self.label, confidence=self.confidence)


class CountingDrafter:
    """Counts how many times the 'LLM' is really called."""

    model_id = "stub-llm"

    def __init__(self):
        self.calls = []

    def complete(self, system: str, prompt: str) -> str:
        self.calls.append((system, prompt))
        return f"Draft reply number {len(self.calls)}"


@pytest.fixture
def settings():
    return Settings(database_url="sqlite://", confidence_threshold=0.5)


@pytest.fixture
def classifier():
    return StubClassifier()


@pytest.fixture
def drafter():
    return CountingDrafter()


@pytest.fixture
def client(settings, classifier, drafter):
    app = create_app(settings=settings, classifier=classifier, drafter=drafter)
    with TestClient(app) as c:
        yield c
