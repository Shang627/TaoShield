"""Freeze a selection using local evidence before the first scheduled observation."""

import json
import sys
import time

from preflight_week import ROOT, OUT, REFRESH, PRIMARIES
from taoshield import prospective as p, study, tickets


def main():
    plan = p.protocol(
        ROOT / "output/watch72",
        REFRESH,
        tickets.read(OUT / "decision.json"),
        PRIMARIES,
        time.time(),
    )
    for group in plan["groups"]:
        print(group["primary"], len(group["eligible"]), group["choices"], flush=True)
    if sys.argv[1:] == ["--preview"]:
        return
    if len(sys.argv) != 3:
        raise SystemExit("Supply start epoch and task name")
    start = int(sys.argv[1])
    if not 3 < start - time.time() < 180:
        raise ValueError("Expected a future start")
    plan.update(
        start=start,
        start_utc=study.iso(start),
        end_utc=study.iso(start + p.SLOTS * p.STEP),
        task=sys.argv[2],
        frozen=study.iso(time.time()),
    )
    for name, body in (
        ("plan.json", json.dumps(plan, indent=2, allow_nan=False)),
        ("plan.sha256", p.digest(plan)),
    ):
        with (OUT / name).open("x", encoding="utf8") as f:
            f.write(body + "\n")
    print("Frozen", plan["start_utc"], plan["end_utc"], p.digest(plan))


if __name__ == "__main__":
    main()
