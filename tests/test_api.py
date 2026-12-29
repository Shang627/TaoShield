from datetime import UTC, datetime
from email.utils import format_datetime

import pytest
from fastapi.testclient import TestClient
from taoshield.api import app
from taoshield import live
from taoshield.storage import load
from taoshield.service import prepare
from taoshield.models import Bundle


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "STATE", tmp_path)
    return TestClient(app, base_url="http://127.0.0.1")


def test_offline_web_round_trip(client, monkeypatch):
    monkeypatch.setattr(live, "collect", lambda *a: pytest.fail("offline collection"))
    r = client.post("/v1/checks", json={}).json()
    assert r["analysis"] == prepare(load())[0].analysis
    key = r["check_id"]
    sim = {
        "check_id": key,
        "frame_id": "132",
        "hotkey": r["analysis"]["dependency"]["default_hotkey"],
        "candidate": r["analysis"]["candidates"][0]["name"],
    }
    p = client.post("/v1/preview", json=sim).json()
    assert p["analysis"]["simulation"]["rows"][-1]["remaining"] == 2
    token = p["preview_id"]
    exported = client.get("/v1/bundles/" + token).json()
    assert exported["selection"] == p["selection"]
    assert prepare(Bundle.model_validate(exported))[0].analysis == p["analysis"]
    exported["analysis"]["decision"]["exit_code"] = 0
    r = client.post("/v1/checks", json={"bundle": exported}).json()
    assert r["differences"]["decision"]["computed"]["exit_code"] == 1
    selected = client.get("/v1/bundles/" + key + "?frame_id=228").json()
    assert selected["selection"]["frame_id"] == "228"
    assert len(selected["analysis"]["candidates"]) == 1
    assert client.get("/v1/checks/" + key).json()["selection"]["frame_id"] == "132"


def test_invalid_and_cross_origin(client):
    assert (
        client.post(
            "/v1/checks",
            json={"mode": "live", "config": {"primary": "x", "backup": "x"}},
        ).status_code
        == 422
    )
    assert (
        client.post("/v1/checks", json={"mode": "live", "key": "abc"}).status_code
        == 422
    )
    assert client.get("/v1/bundles/not-found").status_code == 404
    assert (
        client.post(
            "/v1/checks", headers={"Origin": "https://example.com"}, json={}
        ).status_code
        == 403
    )
    assert client.get("/", headers={"Host": "example.com"}).status_code == 403
    assert client.get("/").headers["content-security-policy"]


class Reply:
    def __init__(self, body, status=200):
        self.body = body
        self.status_code = status
        self.headers = {"Date": format_datetime(datetime.now(UTC))}

    def json(self):
        return self.body


def test_live_contract(client, monkeypatch):
    sample = load()
    cfg = sample.config
    cfg.candidates = []
    catalog = sample.catalog.models
    ids = {str(catalog[n].chute_id): n for n in cfg.names}

    def get(self, url, **kwargs):
        assert kwargs["allow_redirects"] is False and not self.trust_env
        if url == live.CATALOG:
            return Reply(
                {
                    "data": [
                        dict(id=n, chute_id=k, **catalog[n].caps.model_dump())
                        for k, n in ids.items()
                    ]
                }
            )
        cid = url.split("/")[-1].split(".")[0]
        if "miner_means" in url:
            return Reply([dict(instance_id="i", miner_hotkey="h")])
        return Reply(
            dict(
                chute_id=cid,
                name=ids[cid],
                instances=[
                    dict(active=True, verified=True, instance_id="i"),
                    dict(active=True, verified=False, instance_id="ignore"),
                ],
            )
        )

    monkeypatch.setattr(live.requests.Session, "get", get)
    monkeypatch.setattr(live.time, "sleep", lambda _: None)
    job = client.post(
        "/v1/checks", json={"mode": "live", "config": cfg.model_dump(mode="json")}
    )
    assert job.status_code == 202
    result = client.get("/v1/checks/" + job.json()["check_id"]).json()
    assert result["status"] == "completed"
    assert result["analysis"]["primary"]["total"] == 1
    assert result["analysis"]["dependency"]["state"] == "single"


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(live.requests.Session, "get", lambda *a, **kw: Reply({}, 429))
    query = {"mode": "live", "config": load().config.model_dump(mode="json")}
    job = client.post("/v1/checks", json=query).json()
    assert client.get("/v1/checks/" + job["check_id"]).json()["status"] == "failed"
    assert client.post("/v1/checks", json=query).status_code == 429
    assert live.retry_time("25", 100) == 125
    assert live.retry_time(None, 100) == 700
    assert client.post("/v1/checks", json={}).status_code == 200
