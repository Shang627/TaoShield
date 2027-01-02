from pathlib import Path
import json
import pytest
from taoshield import prospective as p, week, lab, study, drill, live, tickets
from taoshield.models import Observation
from taoshield.__main__ import main

START = 1800000000
PR = Path(__file__).resolve().parents[1] / "examples/pr1"


def selection():
    def row(name, cost, last, shared):
        return dict(
            name=name,
            reasons=[],
            cost=cost,
            last_pct=last,
            shared=shared,
            valid=96,
            shared_pct=100 * shared / 96,
            test=dict(p95=900, passed=29, n=30, ended=study.iso(START - 100)),
        )

    return dict(
        primary="A",
        eligible=["B", "C"],
        ranking=[row("B", "0.001", 0, 0), row("C", "0.0005", 90, 40)],
    )


@pytest.fixture
def folder(tmp_path):
    group = selection()
    group["choices"] = p.choices(group)
    plan = dict(
        start=START,
        step=900,
        slots=672,
        start_utc=study.iso(START),
        end_utc=study.iso(START + 672 * 900),
        groups=[group],
        models=list("ABC"),
        frozen=study.iso(START - 1),
        decision=study.iso(START - 5),
        limits={},
        baseline_end=study.iso(START - 100),
        bindings={n: [n, "one"] for n in "ABC"},
        rates={n: dict(prompt="1", completion="1") for n in "ABC"},
    )
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    (tmp_path / "plan.sha256").write_text(p.digest(plan))
    return tmp_path


def capture(names):
    meta, obs = {}, {}
    stamp = study.iso(START)
    evidence = dict(at=stamp, status=200, age=0)
    for n in names:
        meta[n] = dict(id=n, pricing=dict(prompt=1, completion=1))
        obs[n] = Observation(
            started_at=stamp,
            version="one",
            details=evidence,
            means=evidence,
            active=["instance"],
            owners={"instance": ["private" + ("different" if n == "B" else "shared")]},
        )
    return meta, obs


def test_selection_and_frontier():
    g = selection()
    assert list(p.choices(g)) == p.RULES
    assert p.choices(g)[p.FIFTH] == ["B"]
    assert p.choices(g)["Lowest price"] == ["C"]
    assert [r["name"] for r in lab.frontier(g)] == ["B"]
    g["ranking"][1]["last_pct"] = 0
    assert p.choices(g)[p.FIFTH] == ["C"]
    assert len(lab.frontier(g)) == 2
    g["ranking"][1]["shared"] = 0
    assert [r["name"] for r in lab.frontier(g)] == ["C"]
    for r in g["ranking"]:
        r["last_pct"] = None
    assert not p.choices(g)[p.FIFTH] and not lab.frontier(g)


def test_day_windows_and_no_backfill(folder):
    def never(*args):
        pytest.fail("Unexpected capture")

    assert not week.tick(folder, never, lambda: START - 1)["elapsed"]
    a = week.tick(folder, capture, lambda: START + 7)
    assert a["recorded"] == 1 and len(a["metrics"]) == 40
    assert "private" not in (folder / "slots/000.json").read_text()
    assert "private" not in (folder / "status.js").read_text()
    assert a["metrics"][0]["empty_slots"] == 0.5
    assert a["metrics"][1]["empty_pct"] == 100
    assert a["metrics"][4]["shared_pct"] == 0
    week.tick(folder, never, lambda: START + 12)
    week.tick(folder, never, lambda: START + 900 + 300)
    z = week.tick(folder, never, lambda: START + 672 * 900)
    assert z["final"] and z["next"] is None and z["missed"] == 671
    assert len(z["metrics"]) == 160
    assert z["metrics"][0]["excluded"] == 671
    assert z["metrics"][-1]["excluded"] == 96
    assert z["metrics"][-1]["shared_pct"] is None


def test_drift_and_errors(folder):
    def change(names):
        meta, obs = capture(names)
        obs["C"].version = "two"
        meta["B"]["pricing"]["prompt"] = 2
        return meta, obs

    def error(names):
        raise ValueError("private error")

    s = week.tick(folder, change, lambda: START + 1)
    assert s["changes"]["changed"] == {"C": 1}
    assert s["changes"]["repriced"] == {"B": 1}
    assert s["metrics"][0]["matched"] == 1
    assert s["metrics"][10]["matched"] == 0
    s = week.tick(folder, error, lambda: START + 901)
    assert s["metrics"][0]["excluded"] == 1
    assert s["errors"] == {"ValueError": 1}
    assert "private" not in (folder / "slots/001.json").read_text()
    assert main(["week", "--folder", str(folder)]) == 0
    assert (folder / "index.html").exists() and (folder / "options.js").exists()


def test_reject_mutations(folder):
    week.tick(folder, capture, lambda: START)
    path = folder / "slots/000.json"
    body = tickets.read(path)
    body["groups"]["A"]["row"][0][1] = 5
    path.write_text(json.dumps(body))
    s = week.report(folder, START + 1)
    assert s["invalid"] == [0] and not s["recorded"]
    (folder / "plan.sha256").write_text("tampered")
    with pytest.raises(ValueError, match="mismatch"):
        week.report(folder, START + 1)


def test_pilot_advisory(monkeypatch):
    config = PR / "pool.json"
    before = config.read_bytes()

    def fail(cfg):
        raise ValueError("no network")

    monkeypatch.setattr(live, "collect", fail)
    result = lab.trial(config, PR / "before.json", True)
    assert result["original"]["overlap_pct"] == [90]
    assert result["same_snapshot"]["overlap_pct"] == [0]
    assert result["latest"]["decision"]["exit_code"] == 2
    assert result["proposal"]["model"] == result["latest"]["model"]
    assert config.read_bytes() == before


def test_drill_full_and_budget():
    r = drill.replay(None, 10000, 30, "0.001288")
    assert r["paid_calls"] == 0 and r["fallback_attempts"] == 30
    # The packaged T06 is correct but took 14,237 ms. T22 returned an error.
    assert r["correct"] == 29 and r["schema_ok"] >= 29
    assert r["outcomes"] == {"recovered": 28, "deadline": 1, "error": 1}
    assert all(t["primary"] == "timeout" for t in r["traces"])
    denied = drill.replay(None, 10000, 10, "0.00128")
    assert (
        denied["outcomes"] == {"fallback_budget": 30}
        and denied["fallback_attempts"] == 0
    )
    with pytest.raises(ValueError):
        drill.replay(None, 10000, 10, "NaN")


def test_drill_counts_elapsed_and_wrong(monkeypatch):
    def fake(port, route, body, seconds):
        if route == "/primary":
            raise TimeoutError
        return dict(text=json.dumps(answer), status="ok", elapsed_ms=9500)

    answer = dict(urgent=False, category="billing", order_id=None)
    case = dict(id="test", text="fixture", expected=answer)
    monkeypatch.setattr(drill, "post", fake)
    assert drill.attempt(case, 0, 5000, 10, 1)["outcome"] == "deadline"
    case["expected"] = dict(answer, urgent=True)
    assert drill.attempt(case, 0, 10000, 10, 1)["outcome"] == "wrong"
    assert drill.attempt(case, 0, 10000, 10, 0)["outcome"] == "primary_budget"
