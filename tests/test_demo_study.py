from datetime import UTC, datetime

import pytest

from scripts.build_study import BACKUPS, PRIMARY, START, study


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
