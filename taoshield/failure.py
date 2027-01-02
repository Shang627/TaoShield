"""Counterfactual miner removal. Only numeric projections leave the raw sample."""

def percent(part, total):
    return round(100 * part / total, 2) if total else None


def project(counts):
    """Each triple is [visible, lost with largest, lost with all primary miners]."""
    if len(counts) < 2 or any(
        not row or any(type(n) is not int or n < 1 for n in row.values())
        for row in counts
    ):
        raise ValueError("Missing or invalid instance counts")
    primary = counts[0]
    largest = min(primary, key=lambda k: (-primary[k], k))
    return [
        [sum(row.values()), row.get(largest, 0), sum(row.get(k, 0) for k in primary)]
        for row in counts
    ]


def snapshot(sample, names):
    """Require every candidate to be comparable to the primary."""
    from .domain import ownership
    from .models import Observation

    records = [sample["observations"].get(n) for n in names]
    if not all(records):
        return None
    parsed = [Observation.model_validate(obs) for obs in records]
    counts = []
    for obs in parsed:
        values, error, uncertain = ownership(obs)
        skew = abs((obs.started_at - parsed[0].started_at).total_seconds())
        if error or uncertain or skew > 120:
            return None
        counts.append(values)
    return project(counts)


def summarize(rows, backups, scenario):
    """Integrate a uniform fixed choice. Never impute unknown rows as healthy."""
    if not backups or scenario not in (1, 2):
        raise ValueError("Invalid selection")
    matched = [row for row in rows if row is not None]
    loss = []
    for row in matched:
        primary_down = row[0][0] == row[0][scenario]
        for j in backups:
            if not 0 < j < len(row):
                raise ValueError("Not a backup")
            total, removed = row[j][0], row[j][scenario]
            loss.append((primary_down, total == removed, removed / total))
    n = len(loss)
    empty = sum(a and b for a, b, _ in loss)
    primary = sum(a for a, _, _ in loss)
    return {
        "matched": len(matched),
        "excluded": len(rows) - len(matched),
        "choices": len(backups),
        "primary_empty": primary // len(backups),
        "empty_slots": round(empty / len(backups), 4),
        "empty_pct": percent(empty, n),
        "backup_loss_pct": round(100 * sum(x for _, _, x in loss) / n, 2) if n else None,
        "backup_survives_given_primary_empty_pct": percent(primary - empty, primary),
    }
