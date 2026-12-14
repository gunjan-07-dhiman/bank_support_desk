"""index.py is what Vercel runs (and what `uvicorn index:app` runs on a laptop)."""

import importlib

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_index_exposes_a_working_app(monkeypatch):
    for key, value in {"DATABASE_URL": "sqlite://", "CLASSIFIER": "fake", "DRAFTER": "fake"}.items():
        monkeypatch.setenv(key, value)

    import index

    app = importlib.reload(index).app
    assert isinstance(app, FastAPI)
    assert TestClient(app).get("/api/health").json()["status"] == "ok"
