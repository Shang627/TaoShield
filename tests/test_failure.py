import csv
from pathlib import Path

import pytest

from scripts.build_failure import read_demo, report
from taoshield import failure, study


def test_cross_model_removal_and_tie_order():
    counts = [{"z": 2, "a": 2}, {"a": 4}, {"b": 2, "z": 5}]
    row = failure.project(counts)
    assert row == [[4, 2, 4], [4, 4, 4], [7, 0, 5]]
    partial = failure.summarize([row], [1], 1)
    assert partial["empty_slots"] == 0 and partial["backup_loss_pct"] == 100
    assert partial["backup_survives_given_primary_empty_pct"] is None
    broad = failure.summarize([row, None], [1, 2], 2)
    assert broad == dict(
        matched=1, excluded=1, choices=2, primary_empty=1, empty_slots=0.5,
        empty_pct=50, backup_loss_pct=85.71, backup_survives_given_primary_empty_pct=50,
    )


def test_exclusions_and_invalid_inputs():
    assert failure.summarize([None], [1], 1)["empty_pct"] is None
    for counts in ([], [{"m": 1}, {}], [{"m": 0}, {"b": 2}], [{"m": True}, {"b": 2}]):
        with pytest.raises(ValueError):
            failure.project(counts)
    for ids, shock in (([], 1), ([0], 1), ([2], 2), ([1], 3)):
        with pytest.raises(ValueError):
            failure.summarize([[[1, 1, 1], [2, 1, 1]]], ids, shock)


def test_snapshot_requires_fresh_unambiguous_evidence():
    def obs(start=0, age=0, owners=("a",)):
        meta = dict(at=study.iso(start), status=200, age=age)
        return dict(started_at=study.iso(start), details=meta, means=meta,
                    active=["instance"], owners={"instance": list(owners)})

    def run(other):
        return failure.snapshot({"observations": {"A": obs(), "B": other}}, ["A", "B"])

    assert run(obs(120)) == [[1, 1, 1], [1, 1, 1]]
    for other in (None, obs(121), obs(age=300), obs(age=None), obs(owners=("a", "b"))):
        assert run(other) is None


def test_offline_release_reproduces_every_summary():
    root = Path(__file__).resolve().parents[1]
    data = read_demo()
    with (root / "docs/v09-results.csv").open(encoding="utf8") as f:
        expected = list(csv.DictReader(f))
    actual = report(data)
    assert len(actual) == len(expected) == 28
    for row, target in zip(actual, expected):
        assert {k: "" if v is None else str(v) for k, v in row.items()} == target
