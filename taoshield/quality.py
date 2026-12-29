"""Re-score packaged tickets. Consumer repositories cannot supply their own scores."""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).parent
DEADLINE = 10000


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
    return "pass" if r["elapsed_ms"] <= DEADLINE else "late"


def summarize(header, records, answers):
    if (
        len(records) != 30
        or len(answers) != 30
        or {r["id"] for r in records} != set(answers)
    ):
        raise ValueError("30 unique tickets required")
    if not header["version"] or not header["chute_id"] or header["requests"] != 30:
        raise ValueError("incomplete model binding")
    started = datetime.fromisoformat(header["started"])
    ended = datetime.fromisoformat(header["ended"])
    if not timedelta(0) < ended - started <= timedelta(hours=1) or not ended.tzinfo:
        raise ValueError("invalid batch time")
    passed = 0
    latencies = []
    for record in records:
        elapsed = record["elapsed_ms"]
        if (
            type(elapsed) is not int
            or elapsed < 0
            or record["status"] not in ("ok", "timeout", "error")
        ):
            raise ValueError("invalid observation")
        at = datetime.fromisoformat(record["started_at"])
        if at < started or at + timedelta(milliseconds=elapsed) > ended + timedelta(
            seconds=1
        ):
            raise ValueError("ticket outside batch")
        if record["status"] == "ok" and (
            record.get("http") != 200
            or record.get("complete") is not True
            or record.get("finish") != "stop"
        ):
            raise ValueError("incomplete response")
        passed += verdict(record, answers[record["id"]]) == "pass"
        latencies.append(elapsed)
    total = Decimal(header["metered_usd"])
    if not total.is_finite() or total < 0:
        raise ValueError("invalid cost")
    for key in ("prompt_tokens", "completion_tokens"):
        if sum(r.get(key, 0) for r in records) != header[key]:
            raise ValueError("metered tokens do not match")
    return dict(header, passed=passed, p95_ms=sorted(latencies)[28])


@lru_cache(maxsize=1)
def fixtures():
    src = json.loads((ROOT / "static/inference.json").read_bytes())
    if (
        src["deadline_ms"] != DEADLINE
        or len(src["cases"]) != 30
        or len(src["models"]) != 3
    ):
        raise ValueError("unexpected test suite")
    answers = {c["id"]: c["expected"] for c in src["cases"]}
    models = {}
    for index, model in enumerate(src["models"]):
        records = [
            dict(r, id=c["id"])
            for c in src["cases"]
            for r in c["results"]
            if r["index"] == index
        ]
        header = dict(model, started=src["started"], ended=src["ended"])
        score = summarize(header, records, answers)
        if any(score[k] != model[k] for k in ["passed", "p95_ms"]):
            raise ValueError("invalid stored score")
        models[model["name"]] = score
    if len(models) != 3 or sum(
        Decimal(m["metered_usd"]) for m in models.values()
    ) != Decimal(src["metered_usd"]):
        raise ValueError("inconsistent model totals")
    extra = ROOT / "data/inkling.json"
    if extra.exists():
        data = json.loads(extra.read_bytes())
        model = data["model"]
        if model["name"] in models or data["settings"] != src["settings"]:
            raise ValueError("invalid supplemental test")
        models[model["name"]] = summarize(model, data["records"], answers)
    return (
        datetime.fromisoformat(src["snapshot"]["at"]),
        datetime.fromisoformat(src["ended"]),
        models,
    )


def validate_prompt(path):
    if path.stat().st_size > 8192:
        raise ValueError("unexpected prompt")
    expected = json.loads((ROOT / "static/inference.json").read_bytes())["settings"][
        "prompt"
    ]
    if path.read_text(encoding="utf-8-sig").strip() != expected:
        raise ValueError("different task prompt")
