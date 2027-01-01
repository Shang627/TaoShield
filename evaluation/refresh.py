"""One bounded local tickets-v1 run against the pre-screened v0.8 pool."""

import argparse
from collections import Counter
from decimal import Decimal
import json
import os
from random import Random
import time

import requests

import run90
from score import MODELS, ROOT, rows
from taoshield import advisor, live
from taoshield.models import PoolConfig, Task, Usage

OUT = ROOT.parent / "output/v08/refresh"
PRIMARY = run90.MAIN
CORE = [
    *MODELS.values(),
    "dealignai/DeepSeek-V4.1-Flash-1214-UNCENSORED-TEE",
    "Qwen/Qwen4-35B-A3B-TEE",
    "google/gemma-4-31B-turbo-TEE",
]
FULL = CORE + [
    "orcarouter/Qwen3.8-27B-Uncensored-TEE",
    "Qwen/Qwen3.8-27B-TEE",
    "Qwen/Qwen3.6-27B-TEE",
]


def schedule(names):
    spec = run90.plan()
    source = json.loads((ROOT.parent / "taoshield/static/inference.json").read_bytes())
    if {k: spec[k] for k in source["settings"]} != source["settings"]:
        raise ValueError("Settings changed")
    tasks = rows(ROOT / "tasks.jsonl")
    if len(tasks) != 30 or {t["id"]: t["text"] for t in tasks} != {
        c["id"]: c["text"] for c in source["cases"]
    }:
        raise ValueError("Ticket mismatch")
    rng = Random(132228)
    rng.shuffle(tasks)
    order = list(names)
    rng.shuffle(order)
    jobs = []
    for i, t in enumerate(tasks):
        j = i % len(names)
        if j == 0:
            rng.shuffle(order)
        jobs.extend(dict(t, model=m) for m in order[j:] + order[:j])
    spec["jobs"] = jobs
    return spec


def scan(names):
    cfg = PoolConfig(primary=PRIMARY, backup=names[0], candidates=names[1:])
    with live.lease(), requests.Session() as client:
        client.trust_env = False
        cat = live.read_catalog(client, cfg)
        seen = Counter(m.chute_id for m in cat.models.values())
        result = {}
        for name in [PRIMARY, *names]:
            m = cat.models.get(name)
            if (
                not m
                or seen[m.chute_id] != 1
                or advisor.capabilities(m.caps, Task())["state"] != "pass"
            ):
                continue
            if name != PRIMARY:
                cost = advisor.price(m, Usage())
                if (
                    not cost
                    or Decimal(cost) > advisor.Limits().budget
                    or "json_mode" not in m.caps.supported_features
                ):
                    continue
            ident = str(m.chute_id)
            data = live.fetch(client, live.BASE + ident)
            if (
                data.get("name") != name
                or data.get("chute_id") != ident
                or not data.get("version")
                or not any(
                    i.get("active") and i.get("verified") for i in data["instances"]
                )
            ):
                continue
            result[name] = dict(
                chute_id=ident,
                version=data["version"],
                rates=m.pricing.model_dump(mode="json"),
            )
            time.sleep(0.35)
    if PRIMARY not in result:
        raise ValueError("Missing primary")
    return dict(at=run90.now(), models=result, catalog=cat.model_dump(mode="json"))


def preflight(names, limit):
    check = scan(names)
    selected = [n for n in names if n in check["models"]]
    total = sum(run90.reserve(check["models"][n]["rates"]) * 30 for n in selected)
    print(
        "Ready",
        len(selected),
        "Reserve USD",
        total,
        "Excluded",
        sorted(set(names) - set(selected)),
        flush=True,
    )
    if total > limit or len(selected) < 2:
        raise ValueError("Check budget and models")
    return check, selected, total


def execute(key, names, limit):
    OUT.mkdir(parents=True, exist_ok=True)
    with live.exclusive(OUT / ".run.lock"):
        if (OUT / "plan.json").exists() or (OUT / "results.jsonl").exists():
            raise ValueError("Batch already started")
        check, selected, total = preflight(names, limit)
        spec = schedule(selected)
        run90.save(OUT / "preflight.json", check)
        run90.save(
            OUT / "plan.json",
            dict(
                started=run90.now(),
                limit=str(limit),
                reserved=str(total),
                names=selected,
                **spec,
            ),
        )
        failures = 0
        spent = Decimal(0)
        with (
            requests.Session() as client,
            (OUT / "results.jsonl").open("x", encoding="utf8") as f,
        ):
            client.trust_env = False
            for i, job in enumerate(spec["jobs"], 1):
                if (OUT / "STOP").exists():
                    raise ValueError("Manual stop")
                rates = check["models"][job["model"]]["rates"]
                if spent + run90.reserve(rates) > limit:
                    raise ValueError("Budget exhausted")
                run90.save(
                    OUT / "inflight.json",
                    dict(id=job["id"], model=job["model"], started=run90.now()),
                )
                row = run90.invoke(client, key, job, spec, rates)
                if key in row.get("text", ""):
                    raise ValueError("Invalid response")
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
                (OUT / "inflight.json").unlink()
                spent += Decimal(row["reserved_usd"])
                print(
                    i,
                    "/",
                    len(spec["jobs"]),
                    job["model"],
                    row.get("http"),
                    row["status"],
                    row["elapsed_ms"],
                    flush=True,
                )
                failures = 0 if row["status"] == "ok" else failures + 1
                if (
                    row.get("http") in (400, 401, 402, 403, 404, 422, 429)
                    or failures >= 3
                ):
                    raise ValueError("HTTP or consecutive failure, no retries")
                if row.get("prompt_tokens", 0) > run90.INPUT_RESERVE or spent > limit:
                    raise ValueError("Usage exceeded reserve")
                time.sleep(0.4)
        run90.save(
            OUT / "completed.json", dict(ended=run90.now(), reserved_usd=str(spent))
        )
        run90.save(OUT / "postflight.json", scan(selected))
        print("Finished. Re-score before comparing.", flush=True)


def get_key():
    import tkinter as tk
    from tkinter import simpledialog

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    key = simpledialog.askstring(
        "TaoShield · v0.8",
        "请输入本次补测的 Chutes API Key。只在内存使用，确定后开始测试。",
        show="*",
        parent=root,
    )
    root.destroy()
    key = (key or "").strip()
    if not key or not key.isascii() or any(c.isspace() for c in key):
        raise ValueError("Cancelled")
    return key


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--core", action="store_true")
    ap.add_argument(
        "--window",
        action="store_true",
        help="Opt in to billable inference via local hidden input",
    )
    args = ap.parse_args()
    names, limit = (CORE, Decimal(".20")) if args.core else (FULL, Decimal(".35"))
    if args.window:
        execute(get_key(), names, limit)
    else:
        preflight(names, limit)
