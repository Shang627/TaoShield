import json
from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from taoshield.__main__ import main
from taoshield.domain import classify, ownership, run, summary
from taoshield.models import Bundle, PoolConfig, Selection
from taoshield.service import prepare
from taoshield.storage import load

SN = "sn120/SN120-I-9B-TEE"
GLM = "dealignai/GLM-5.3-Flash-UNCENSORED-TEE"
KIMI = "moonshotai/Kimi-K3-TEE"


@pytest.fixture
def sample():
    return load()


def frame(b, slot, h=None, c=None):
    return run(b, Selection(frame_id=str(slot), hotkey=h, candidate=c))[0]


def test_t01_identical_models(sample):
    with pytest.raises(ValidationError):
        PoolConfig(primary=" A ", backup="A")
    a, b = sample.config.names[:2]
    sample.catalog.models[b].chute_id = sample.catalog.models[a].chute_id
    with pytest.raises(ValueError, match="chute_id"):
        prepare(sample)


def test_t02_single_simulation_and_undo(sample):
    before = sample.model_dump_json()
    original = frame(sample, 132)
    a = original.analysis
    assert a["dependency"]["state"] == "single"
    assert a["decision"]["exit_code"] == 1
    assert [(r["name"], r["cost"]) for r in a["candidates"]] == [
        (SN, "0.00005506"),
        (GLM, "0.000275"),
    ]
    h = a["dependency"]["default_hotkey"]
    assert h.endswith("ntBovj")
    preview = frame(original, 132, h, SN)
    assert [
        (r["remaining"], r["total"]) for r in preview.analysis["simulation"]["rows"]
    ] == [(0, 2), (0, 10), (2, 2)]
    assert frame(preview, 132).analysis == a
    assert sample.model_dump_json() == before


def test_t03_isolate_bad_candidate(sample):
    a = frame(sample, 132).analysis
    later = frame(sample, 228, a["dependency"]["default_hotkey"], SN)
    assert [r["name"] for r in later.analysis["candidates"]] == [GLM]
    assert later.selection.candidate is None and later.selection.hotkey
    assert (
        "500" in next(r for r in later.analysis["rejected"] if r["name"] == SN)["error"]
    )
    assert later.analysis["decision"]["exit_code"] == 1


def test_t04_switch_frames(sample):
    states = [frame(sample, i).analysis["dependency"]["state"] for i in (264, 276, 288)]
    assert states == ["single", "partial", "distinct"]
    _, series, *_ = prepare(sample)
    assert len(series) == 25 and sum(s["count"] is not None for s in series) == 21
    assert summary(series)["longest_single"] == 12
    assert summary(series)["shared"] == 20


def test_t05_bad_evidence(sample):
    assert classify({"a", "b"}, {"b", "a"}) == "same"
    row = sample.frames[132].observations[sample.config.primary]
    row.active.append(row.active[0])
    assert sum(ownership(row)[0].values()) == 2
    row.owners[row.active[0]].append("conflict")
    assert not ownership(row)[0]
    row.owners[row.active[0]].pop()
    row.error = "timeout"
    assert frame(sample, 132).analysis["decision"]["exit_code"] == 2
    row.error = None
    row.means.age = 299
    assert ownership(row)[0]
    row.means.age = 300
    assert not ownership(row)[0]
    row.means.age = None
    row.means.date = row.means.at + timedelta(seconds=300)
    assert not ownership(row)[0]
    row.means.date = None
    assert ownership(row)[2]
    b = sample.frames[132].observations[sample.config.backup]
    b.started_at = row.started_at + timedelta(seconds=120)
    assert frame(sample, 132).analysis["dependency"]["state"] == "single"
    b.started_at += timedelta(seconds=1)
    assert frame(sample, 132).analysis["dependency"]["state"] == "unknown"


def test_t06_video_and_five_minute_coverage(sample):
    cfg = PoolConfig(
        primary=KIMI,
        backup=GLM,
        candidates=[n for n in sample.config.names if n not in (KIMI, GLM)],
        task=dict(inputs=["video"]),
    )
    report, series, *_ = prepare(sample, cfg, "0")
    assert len(series) == 289
    assert sum(v["state"] == "missing" for v in series) == 5
    assert sum(v["count"] is not None for v in series) == 16
    assert report.analysis["backup"]["capabilities"]["state"] == "fail"
    assert not report.analysis["candidates"]


def test_t07_cli_roundtrip(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(
        "requests.Session.get", lambda *a, **kw: pytest.fail("offline network call")
    )
    path = tmp_path / "proof.json"
    assert main(["check", "--simulate", "--candidate", SN, "--export", str(path)]) == 1
    a = json.loads(capsys.readouterr().out)
    assert main(["replay", str(path)]) == 1
    assert json.loads(capsys.readouterr().out) == a
    b = load(path)
    b.analysis["decision"]["exit_code"] = 0
    assert "decision" in prepare(b)[2]
    b.frames[144].observations = None
    assert prepare(b)[1][12]["state"] == "missing"
    assert summary(prepare(b)[1])["longest_single"] == 10
    with pytest.raises(ValidationError):
        Bundle.model_validate({**b.model_dump(), "rules_version": "10"})


def test_price_and_tie_break(sample):
    sample.config.budget_usd = Decimal("0.00005506")
    assert [r["name"] for r in frame(sample, 132).analysis["candidates"]] == [SN]
    sample.config.budget_usd = Decimal("0")
    assert not frame(sample, 132).analysis["candidates"]
    sample.config.budget_usd = None
    entry = sample.catalog.models[SN]
    entry.pricing.prompt = None
    assert [r["name"] for r in frame(sample, 132).analysis["candidates"]] == [GLM]
    entry.pricing = sample.catalog.models[GLM].pricing
    assert [r["name"] for r in frame(sample, 180).analysis["candidates"]] == [GLM, SN]
