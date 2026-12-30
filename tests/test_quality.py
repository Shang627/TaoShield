import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from taoshield import ci
from taoshield.api import app
from taoshield.quality import ROOT, fixtures, summarize
from taoshield.service import prepare
from taoshield.storage import load

SNAPSHOT = ROOT / "static/quality-example.json"
CONFIG = ROOT.parent / "examples/quality.json"
PROMPT = ROOT.parent / "evaluation/prompt.txt"


def test_both_members():
    bundle = load(SNAPSHOT)
    verified = prepare(bundle)[0]
    assert verified.analysis["decision"]["exit_code"] == 0
    q = verified.analysis["pool"]["quality"]
    assert [r["name"] for r in q] == bundle.config.members
    assert [
        (r["metrics"]["passed"], r["metrics"]["p95_ms"], r["metrics"]["metered_usd"])
        for r in q
    ] == [(29, 4656, "0.0017"), (28, 5749, "0.0155")]
    assert prepare(verified)[2] == {}
    assert len(fixtures()[2]) == 4


@pytest.mark.parametrize(
    "key,value,issue",
    [
        ("min_pass_pct", 95, "quality"),
        ("max_p95_ms", 5000, "latency"),
        ("max_avg_usd", "0.0005", "cost"),
    ],
)
def test_quality_only_block(key, value, issue):
    b = load(SNAPSHOT)
    cfg = b.config.model_dump(mode="json")
    cfg["policy"][key] = value
    a = prepare(b, type(b.config).model_validate(cfg))[0].analysis
    assert a["pool"]["pairs"][0]["concentration"]["pct"] == 0
    assert a["decision"]["exit_code"] == 1
    assert [r["code"] for r in a["decision"]["reasons"]] == [issue]
    assert [q["exit_code"] for q in a["pool"]["quality"]] == [0, 1]


@pytest.mark.parametrize("case", ["expired", "future", "version", "deployment"])
def test_no_score_borrowing(case):
    b = load(SNAPSHOT)
    f = b.frames[0]
    if case == "expired":
        f.scheduled_at += timedelta(days=8)
    if case == "future":
        f.scheduled_at -= timedelta(hours=1)
    if case == "version":
        f.observations[b.config.primary].version = "changed"
    if case == "deployment":
        b.catalog.models[b.config.primary].chute_id = b.catalog.models[
            b.config.primary
        ].chute_id.__class__(int=0)
    a = prepare(b)[0].analysis
    assert a["decision"]["exit_code"] == 2
    assert a["pool"]["quality"][0]["exit_code"] == 2
    assert "passed" not in a["pool"]["quality"][0]["metrics"]


def test_recompute_instead_of_reading_scores():
    data = json.loads((ROOT / "data/inkling.json").read_bytes())
    records = data["records"]
    answers = {
        c["id"]: c["expected"]
        for c in json.loads((ROOT / "static/inference.json").read_bytes())["cases"]
    }
    header = dict(data["model"], passed=30, p95_ms=1)
    assert summarize(header, records, answers)["passed"] == 29
    records[0]["text"] = "{}"
    assert summarize(header, records, answers)["passed"] == 28
    with pytest.raises(ValueError):
        summarize(header, records[:-1] + [records[0]], answers)


def test_quality_action(tmp_path, monkeypatch):
    monkeypatch.setattr(
        ci, "collect", lambda cfg: load(SNAPSHOT).model_copy(update={"config": cfg})
    )
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary"))

    def execute(name, config=CONFIG, prompt=PROMPT):
        return ci.main(
            [
                "--config",
                str(config),
                "--quality-prompt",
                str(prompt),
                "--out",
                str(tmp_path / name),
            ]
        )

    assert execute("yes") == 0
    report = json.loads((tmp_path / "yes/report.json").read_bytes())
    assert report["prompt_verified"]
    assert "29/30" in ci.summary(report)
    assert "28/30" in ci.summary(report)
    assert execute("disabled", ROOT.parent / "chutes.json") == 2
    wrong = tmp_path / "wrong"
    wrong.write_text("different ticket instructions")
    assert execute("changed", prompt=wrong) == 2
    assert execute("missing", prompt=tmp_path / "none") == 2
    assert not (tmp_path / "changed/evidence.json").exists()


def test_web_quality_replay():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        bundle = client.get("/quality-example.json").json()
        a = client.post("/v1/checks", json={"bundle": bundle}).json()
        assert a["mode"] == "offline"
        assert a["analysis"]["pool"]["quality"][1]["metrics"]["p95_ms"] == 5749
