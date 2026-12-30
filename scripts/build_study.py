"""Export only public times and pair percentages from the current watch72 study."""

import json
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


def read_study():
    folder = ROOT / "output/v06/campaign"
    return study(
        *(
            json.loads((folder / key / "history.json").read_bytes())
            for key in ("original", "repaired")
        )
    )


def render(data):
    return "const STUDY = " + json.dumps(data, allow_nan=False) + ";\n"


if __name__ == "__main__":
    data = read_study()
    (ROOT / "demo/study.js").write_text(render(data), encoding="ascii", newline="\n")
    print(f"Published locally: {len(data['rows'])} study slots")
