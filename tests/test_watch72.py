import json
from datetime import UTC, datetime
from types import SimpleNamespace

from scripts import watch72 as campaign


def test_same_slot_only_once_no_backfill_or_capture_after_end(tmp_path, monkeypatch):
    monkeypatch.setattr(campaign, "OUT", tmp_path)
    monkeypatch.setattr(campaign, "PLAN", tmp_path / "plan.json")
    campaign.init(0)
    calls = []

    def fake(names):
        calls.append(len(names))
        return {}, {}

    monkeypatch.setattr(campaign, "capture", fake)
    monkeypatch.setattr(campaign.live, "cooldown", lambda: False)
    for t in [-1, 0, 10, 1200, 1800, 72 * 3600, 73 * 3600]:
        monkeypatch.setattr(campaign.time, "time", lambda: t)
        campaign.tick()
    assert calls == [20, 20]
    status = json.loads((tmp_path / "status.json").read_bytes())
    assert status["finished"] and status["recorded"] == 2
    assert status["missed"] == 286
    assert status["pairs_unknown"] == 380
    assert status["pairs_valid"] == 0
    assert len((tmp_path / "pairs.csv").read_text().splitlines()) == 381


def test_time_skew_stays_unknown(monkeypatch):
    monkeypatch.setattr(campaign, "counts", lambda x: {"total": 1, "counts": {"A": 1}})
    obs = {
        n: SimpleNamespace(started_at=datetime.fromtimestamp(t, UTC))
        for n, t in (("x", 0), ("y", 120), ("z", 121))
    }
    assert [p[2] for p in campaign.pairs(obs, obs)] == [100, None, 100]
