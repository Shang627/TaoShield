"""Offline paired evaluation. No network dependencies and no credentials."""

import argparse
from collections import Counter
from decimal import Decimal
from itertools import permutations
import json
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parent
MODELS = {
    "original": "Qwen/Qwen3.5-27B-TEE",
    "cheapest": "google/gemma-4-26B-A4B-it-TEE",
    "disjoint": "dealignai/GLM-5.3-Flash-UNCENSORED-TEE",
}
DEADLINE_MS = 10_000


def rows(file):
    return [
        json.loads(s) for s in file.read_text("utf-8-sig").splitlines() if s.strip()
    ]


def schedule():
    tasks = rows(ROOT / "tasks.jsonl")
    rng = Random(132228)
    orders = list(permutations(MODELS)) * 5
    rng.shuffle(tasks)
    rng.shuffle(orders)
    return [
        dict(id=t["id"], model=MODELS[m], text=t["text"])
        for t, order in zip(tasks, orders, strict=True)
        for m in order
    ]


def unique_fields(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("duplicate JSON field")
    return dict(pairs)


def verdict(r, expected):
    if r["status"] != "ok":
        return r["status"]
    try:
        answer = json.loads(r["text"], object_pairs_hook=unique_fields)
    except (ValueError, TypeError, KeyError):
        return "invalid_json"
    if (
        type(answer) is not dict
        or answer.keys() != expected.keys()
        or type(answer["urgent"]) is not bool
        or answer["category"]
        not in ("account", "billing", "delivery", "technical", "refund")
        or (answer["order_id"] is not None and type(answer["order_id"]) is not str)
    ):
        return "invalid_schema"
    if answer != expected:
        return "wrong"
    return "pass" if r["elapsed_ms"] <= DEADLINE_MS else "late"


def score(results):
    expected = json.loads((ROOT / "answers.json").read_text("utf-8"))
    required = {(t["id"], t["model"]) for t in schedule()}
    if len(required) != 90 or set(expected) != {t[0] for t in required}:
        raise ValueError("题目或答案缺失")
    outcomes = {m: {} for m in MODELS.values()}
    amounts = {m: [] for m in MODELS.values()}
    for r in results:
        i, m = r["id"], r["model"]
        if (i, m) not in required:
            raise ValueError(f"未知或重复记录 {i} {m}")
        required.remove((i, m))
        if r["status"] not in ("ok", "timeout", "error"):
            raise ValueError("未知请求状态")
        if type(r["elapsed_ms"]) is not int or r["elapsed_ms"] < 0:
            raise ValueError("elapsed_ms 必须为非负整数")
        outcomes[m][i] = verdict(r, expected[i])
        cost = r.get("actual_usd")
        if cost is not None:
            cost = Decimal(str(cost))
            if not cost.is_finite() or cost < 0:
                raise ValueError("金额无效")
        amounts[m].append(cost)
    if required:
        raise ValueError(f"仍缺少 {len(required)} 次请求记录，不能生成完整对照")
    report = {}
    for role, m in MODELS.items():
        counts = Counter(outcomes[m].values())
        total = None if None in amounts[m] else sum(amounts[m])
        passed = counts["pass"]
        report[role] = dict(
            model=m,
            n=len(outcomes[m]),
            counts=dict(counts),
            on_time_correct=passed,
            total_usd=str(total) if total is not None else None,
            usd_per_pass=str(total / passed) if total is not None and passed else None,
            failures={i: r for i, r in outcomes[m].items() if r != "pass"},
        )
    for role in ("original", "cheapest"):
        base = outcomes[MODELS[role]]
        test = outcomes[MODELS["disjoint"]]
        report["disjoint_vs_" + role] = dict(
            wins=sorted(i for i in expected if test[i] == "pass" and base[i] != "pass"),
            losses=sorted(
                i for i in expected if test[i] != "pass" and base[i] == "pass"
            ),
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("results", nargs="?", type=Path)
    args = parser.parse_args()
    if args.results:
        print(json.dumps(score(rows(args.results)), indent=2))
    else:
        for request in schedule():
            print(json.dumps(request))
