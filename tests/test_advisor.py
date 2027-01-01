"""Deterministic, offline tests for the fixed decision boundary and paper trial."""

import json

import pytest

from scripts import watch72
from taoshield import advisor as a, study
from taoshield.__main__ import main
from taoshield.monitor import read_template
from taoshield.quality import fixtures
from taoshield.storage import load

P, Q, G = study.PRIMARY, study.ORIGINAL, study.REPAIRED
M = "google/gemma-4-26B-A4B-it-TEE"
NAMES = [P, G, M, Q]
START = 1798558597
CUTOFF = START + 96 * 900


def meta():
    rows = fixtures()[2]
    cat = load().catalog
    return dict(
        catalog={
            n: {
                "id": rows[n]["chute_id"],
                "pricing": cat.models[n].pricing.model_dump(mode="json"),
            }
            for n in NAMES
        },
        observations={n: {"version": rows[n]["version"]} for n in NAMES},
    )


def snap(sample=None, at=CUTOFF, history=None):
    return a.snapshot(
        NAMES,
        history or [[0, 90, 10, None, 0, 100] for _ in range(96)],
        sample or meta(),
        load().catalog,
        fixtures()[2],
        at,
    )


def test_rank_and_constraints(tmp_path):
    s = snap()
    x = a.decide(s, P, a.Limits())
    assert x["eligible"] == [G, Q, M]
    assert x["choice"] == G
    assert a.allocations(x)["Lowest P95"] == [M]
    assert a.allocations(x)["Lowest price"] == [M]
    path = tmp_path / "config.json"
    path.write_text(json.dumps(x["config"]))
    cfg = read_template(path)
    assert cfg.route == "ordered" and cfg.members == [P, G]
    assert cfg.policy.benchmark == "tickets-v1" and cfg.policy.max_common_pct == 0
    assert cfg.policy.max_avg_usd == a.MAX_MEAN
    assert a.decide(s, P, a.Limits(accuracy=95))["eligible"] == [Q]
    cheap = a.decide(s, P, a.Limits(budget="0.00007"))
    assert cheap["choice"] == M and cheap["config"] is None
    assert a.decide(s, P, a.Limits(p95=5000))["eligible"] == [M]
    assert a.decide(s, G, a.Limits())["choice"] != G
    with pytest.raises(ValueError):
        a.decide(s, "fake", a.Limits())


def test_preferences_respect_filters_and_export_guard():
    s = snap()
    risk, second, cheap = s["matrix"][P]
    assert (risk["name"], second["name"], cheap["name"]) == (G, Q, M)
    risk["cost"] = "0.00118"
    second.update(
        shared=0, shared_pct=0, high=0, high_pct=0, mean_pct=0, valid=90, last_pct=0
    )
    assert a.decide(s, P, a.Limits(), "risk")["choice"] == G
    balanced = a.decide(s, P, a.Limits(), "balanced")
    assert balanced["choice"] == Q and balanced["config"]["model"] == P + "," + Q
    cost = a.decide(s, P, a.Limits(), "cost")
    assert cost["choice"] == M and cost["config"] is None
    for mode in a.MODES:
        assert a.decide(s, P, a.Limits(budget="0"), mode)["choice"] is None
        assert a.decide(s, P, a.Limits(accuracy=100), mode)["config"] is None


def test_balanced_compares_unrounded_fractions():
    rows = [dict(cost="2", valid=96, shared=12), dict(cost="1", valid=80, shared=14)]
    assert a.preference_order(rows, "balanced", 4) == rows
    assert a.preference_order(rows, "balanced", 5) == rows[::-1]
    rows[1]["valid"] = 79
    assert a.preference_order(rows, "balanced", 5) == rows
    for tol in (-1, 101, False, 1.5):
        with pytest.raises(ValueError):
            a.preference_order(rows, "balanced", tol)
    with pytest.raises(ValueError):
        a.preference_order(rows, "unknown", 0)


@pytest.mark.parametrize(
    "invalid",
    [
        dict(accuracy=0),
        dict(coverage=101),
        dict(budget="-0.1"),
        dict(p95=0),
        dict(budget="NaN"),
        dict(budget="Infinity"),
    ],
)
def test_invalid_limits(invalid):
    with pytest.raises(ValueError):
        a.Limits(**invalid)


def test_missing_or_drifted_data_never_passes():
    sample = meta()
    sample["observations"][Q]["version"] = "changed"
    del sample["catalog"][M]["pricing"]["prompt"]
    sample["catalog"][G]["id"] = "unknown"
    x = a.decide(snap(sample), P, a.Limits())
    assert x["choice"] is None and x["config"] is None
    assert {w for r in x["ranking"] for w in r["reasons"]} >= {
        "Version mismatch",
        "Missing price",
        "Unverified deployment",
    }
    assert a.allocations(x) == {}
    assert a.decide(snap(at=CUTOFF + 8 * 86400), P, a.Limits())["eligible"] == []
    assert a.decide(snap(at=START - 2 * 86400), P, a.Limits())["eligible"] == []
    assert a.decide(snap(), P, a.Limits(accuracy=100))["config"] is None


def test_coverage_boundary_and_last_slot_export():
    history = [[0 if i < 77 else None, None, None, None, None, None] for i in range(96)]
    x = a.decide(snap(history=history), P, a.Limits())
    assert x["eligible"] == [G] and x["config"] is None
    assert x["ranking"][0]["coverage_pct"] == 80.21
    history[0][0] = None
    assert not a.decide(snap(history=history), P, a.Limits())["eligible"]
    assert a.decide(snap(history=history), P, a.Limits(coverage=79))["eligible"] == [G]


def test_random_is_exact_and_missing_excludes_every_strategy():
    sample = meta()
    sample["observations"][Q]["version"] = "other"
    d = a.decide(snap(sample), P, a.Limits())
    assert d["eligible"] == [G, M]
    v = [[0, 80, 0, 0, 0, 0], [None, 0, 0, 0, 0, 0], [20, 50, 0, 0, 0, 0]]
    exp = a.compare(d, NAMES, v, [True, True, False])
    assert (exp["matched"], exp["stable"], exp["excluded"]) == (2, 1, 1)
    random, price, latency, advisor = exp["results"]
    assert random["shared_pct"] == 75 and random["high_pct"] == 25
    assert random["shared_expected"] == 1.5
    assert price["models"] == latency["models"] == [M]
    assert advisor["shared_pct"] == 50 and advisor["same_version"]["shared_pct"] == 0
    assert all(r["shared_pct"] is None for r in a.compare(d, NAMES, [], [])["results"])


@pytest.fixture
def campaign(tmp_path, monkeypatch):
    folder = tmp_path / "watch"
    monkeypatch.setattr(watch72, "OUT", folder)
    monkeypatch.setattr(watch72, "PLAN", folder / "plan.json")
    watch72.init(START)
    (folder / "samples").mkdir()
    names = study.read_plan(folder)[1]

    def save(i, swapped=False, late=False):
        at = START + 900 * i
        info = meta()
        obs = info["observations"]
        for n in NAMES:
            resp = dict(status=200, at=study.iso(at), age=0)
            miner = "private-2" if (n == M if swapped else n == G) else "private-1"
            obs[n] = a.study.Observation(
                **obs[n],
                started_at=study.iso(at),
                details=resp,
                means=resp,
                active=["secret-instance"],
                owners={"secret-instance": [miner]},
            )
        data = dict(
            index=i,
            started=study.iso(at),
            scheduled=study.iso(at),
            finished=study.iso(at + (905 if late else 10)),
            pairs=watch72.pairs(names, obs),
            catalog=info["catalog"],
            observations={n: v.model_dump(mode="json") for n, v in obs.items()},
        )
        (folder / "samples" / f"{i:03}.json").write_text(json.dumps(data))

    for i in range(97):
        save(i)
    return folder, save


def test_holdout_cannot_affect_selection(campaign):
    folder, save = campaign
    now = CUTOFF + 20

    def get():
        return a.build(folder, P, a.Limits(), now)[0]

    base = get()
    assert base["selection"]["choice"] == G
    assert base["experiment"]["results"][-1]["shared_pct"] == 0
    for mode in a.MODES:
        alternate = a.build(folder, P, a.Limits(), now, mode=mode, tolerance=100)[0]
        assert alternate["experiment"] == base["experiment"]
        assert alternate["selection"] == base["selection"]
    save(96, swapped=True)
    changed = get()
    assert changed["selection"] == base["selection"]
    assert changed["experiment"]["results"][-1]["shared_pct"] == 100
    save(95, late=True)
    assert get()["selection"]["choice"] is None
    with pytest.raises(ValueError):
        a.build(folder, P, a.Limits(), CUTOFF - 1)


def test_bundle_and_exports(campaign, tmp_path, monkeypatch):
    folder, _ = campaign
    dest = tmp_path / "report"
    export = tmp_path / "pool.json"
    monkeypatch.setattr(a.time, "time", lambda: CUTOFF + 30)
    args = ["advisor", "--campaign", str(folder), "--out", str(dest)]
    assert main(args + ["--window", "selection", "--export", str(export)]) == 0
    assert read_template(export).members == [P, G]
    assert main(args + ["--export", str(export)]) == 2
    assert main(args + ["--export", str(folder / "new.json")]) == 2
    assert main(args + ["--out", str(folder / "results")]) == 2
    other = tmp_path / "other"
    other.mkdir()
    (other / "index.html").write_text("keep")
    assert main(args + ["--out", str(other)]) == 2
    assert (other / "index.html").read_text() == "keep"
    assert main(args + ["--budget", "0", "--export", str(tmp_path / "none.json")]) == 2
    assert not (tmp_path / "none.json").exists()
    for name in ("report.json", "index.html", "holdout.csv", "strategies.csv"):
        b = (dest / name).read_bytes()
        assert all(
            x not in b
            for x in (b"private-1", b"secret-instance", b"/*DATA*/", b"chute_id")
        )
    (dest / "STOP").touch()
    assert main(args + ["--follow"]) == 0
    monkeypatch.setattr(a.time, "time", lambda: START + 288 * 900)
    assert main(args + ["--follow"]) == 0
    result = json.loads((dest / "report.json").read_bytes())
    assert result["final"] and result["experiment"]["slots"] == 192
    assert result["experiment"]["matched"] == 1
    assert result["latest"]["config"] is None
