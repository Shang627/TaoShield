import csv
import json
from zipfile import ZipFile
import pytest
from scripts import watch72
from taoshield import study
from taoshield.__main__ import main
from taoshield.models import Observation


@pytest.fixture
def sample(tmp_path, monkeypatch):
    folder = tmp_path / "campaign"
    monkeypatch.setattr(watch72, "OUT", folder)
    monkeypatch.setattr(watch72, "PLAN", folder / "plan.json")
    watch72.init(0)
    (folder / "samples").mkdir()
    start, names = study.read_plan(folder)

    def obs(key):
        meta = dict(at=study.iso(0), status=200, age=0)
        return Observation(
            started_at=study.iso(0),
            details=meta,
            means=meta,
            active=["secret-instance"],
            owners={"secret-instance": [key]},
        )

    records = {
        study.PRIMARY: obs("private-a"),
        study.ORIGINAL: obs("private-a"),
        study.REPAIRED: obs("private-b"),
    }
    raw = dict(
        index=0,
        scheduled=study.iso(0),
        started=study.iso(0),
        pairs=watch72.pairs(names, records),
        observations={k: v.model_dump(mode="json") for k, v in records.items()},
    )
    (folder / "samples/000.json").write_text(json.dumps(raw))
    return folder, start, names


def test_matched_and_export(sample, tmp_path):
    r, t, rows = study.analyze(*sample, now=901)
    assert not r["final"] and r["recorded"] == 1 and r["missed"] == 0
    assert r["valid_pairs"] == 3 and r["unknown_pairs"] == 187
    assert len(r["pairs"]) == 190 and r["ranking"] == [r["original_index"]]
    assert (
        r["comparison"]["original_pct"] == 100 and r["comparison"]["repaired_pct"] == 0
    )
    out = tmp_path / "report"
    study.publish(out, r, t, rows)
    with ZipFile(out / "TaoShield-study.zip") as z:
        assert set(z.namelist()) == {
            "summary.json",
            "observations.csv",
            "pairs.csv",
            "index.html",
        }
        assert b"TaoShield-study.zip" not in z.read("index.html")
        assert all(
            b"private-" not in z.read(n) and b"secret-instance" not in z.read(n)
            for n in z.namelist()
        )
    with (out / "observations.csv").open() as f:
        obs = list(csv.DictReader(f))
        assert (
            len(obs) == 190
            and sum(s["state"] == "unknown" and not s["common_pct"] for s in obs) == 187
        )
    assert "/*DATA*/" not in (out / "index.html").read_text(encoding="utf8")


def test_window_boundaries(sample):
    r, _, _ = study.analyze(*sample, now=1800)
    assert r["missed"] == 1 and r["unknown_pairs"] == 187 and not r["ranking"]
    assert r["comparison"]["excluded"] == 1 and r["comparison"]["slots"] == 2
    end = 288 * 900
    assert not study.analyze(*sample, now=end - 1)[0]["final"]
    r, _, _ = study.analyze(*sample, now=end)
    assert r["final"] and r["missed"] == 287
    assert len(r["days"]) == 3 and r["days"][1]["original_pct"] is None


def test_disagreement_and_separate_output(sample):
    folder = sample[0]
    path = folder / "samples/000.json"
    raw = json.loads(path.read_bytes())
    raw["pairs"][0][2] = 0
    path.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="disagree"):
        study.analyze(*sample, now=1)
    assert (
        main(["study", "--campaign", str(folder), "--out", str(folder / "nested")]) == 2
    )
    assert not (folder / "nested").exists()


def test_gaps_and_threshold():
    s = study.describe("a", "b", [80, 95, None, 100, 0, 79.99])
    assert (s["longest_high_slots"], s["valid"], s["high"]) == (2, 5, 3)
    c = study.matched([[None, 0], [0, None], [0, 0], [40, 80], [90, 0]], 0, 1)
    assert (c["higher"], c["lower"], c["equal"], c["excluded"]) == (1, 1, 1, 2)


def test_automatic_final_refresh(sample, tmp_path, monkeypatch):
    # Last sample can precede the formal end of the study.
    clock = iter([288 * 900 - 1, 288 * 900])
    monkeypatch.setattr(
        study,
        "time",
        type("Clock", (), {"time": lambda: next(clock), "sleep": lambda n: None}),
    )
    stages = []
    monkeypatch.setattr(
        study, "publish", lambda out, r, *rest: stages.append(r["final"])
    )
    study.follow(sample[0], tmp_path / "report", True)
    assert stages == [False, True]
