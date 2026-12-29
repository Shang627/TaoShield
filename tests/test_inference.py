"""Validate the packaged trial without access to private run directories or Chutes."""

import json

import pytest
from fastapi.testclient import TestClient

from taoshield.api import app
from taoshield import live


def test_trial_offline(monkeypatch):
    monkeypatch.setattr(
        live, "collect", lambda *args: pytest.fail("unexpected network call")
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        for name in ["inference.js", "inference.css", "inference.json"]:
            response = client.get("/" + name)
            assert response.status_code == 200
        batch = response.json()
    assert batch["metered_usd"] == "0.0185"
    assert batch["requests"] == 90
    assert len({r["id"] for r in batch["cases"]}) == 30
    assert len(batch["cases"]) == 30
    assert len(batch["models"]) == 3
    assert [(m["shared"], m["total"]) for m in batch["models"]] == [
        (10, 10),
        (14, 15),
        (0, 2),
    ]
    assert [m["passed"] for m in batch["models"]] == [29, 28, 28]
    for case in batch["cases"]:
        assert [r["index"] for r in case["results"]] == [0, 1, 2]
        for r in case["results"]:
            correct = r["status"] == "ok" and json.loads(r["text"]) == case["expected"]
            assert (r["verdict"] == "pass") == (
                correct and r["elapsed_ms"] <= batch["deadline_ms"]
            )
    for i, model in enumerate(batch["models"]):
        group = [t["results"][i] for t in batch["cases"]]
        assert sum(r["verdict"] == "pass" for r in group) == model["passed"]
        assert sorted(r["elapsed_ms"] for r in group)[28] == model["p95_ms"]
        for field in ("prompt_tokens", "completion_tokens"):
            assert sum(r[field] for r in group) == model[field]
    for secret in ("chutes_api_key", "authorization", "bearer ", "cpk_"):
        assert secret not in response.text.lower()
