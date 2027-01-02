"""Export reviewed aggregate fields from one completed local status file."""

from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taoshield import lab, prospective, tickets  # noqa: E402

OUT = ROOT / "output/v10"
DEMO = ROOT / "demo"


def export():
    plan = prospective.read_plan(OUT)
    s = tickets.read(OUT / "status.json")
    drill = tickets.read(OUT / "drill.json")
    if s["plan"] != prospective.digest(plan) or s["recorded"] < 1:
        raise ValueError("Missing study or mismatched plan")
    if drill["paid_calls"] or len(drill["traces"]) != 30 or drill["timeout_ms"] != 100:
        raise ValueError("Expected the local 30-ticket timeout drill")
    trace = []
    for t in drill["traces"]:
        if (
            t["primary"] != "timeout"
            or not t["fallback"]
            or t["estimated_usd"] != "0.001288"
        ):
            raise ValueError("Mixed drill settings")
        trace.append([t["projected_ms"], t["correct"] is True])
    groups = {g["primary"]: lab.frontier(g) for g in plan["groups"]}
    meta = {
        k: s[k]
        for k in (
            "plan",
            "as_of",
            "start",
            "end",
            "elapsed",
            "recorded",
            "missed",
            "planned",
            "final",
            "frozen_at",
            "expired_after",
        )
    }
    meta.update(
        invalid=len(s["invalid"]),
        errors=sum(s["errors"].values()),
        changes={
            k: sum(s["changes"][k].values()) for k in ("changed", "missing", "repriced")
        },
        decision=plan["decision"],
        baseline=plan["baseline_end"],
    )
    columns = "day primary strategy backup versions shock shared_pct matched excluded choices primary_empty empty_slots empty_pct backup_loss_pct backup_survives_given_primary_empty_pct".split()
    rows = [{k: r[k] for k in columns} for r in s["metrics"]]
    if any(
        r["primary"] not in groups
        or r["strategy"] not in plan["rules"]
        or r["backup"] not in plan["models"] + ["uniform"]
        for r in rows
    ):
        raise ValueError("Unexpected metric label")
    if len(groups) != 3 or len(rows) != 60 * (1 + (s["elapsed"] + 95) // 96):
        raise ValueError(
            "Expected five rules, three primaries, two shocks and two version filters"
        )
    payload = json.dumps(
        dict(meta=meta, options=groups, rows=rows, trace=trace),
        allow_nan=False,
        separators=(",", ":"),
    )
    (DEMO / "week-data.js").write_text(
        "window.WEEK_DATA=" + payload + ";\n", encoding="utf8", newline="\n"
    )
    from taoshield.study import csv_text

    (DEMO / "week.csv").write_text(
        csv_text(columns, [list(r.values()) for r in rows]),
        encoding="utf8",
        newline="\n",
    )
    print(meta)


if __name__ == "__main__":
    export()
