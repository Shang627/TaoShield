"""Acquire an independent, unscored decision snapshot. Public GETs only."""

import json
import sys
import time
from pathlib import Path


import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taoshield import live, study, tickets  # noqa: E402
from taoshield.models import PoolConfig  # noqa: E402
from taoshield.storage import atomic_write  # noqa: E402

OUT = ROOT / "output/v10"
REFRESH = ROOT / "output/v08/refresh"
PRIMARIES = [study.PRIMARY, "google/gemma-4-26B-A4B-it-TEE", "Qwen/Qwen4-35B-A3B-TEE"]


def acquire():
    _, scores, _ = tickets.rescore(REFRESH)
    names = list(dict.fromkeys(PRIMARIES + sorted(scores)))
    if len(names) != 10:
        raise ValueError("Expected the nine tested backups plus Inkling")
    with live.lease(), requests.Session() as client:
        client.trust_env = False
        catalog = live.read_catalog(
            client, PoolConfig(model=",".join(PRIMARIES), candidates=names[3:])
        )
        obs = {}
        failures = 0
        for name in names:
            if name not in catalog.models:
                continue
            item = live.observe(client, name, str(catalog.models[name].chute_id))
            obs[name] = item.model_dump(mode="json")
            print(
                name,
                len(item.active),
                item.error or "OK",
                "primary"
                if name not in scores
                else "same"
                if item.version == scores[name]["version"]
                else "changed",
                flush=True,
            )
            failures = failures + 1 if item.error else 0
            if failures >= 3 or live.cooldown():
                break
            time.sleep(0.35)
    return dict(
        at=study.iso(time.time()),
        catalog=catalog.model_dump(mode="json"),
        observations=obs,
    )


if __name__ == "__main__":
    if (OUT / "plan.json").exists():
        raise SystemExit("Decision already frozen")
    atomic_write(OUT / "decision.json", json.dumps(acquire(), allow_nan=False))
