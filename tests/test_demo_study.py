from datetime import UTC, datetime
import json
from itertools import combinations
from pathlib import Path

import pytest

from scripts.build_study import BACKUPS, PRIMARY, START, study, with_summary


def row(backup, pct):
    status = "unknown" if pct is None else "blocked" if pct else "pass"
    return {
        "slot": 0,
        "source": "campaign",
        "checked_at": datetime.fromtimestamp(START, UTC).isoformat(),
        "status": status,
        "pairs": [
            dict(
                left=PRIMARY,
                right=backup,
                pct=pct,
                status=status,
                shared_identity="private",
            )
        ],
    }


def test_public_allowlist():
    data = study([row(BACKUPS[0], None)], [row(BACKUPS[1], 0)])
    assert data == dict(start=START, slots=288, interval=900, rows=[[START, None, 0]])


def test_matrix_allowlist_and_alignment():
    models = list(
        json.loads(
            (
                Path(__file__).resolve().parents[1] / "taoshield/data/sample.json"
            ).read_bytes()
        )["catalog"]["models"]
    )
    data = study([row(BACKUPS[0], 0)], [row(BACKUPS[1], 0)])
    report = dict(
        start=datetime.fromtimestamp(START, UTC).isoformat(),
        end=datetime.fromtimestamp(START + 288 * 900, UTC).isoformat(),
        models=models,
        planned=288,
        interval_seconds=900,
        recorded=1,
        missed=0,
        valid_pairs=190,
        final=False,
        comparison=dict(slots=1, comparable=1, original_shared=0, repaired_shared=0),
        pairs=[
            dict(
                left=a,
                right=b,
                valid=1,
                shared=0,
                high=0,
                longest_high_slots=0,
                miner="private",
            )
            for a, b in combinations(models, 2)
        ],
        extra="private",
    )
    result = with_summary(data, report)
    assert len(result["report"]["counts"]) == 190 and "private" not in json.dumps(
        result
    )
    for change in [
        dict(recorded=2),
        dict(final=True),
        dict(models=["private"] * 20),
        dict(pairs=report["pairs"][:-1]),
    ]:
        with pytest.raises(ValueError):
            with_summary(data, {**report, **change})
    report["pairs"][0]["shared"] = True
    with pytest.raises(ValueError):
        with_summary(data, report)


@pytest.mark.parametrize("pct", [-1, 101, float("nan"), "0", True])
def test_invalid_percentage(pct):
    with pytest.raises(ValueError):
        study([row(BACKUPS[0], pct)], [row(BACKUPS[1], 0)])


def test_reject_unpaired_slots():
    a, b = row(BACKUPS[0], 80), row(BACKUPS[1], 0)
    with pytest.raises(ValueError):
        study([a], [])
    with pytest.raises(ValueError):
        study([b], [a])
    b["slot"] = 1
    with pytest.raises(ValueError):
        study([a], [b])
