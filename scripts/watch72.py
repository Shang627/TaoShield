"""Bounded public observation campaign. One invocation per scheduled slot."""

import csv
import json
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from io import StringIO
from itertools import combinations
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taoshield import live
from taoshield.domain import ownership
from taoshield.models import Entry
from taoshield.policy import common
from taoshield.storage import atomic_write, load

OUT = (
    ROOT.parent / "watch72"
    if ROOT.name == "watch72-runtime"
    else ROOT / "output" / "watch72"
)
PLAN = OUT / "plan.json"
INTERVAL = 900
SLOTS = 288


def iso(ts):
    return datetime.fromtimestamp(ts, UTC).isoformat()


def write(path, data):
    atomic_write(path, json.dumps(data, ensure_ascii=False, indent=2))


def init(epoch):
    names = list(load().catalog.models)
    if len(names) != 20:
        raise ValueError("Expected 20 models")
    OUT.mkdir(parents=True, exist_ok=True)
    with PLAN.open("x", encoding="utf8") as f:
        json.dump(
            dict(
                start=epoch,
                start_utc=iso(epoch),
                end_utc=iso(epoch + SLOTS * INTERVAL),
                interval_seconds=INTERVAL,
                slots=SLOTS,
                models=names,
            ),
            f,
            indent=2,
        )


def slot_at(start, now):
    return int((now - start) // INTERVAL)


def counts(obs):
    values, error, uncertain = ownership(obs)
    if error or uncertain or not values:
        return None
    return dict(counts=values, total=sum(values.values()))


def pairs(names, obs):
    rows = []
    entries = {n: counts(obs.get(n)) for n in names}
    for left, right in combinations(names, 2):
        a, b = entries[left], entries[right]
        pct = None
        if (
            a
            and b
            and abs((obs[left].started_at - obs[right].started_at).total_seconds())
            <= 120
        ):
            pct = common(a, b)[1]["pct"]
        rows.append([left, right, pct])
    return rows


def capture(names):
    # Do not lose all 19 other observations if a model leaves the catalogue.
    with live.lease(), requests.Session() as client:
        client.trust_env = False
        data = live.fetch(client, live.CATALOG)["data"]
        chosen = {m["id"]: m for m in data if m.get("id") in names}
        ids = Counter(m.get("chute_id") for m in chosen.values())
        obs = {}
        meta = {}
        failures = 0
        for name in names:
            m = chosen.get(name)
            if not m or not m.get("chute_id") or ids[m["chute_id"]] != 1:
                continue
            try:
                model = Entry(chute_id=m["chute_id"])
            except ValueError:
                continue
            meta[name] = dict(
                id=str(model.chute_id),
                pricing={
                    k: (m.get("pricing") or {}).get(k) for k in ("prompt", "completion")
                },
            )
            if failures >= 3 or live.cooldown():
                break
            obs[name] = live.observe(client, name, str(model.chute_id))
            failures = failures + 1 if obs[name].error else 0
            if "429" in (obs[name].error or ""):
                break
            time.sleep(0.35)
        return meta, obs


def report(plan, index):
    rows = []
    totals = Counter()
    table = StringIO()
    csv_out = csv.writer(table, lineterminator="\n")
    csv_out.writerow(
        ["slot", "scheduled_utc", "observed_utc", "left", "right", "common_pct"]
    )
    for i in range(min(index + 1, SLOTS)):
        path = OUT / "samples" / f"{i:03}.json"
        if not path.exists():
            totals["missed"] += 1
            continue
        s = json.loads(path.read_bytes())
        row = {
            k: s[k]
            for k in (
                "index",
                "scheduled",
                "started",
                "finished",
                "models_valid",
                "valid",
                "shared",
                "high",
                "error",
            )
        }
        rows.append(row)
        for k in ("valid", "shared", "high"):
            totals[k] += s[k]
        for pair in s["pairs"]:
            csv_out.writerow([i, s["scheduled"], s["started"], *pair])
    status = dict(
        start=plan["start_utc"],
        end=plan["end_utc"],
        planned=SLOTS,
        next=iso(plan["start"] + (index + 1) * INTERVAL) if index < SLOTS else None,
        finished=index >= SLOTS,
        recorded=len(rows),
        missed=totals["missed"],
        pairs_valid=totals["valid"],
        pairs_unknown=len(rows) * 190 - totals["valid"],
        shared=totals["shared"],
        at_least_80=totals["high"],
        rounds=rows,
    )
    atomic_write(OUT / "pairs.csv", table.getvalue())
    write(OUT / "status.json", status)
    lines = [
        "# TaoShield · 72h public SN64 monitor",
        "",
        f"UTC {status['start']} → {status['end']}",
        "",
        f"Recorded {len(rows)}/{SLOTS} · missed {status['missed']} · valid pairs {totals['valid']} · unknown {status['pairs_unknown']}",
        "",
        "Blank values mean unknown. No historical backfill. A shared identity is not a measured outage.",
        "",
        "| Slot | Started UTC | Usable models | Valid pairs | Shared | ≥80% | Error |",
        "|---:|---|---:|---:|---:|---:|---|",
    ]
    for r in reversed(rows):
        lines.append(
            f"|{r['index']}|{r['started']}|{r['models_valid']}|{r['valid']}|{r['shared']}|{r['high']}|{r['error'] or ''}|"
        )
    atomic_write(OUT / "status.md", "\n".join(lines) + "\n")


def tick():
    plan = json.loads(PLAN.read_bytes())
    start = plan["start"]
    now = time.time()
    i = slot_at(start, now)
    if i < 0:
        return
    target = OUT / "samples" / f"{i:03}.json"
    if i < SLOTS and not target.exists() and now - start - i * INTERVAL < 300:
        names = plan["models"]
        meta, obs, error = {}, {}, None
        try:
            meta, obs = capture(names)
        except Exception as exc:
            error = type(exc).__name__
        rows = pairs(names, obs)
        valid = [r[2] for r in rows if r[2] is not None]
        item = dict(
            index=i,
            scheduled=iso(start + i * INTERVAL),
            started=iso(now),
            finished=iso(time.time()),
            models_valid=sum(counts(v) is not None for v in obs.values()),
            valid=len(valid),
            shared=sum(v > 0 for v in valid),
            high=sum(v >= 80 for v in valid),
            error=error or ("cooldown" if live.cooldown() else None),
            catalog=meta,
            observations={n: v.model_dump(mode="json") for n, v in obs.items()},
            pairs=rows,
        )
        write(target, item)
    report(plan, i)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "init":
        init(int(sys.argv[2]))
    elif sys.argv[1:] == ["tick"]:
        tick()
    elif sys.argv[1:] == ["report"]:
        plan = json.loads(PLAN.read_bytes())
        report(plan, slot_at(plan["start"], time.time()))
    else:
        raise SystemExit("Use init <epoch>, tick or report")
