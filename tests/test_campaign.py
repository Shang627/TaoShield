import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from taoshield import campaign, live, monitor
from taoshield.storage import TRIAL, load

ROOT = Path(__file__).resolve().parents[1]
CFG = {
    "original": monitor.read_template(ROOT / "examples/native-blocked.json"),
    "repaired": monitor.read_template(ROOT / "chutes.json"),
}


def test_rebuild_local_comparison_with_gap(tmp_path, monkeypatch):
    start = datetime(2026, 12, 30, tzinfo=UTC)
    folder = tmp_path / "samples"
    folder.mkdir()
    out = tmp_path / "report"
    plan = dict(
        start=start.timestamp(),
        slots=288,
        interval_seconds=900,
        models=list(load(TRIAL).catalog.models),
    )
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    frame = load(TRIAL).frames[0]
    observations = frame.model_dump(mode="json")["observations"]
    for slot in (0, 2):
        at = (start + timedelta(minutes=15 * slot)).isoformat()
        (folder / f"{slot:03}.json").write_text(
            json.dumps(
                dict(index=slot, scheduled=at, started=at, observations=observations)
            )
        )
    monkeypatch.setattr(live, "now", lambda: start + timedelta(minutes=31))
    monkeypatch.setattr(live, "collect", lambda *_: pytest.fail("no live requests"))
    campaign.follow(tmp_path, out, CFG, False)
    history = json.loads((out / "original/history.json").read_bytes())
    assert [row["status"] for row in history] == ["blocked", "unknown", "blocked"]
    assert history[1]["pairs"][0]["pct"] is None
    assert "recovered" not in history[2]["events"]
    summary = json.loads((out / "comparison.json").read_bytes())
    assert (
        summary["comparable"] == 2 and summary["lower"] == 2 and summary["unknown"] == 1
    )
    assert summary["repaired_shared"] == 0 and summary["original_shared"] == 2
    assert "original/index.html" in (out / "index.html").read_text(encoding="utf8")
    (out / "STOP").touch()
    campaign.follow(tmp_path, out, CFG, True)
    assert len(json.loads((out / "original/history.json").read_bytes())) == 3


def test_disjoint_observation_times_are_unknown():
    obs = load(TRIAL).frames[0].model_dump(mode="json")["observations"]
    left, right = CFG["original"].members
    obs[right]["started_at"] = "2099-01-01T00:00:00+00:00"
    assert campaign.measure({"observations": obs}, left, right) is None
