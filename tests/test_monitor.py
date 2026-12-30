import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from taoshield import live, monitor, subnet_router
from taoshield.__main__ import main
from taoshield.service import prepare
from taoshield.storage import load

ROOT = Path(__file__).resolve().parents[1]
BLOCKED = ROOT / "examples/native-blocked.json"
FIXED = ROOT / "examples/native-fixed.json"
CATALOG = ROOT / "examples/subnet-router/models.json"


def run(out, config=BLOCKED, *extra):
    return main(
        ["monitor", "--trial", "--config", str(config), "--out", str(out), *extra]
    )


def read(out, name="latest.json"):
    return json.loads((out / name).read_bytes())


def test_archive_replay_isolation_and_retention(tmp_path, monkeypatch):
    monkeypatch.setattr(monitor, "HISTORY", 3)
    monkeypatch.setattr(monitor, "EVIDENCE", 2)
    assert run(tmp_path) == 1
    first = read(tmp_path)
    assert first["events"] == ["baseline", "risk_detected"]
    assert first["change"]["new"].startswith("dealignai/")
    assert not prepare(load(tmp_path / first["evidence"]))[2]
    assert run(tmp_path) == 1
    assert read(tmp_path)["events"] == []
    assert len((tmp_path / "alerts.jsonl").read_text().splitlines()) == 1
    assert run(tmp_path, FIXED) == 0
    assert read(tmp_path)["events"] == ["configuration_changed"]
    assert not (tmp_path / first["evidence"]).exists()
    assert run(tmp_path, FIXED) == 0
    assert len(read(tmp_path, "history.json")) == 3
    assert len(list((tmp_path / "evidence").glob("*.json"))) == 2
    assert "OFFLINE TRIAL" in (tmp_path / "index.html").read_text(encoding="utf8")
    assert main(["monitor", "--config", str(FIXED), "--out", str(tmp_path)]) == 2
    assert read(tmp_path)["source"] == "trial"


def test_invalid_configuration_and_source_errors(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"model":"sk-do-not-echo","policy":{"mode":"standard"}}')
    assert run(tmp_path, path) == 2
    row = read(tmp_path)
    assert row["status"] == "unknown" and row["error"] == "invalid_config"
    assert "evidence" not in row
    assert "sk-do-not-echo" not in (tmp_path / "history.json").read_text()
    assert run(tmp_path, path) == 2
    assert not read(tmp_path)["events"]


def test_unknown_does_not_recover_and_router_order_changes(tmp_path):
    path = tmp_path / "models.json"
    data = json.loads(CATALOG.read_bytes())

    def check(payload, code):
        path.write_text(json.dumps(payload))
        assert run(tmp_path, BLOCKED, "--router-catalog", str(path)) == code
        return read(tmp_path)

    assert check(data, 1)["pairs"][0]["pct"] == 100
    missing = check(dict(data, models=[]), 2)
    assert missing["events"] == ["evidence_missing"]
    assert missing["last_known"] == "blocked" and "change" not in missing
    assert not check(dict(data, models=[]), 2)["events"]
    names = data["models"]
    fixed = check(dict(data, models=[names[2], names[0], names[1]]), 0)
    assert fixed["events"] == ["evidence_restored", "recovered", "fallback_changed"]
    assert fixed["pairs"][0]["pct"] == 0
    assert check(data, 1)["events"] == ["risk_detected", "fallback_changed"]


def test_heartbeat_and_miner_drift():
    now = datetime.now(UTC)

    def sample(identity, pct):
        return dict(
            scope="same",
            status="blocked",
            checked_at=now.isoformat(),
            valid_until=(now + timedelta(minutes=3)).isoformat(),
            pairs=[
                dict(
                    left="a",
                    right="b",
                    status="blocked",
                    pct=pct,
                    shared_identity=identity,
                    reasons=["shared"],
                )
            ],
        )

    a = sample("miner1", 40)
    monitor.transitions(None, a)
    b = sample("miner2", 80)
    b["checked_at"] = (now + timedelta(minutes=5)).isoformat()
    monitor.transitions(a, b)
    assert b["events"] == [
        "monitoring_gap",
        "shared_identity_changed",
        "high_concentration",
    ]


def test_scheduled_checks_continue_after_outage(tmp_path, monkeypatch):
    calls = []

    def offline(cfg):
        calls.append(cfg)
        raise ValueError("无法读取公开模型目录")

    monkeypatch.setattr(live, "collect", offline)
    monkeypatch.setattr(live, "cooldown", lambda: None)
    sleeps = []
    monkeypatch.setattr(monitor.time, "sleep", sleeps.append)
    assert (
        main(
            [
                "monitor",
                "--config",
                str(FIXED),
                "--out",
                str(tmp_path),
                "--interval",
                "90",
                "--count",
                "3",
            ]
        )
        == 2
    )
    assert len(calls) == 3 and len(sleeps) == 2
    assert all(0 < s <= 90 for s in sleeps)
    assert read(tmp_path)["error"] == "catalog_unavailable"
    assert len((tmp_path / "alerts.jsonl").read_text().splitlines()) == 1


@pytest.mark.parametrize(
    "extra",
    [
        ["--interval", "1"],
        ["--interval", "60", "--trial"],
        ["--count", "2"],
        ["--count", "0"],
        ["--router-catalog", "x"],
        ["--trial", "--router-url", "http://localhost"],
    ],
)
def test_reject_unsafe_flags(extra, tmp_path):
    assert (
        main(["monitor", "--config", str(FIXED), "--out", str(tmp_path), *extra]) == 2
    )
    assert not (tmp_path / "latest.json").exists()


def test_router_changes_mid_capture(monkeypatch):
    cfg = monitor.read_template(BLOCKED)
    data = json.loads(CATALOG.read_bytes())
    feed = iter([data, dict(data, models=data["models"][::-1])])
    monkeypatch.setattr(subnet_router, "catalog_from", lambda _: next(feed))
    monkeypatch.setattr(live, "collect", lambda cfg: None)
    with pytest.raises(subnet_router.RouterError, match="changed_during_check"):
        monitor.inspect_pool(
            SimpleNamespace(
                router_url="https://example.org", router_catalog=None, trial=False
            ),
            cfg,
        )


def test_lock_and_existing_files(tmp_path):
    with live.exclusive(tmp_path / ".monitor.lock"):
        assert run(tmp_path) == 2
    (tmp_path / "index.html").write_text("keep me")
    assert run(tmp_path) == 2
    assert (tmp_path / "index.html").read_text() == "keep me"


def test_aged_live_evidence_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(live, "collect", lambda cfg: load(monitor.TRIAL))
    monkeypatch.setattr(live, "now", lambda: datetime(2030, 1, 1, tzinfo=UTC))
    assert main(["monitor", "--config", str(FIXED), "--out", str(tmp_path)]) == 2
    assert read(tmp_path)["status"] == "unknown"
    assert "evidence" not in read(tmp_path)
