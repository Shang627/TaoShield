"""One-time migration. Read the lab archive without modifying it or contacting Chutes."""

import json
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT.parent / "sn64-lab"
WATCH = LAB / "watch24"


def read(p):
    return json.loads(p.read_text("utf-8"))


def utc(ts):
    return datetime.fromtimestamp(ts, UTC).isoformat()


def convert(o):
    row = dict(
        started_at=utc(o["ts"]),
        version=o.get("version"),
        error=o.get("error"),
        active=o.get("active", []),
        owners={k: [h] for k, h in o.get("keys", {}).items()},
    )
    for part in ("details", "means"):
        if meta := o.get(part):
            row[part] = dict(
                at=meta["at"],
                status=meta["status"],
                date=parsedate_to_datetime(meta["Date"]).isoformat()
                if "Date" in meta
                else None,
                age=meta.get("Age"),
            )
    return row


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(ROOT))
    from taoshield.models import Bundle

    plan = read(WATCH / "plan.json")
    raw = read(LAB / "snapshot-20261226-163725.json")
    cat = {
        m["name"]: dict(
            chute_id=m["id"],
            caps=m["caps"],
            pricing={k: m["pricing"][k] for k in ("prompt", "completion")},
        )
        for m in raw["sample"]
    }
    focus = list(read(WATCH / "samples" / "001.json")["models"])
    frames = []
    for i in range(plan["slots"]):
        f = WATCH / "samples" / f"{i:03}.json"
        obs = (
            {k: convert(v) for k, v in read(f)["models"].items()}
            if f.exists()
            else None
        )
        frames.append(
            dict(
                frame_id=str(i),
                scheduled_at=utc(plan["start"] + i * plan["period"]),
                targets=focus if i % 12 else list(cat),
                observations=obs,
            )
        )
    a, b = "thinkingmachines/Inkling-2-Mini-TEE", "Qwen/Qwen3.5-27B-TEE"
    bundle = Bundle(
        schema_version="1",
        rules_version="1.0",
        source="sample",
        config=dict(
            primary=a, backup=b, candidates=[m for m in cat if m not in (a, b)]
        ),
        frames=frames,
        selection=dict(frame_id="132"),
        catalog=dict(captured_at=raw["start"], models=cat),
    )
    (ROOT / "taoshield/data/sample.json").write_text(
        bundle.model_dump_json(exclude_unset=True), "utf-8"
    )
    (ROOT / "pool.json").write_text(bundle.config.model_dump_json(indent=2), "utf-8")
    print(len(frames), "scheduled,", len(cat), "models")
