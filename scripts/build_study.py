"""Publish the two existing traces and a strictly projected 190-pair summary."""

import json
from hashlib import sha256
from itertools import combinations
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = 1798558597
INTERVAL = 900
SLOTS = 288
PRIMARY = "thinkingmachines/Inkling-2-Mini-TEE"
BACKUPS = ("Qwen/Qwen3.5-27B-TEE", "dealignai/GLM-5.3-Flash-UNCENSORED-TEE")


def concentration(row, backup):
    (pair,) = row["pairs"]
    if (pair["left"], pair["right"]) != (PRIMARY, backup) or row[
        "source"
    ] != "campaign":
        raise ValueError("Unexpected study pair")
    value = pair["pct"]
    if value is not None and (type(value) not in (int, float) or not 0 <= value <= 100):
        raise ValueError("Invalid percentage")
    status = "unknown" if value is None else "blocked" if value else "pass"
    if row["status"] != status or pair["status"] != status:
        raise ValueError("Inconsistent evidence")
    return value


def study(before, after):
    if not 0 < len(before) == len(after) <= SLOTS:
        raise ValueError("Wait for both pool histories to finish writing")
    rows = []
    for i, (a, b) in enumerate(zip(before, after)):
        if a["slot"] != i or b["slot"] != i or a["checked_at"] != b["checked_at"]:
            raise ValueError("Unaligned slots")
        checked = datetime.fromisoformat(a["checked_at"])
        timestamp = int(checked.timestamp())
        if not checked.tzinfo or not 0 <= timestamp - START - INTERVAL * i < INTERVAL:
            raise ValueError("Unexpected study time")
        rows.append(
            [timestamp, concentration(a, BACKUPS[0]), concentration(b, BACKUPS[1])]
        )
    return dict(start=START, interval=INTERVAL, slots=SLOTS, rows=rows)


def with_summary(data, report):
    rows = data["rows"]
    n = len(rows)
    names = report["models"]
    # Pin this campaign's ordered public catalog, never arbitrary input strings.
    if (
        sha256(json.dumps(names).encode()).hexdigest()
        != "2ad9675b357e1475e6d9a9c7cddb617afe815c24538b10c7e54e0af7a218fea1"
    ):
        raise ValueError("Unexpected public catalog")
    start = datetime.fromisoformat(report["start"])
    end = datetime.fromisoformat(report["end"])
    missed = report["missed"]
    final = report["final"]
    if (
        not start.tzinfo
        or not end.tzinfo
        or start.timestamp() != START
        or end.timestamp() != START + SLOTS * INTERVAL
        or report["planned"] != SLOTS
        or report["interval_seconds"] != INTERVAL
        or type(missed) is not int
        or not 0 <= missed <= n
        or report["recorded"] + missed != n
        or type(final) is not bool
        or final
        and n != SLOTS
    ):
        raise ValueError("Unaligned window")
    matched = [(a, b) for _, a, b in rows if a is not None and b is not None]
    c = report["comparison"]
    if (c["slots"], c["comparable"], c["original_shared"], c["repaired_shared"]) != (
        n,
        len(matched),
        sum(a > 0 for a, b in matched),
        sum(b > 0 for a, b in matched),
    ):
        raise ValueError("Unaligned paired results")
    matrix = []
    for ids, pair in zip(combinations(names, 2), report["pairs"], strict=True):
        counts = [
            pair[key] for key in ("valid", "shared", "high", "longest_high_slots")
        ]
        valid, shared, high, run = counts
        if (
            (pair["left"], pair["right"]) != ids
            or any(type(x) is not int for x in counts)
            or not 0 <= run <= high <= shared <= valid <= n - missed
            or bool(run) != bool(high)
        ):
            raise ValueError("Invalid pair summary")
        for j, backup in enumerate(BACKUPS, 1):
            if set(ids) == {PRIMARY, backup}:
                values = [row[j] for row in rows if row[j] is not None]
                if [
                    len(values),
                    sum(v > 0 for v in values),
                    sum(v >= 80 for v in values),
                ] != counts[:3]:
                    raise ValueError("Pair differs from published trace")
        matrix.append(counts)
    if sum(p[0] for p in matrix) != report["valid_pairs"]:
        raise ValueError("Invalid coverage")
    return dict(
        data, report=dict(models=names, counts=matrix, missed=missed, final=final)
    )


def read_study(root=ROOT):
    folder = root / "output/v06/campaign"
    data = study(
        *(
            json.loads((folder / key / "history.json").read_bytes())
            for key in ("original", "repaired")
        )
    )
    return with_summary(
        data, json.loads((root / "output/v07/study/summary.json").read_bytes())
    )


def render(data):
    return "const STUDY = " + json.dumps(data, allow_nan=False) + ";\n"


if __name__ == "__main__":
    data = read_study()
    (ROOT / "demo/study.js").write_text(render(data), encoding="ascii", newline="\n")
    print(f"Published locally: {len(data['rows'])} study slots")
