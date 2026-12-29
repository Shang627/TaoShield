"""Network-free smoke tests. Temporary outputs only, never written to output/live90."""

import json
import pytest
import run90 as runner


@pytest.fixture
def local(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "OUT", tmp_path)
    monkeypatch.setattr(runner, "key_for_run", lambda: "fixture-only")
    monkeypatch.setattr(
        runner,
        "prices_and_evidence",
        lambda: {
            m: {"prompt": "0.2", "completion": "0.5"} for m in runner.MODELS.values()
        },
    )
    monkeypatch.setattr(runner.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        runner.requests.Session,
        "post",
        lambda *args, **kw: pytest.fail("network disabled"),
    )
    return tmp_path


class Response:
    status_code = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def iter_lines(self, chunk_size):
        for event in [
            {"choices": [{"delta": {"content": "{}"}}]},
            {"choices": [{"finish_reason": "stop"}]},
            {"usage": {"prompt_tokens": 400, "completion_tokens": 50}},
        ]:
            yield b"data: " + json.dumps(event).encode()
        yield b"data: [DONE]"


def test_stream_and_relaunch(local, monkeypatch):
    calls = []

    def post(self, url, **kwargs):
        assert url == "https://llm.chutes.ai/v1/chat/completions"
        assert not kwargs["allow_redirects"] and not self.trust_env
        calls.append(kwargs["json"])
        return Response()

    monkeypatch.setattr(runner.requests.Session, "post", post)
    runner.run(False)
    assert not calls
    runner.run(True)
    runner.run(True)
    assert len(calls) == 90
    records = (local / "results.jsonl").read_text("utf8")
    assert "fixture-only" not in records
    assert len(records.splitlines()) == 90
    assert json.loads(records.splitlines()[0])["estimated_usd"] == "0.000105"
    assert json.loads((local / "report.json").read_text("utf8"))["disjoint"][
        "counts"
    ] == {"invalid_schema": 30}


def test_rejection(local, monkeypatch):
    reply = Response()
    reply.status_code = 401
    monkeypatch.setattr(runner.requests.Session, "post", lambda *a, **kw: reply)
    with pytest.raises(ValueError, match="401"):
        runner.run(True)
    assert not (local / "results.jsonl").exists()


def test_prevent_unconfirmed_replay(local):
    (local / "inflight.json").write_text("{}")
    with pytest.raises(ValueError, match="inflight"):
        runner.run(True)


def test_budget(local, monkeypatch):
    monkeypatch.setattr(runner, "LIMIT", 0)
    with pytest.raises(ValueError, match="0.15"):
        runner.run(True)
