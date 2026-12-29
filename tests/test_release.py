"""Regression cases from the judging review. All checks are offline."""

import json
from datetime import timedelta
from decimal import Decimal
from itertools import combinations

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from taoshield.__main__ import main
from taoshield.api import app
from taoshield.domain import analyze, index, run
from taoshield.models import Policy, PoolConfig, Selection
from taoshield.policy import common
from taoshield.service import prepare
from taoshield.storage import TRIAL, load


def result(bundle):
    return run(bundle, bundle.selection)[0].analysis


def test_review_window_high_concentration():
    """Recreate the 78 observations without reading the external review CSV."""
    b = load()
    entries = index(b.catalog, b.config)
    strict = Policy(mode="strict", max_common_pct=80)
    matches = []
    for frame in b.frames:
        if len(frame.targets) != 20:
            continue
        selection = Selection(frame_id=frame.frame_id)
        for left, right in combinations(frame.targets, 2):
            cfg = b.config.model_copy(
                update=dict(primary=left, backup=right, candidates=[])
            )
            a = analyze(frame, cfg, entries, selection)
            if a["decision"]["exit_code"] != 0:
                continue
            if a["dependency"]["concentration"]["pct"] <= 80:
                continue
            matches.append(tuple(sorted((left, right))))
            cfg.policy = strict
            decision = analyze(frame, cfg, entries, selection)["decision"]
            assert decision["exit_code"] == 1
            assert any(r["code"] == "shared" for r in decision["reasons"])
    assert len(matches) == 78 and len(set(matches)) == 10


def test_high_concentration_same_frame():
    sample = load()
    sample.selection = Selection(frame_id="60")
    a = result(sample)
    assert a["decision"]["exit_code"] == 0
    risk = a["dependency"]["concentration"]
    assert [
        risk[k] for k in ("pct", "primary", "primary_total", "backup", "backup_total")
    ] == [90, 2, 2, 9, 10]
    sample.config.policy = Policy(mode="strict", max_common_pct=80)
    assert result(sample)["decision"]["exit_code"] == 1
    sample.config.policy.max_common_pct = 90
    assert result(sample)["decision"]["exit_code"] == 0
    sample.selection = Selection(frame_id="132")
    sample.config.policy.max_common_pct = 100
    assert result(sample)["decision"]["exit_code"] == 1


def test_worst_shared_identity_not_largest_primary():
    ratio, stats = common(
        dict(counts={"x": 7, "y": 3}, total=10), dict(counts={"x": 1, "y": 9}, total=10)
    )
    assert ratio == 30 and stats["hotkey"] == "y"
    assert stats["shared_instances"] == 10


def test_no_solution_and_fixed_shock():
    b = load(TRIAL)
    a = result(b)
    assert a["decision"]["exit_code"] == 1
    assert a["suggestion"] is None and not a["candidates"]
    c = a["comparison"]
    assert [c[k]["remaining"] for k in ("current", "cheapest", "low_common")] == [
        0,
        1,
        2,
    ]
    assert c["hotkey"] == a["dependency"]["concentration"]["hotkey"]
    assert c["cheapest"]["name"].startswith("google/")
    assert c["low_common"]["name"].startswith("dealignai/")
    for item in a["rejected"]:
        expected = "shared" if item["name"].startswith("google/") else "budget"
        assert [i["code"] for i in item["issues"]] == [expected]
        fresh = load(TRIAL)
        fresh.config.backup = item["name"]
        fresh.config.candidates = []
        decision = result(fresh)["decision"]
        assert decision["exit_code"] == 1
        assert decision["reasons"][0]["code"] == expected


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("max_p95_ms", 5748, "latency"),
        ("min_pass_pct", 94, "quality"),
        ("max_avg_usd", Decimal("0.0005"), "cost"),
    ],
)
def test_measurements_actually_gate(field, value, reason):
    b = load(TRIAL)
    b.config.budget_usd = Decimal("0.00118")
    assert result(b)["suggestion"]["backup"].startswith("dealignai/")
    setattr(b.config.policy, field, value)
    a = result(b)
    assert a["suggestion"] is None
    assert reason in {issue["code"] for row in a["rejected"] for issue in row["issues"]}


@pytest.mark.parametrize(
    "condition", ["future", "expired", "mismatch", "missing", "task", "timestamp"]
)
def test_unusable_evidence(condition):
    b = load(TRIAL)
    f = b.frames[0]
    row = f.observations[b.config.backup]
    if condition == "future":
        b.source = "sample"
    if condition == "expired":
        f.scheduled_at += timedelta(days=8)
    if condition == "mismatch":
        row.version = "different"
    if condition == "missing":
        row.version = None
    if condition == "task":
        b.config.task.structured = False
    if condition == "timestamp":
        row.means.date = row.means.age = None
    decision = result(b)["decision"]
    assert decision["exit_code"] == 2
    assert any(x["code"] == "evidence" for x in decision["reasons"])


def test_budget_pinned_on_export_and_recheck(tmp_path, capsys):
    path = tmp_path / "proposed.json"
    assert main(["check", "--suggest", str(path)]) == 1
    first = json.loads(capsys.readouterr().out)
    cfg = PoolConfig.model_validate_json(path.read_bytes())
    assert cfg.budget_usd == Decimal(first["analysis"]["budget_usd"])
    assert cfg.backup.startswith("sn120/") and load().config.backup in cfg.candidates
    assert main(["check", "--config", str(path)]) == 0
    second = json.loads(capsys.readouterr().out)
    assert second["analysis"]["suggestion"] is None
    assert second["analysis"]["budget_usd"] == first["analysis"]["budget_usd"]


def test_trial_review_api():
    with TestClient(app, base_url="http://127.0.0.1") as client:

        def check(**body):
            r = client.post("/v1/checks", json=body)
            assert r.status_code == 200
            return r.json()

        high = check(high_risk=True)
        assert high["selection"]["frame_id"] == "60"
        assert high["analysis"]["decision"]["exit_code"] == 1
        trial = check(trial=True)
        assert trial["source"] == "trial" and trial["analysis"]["suggestion"] is None
        config = trial["config"]
        config["budget_usd"] = "0.00118"
        updated = check(base_id=trial["check_id"], config=config)
        fix = updated["analysis"]["suggestion"]
        assert fix["policy"] == config["policy"] and fix["budget_usd"] == "0.00118"
        final = check(base_id=updated["check_id"], config=fix, frame_id="0")
        assert final["analysis"]["decision"]["exit_code"] == 0
        assert final["analysis"]["backup"]["trial"]["passed"] == 28
        exported = client.get("/v1/bundles/" + final["check_id"]).json()
        assert exported["rules_version"] == "2.0"
        again = check(bundle=exported)
        assert not again["differences"] and again["analysis"] == final["analysis"]
        assert (
            client.get("/v1/checks/" + trial["check_id"]).json()["analysis"][
                "decision"
            ]["exit_code"]
            == 1
        )


def test_policy_validation_and_missing_data():
    for args in [
        {"max_common_pct": 101},
        {"max_p95_ms": 0},
        {"min_pass_pct": -1},
        {"max_age_hours": 0},
        {"benchmark": "tickets-v1"},
        {"max_avg_usd": "-1"},
    ]:
        with pytest.raises(ValidationError):
            Policy(**args)
    b = load(TRIAL)
    b.frames[0].observations = None
    a = prepare(b)[0].analysis
    assert a["decision"]["exit_code"] == 2
    assert not a["comparison"] and not a["suggestion"]
