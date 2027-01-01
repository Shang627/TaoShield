"""Re-score local tickets-v1 observations for offline reports only."""

from datetime import datetime
from decimal import Decimal
import json
from pathlib import Path

from . import quality
from .models import Catalog


def estimate(rate, inputs, outputs):
    return (
        Decimal(rate["prompt"]) * inputs + Decimal(rate["completion"]) * outputs
    ) / 1_000_000


def read(path):
    return json.loads(path.read_bytes())


def stamp(value):
    dt = datetime.fromisoformat(value)
    if not dt.tzinfo:
        raise ValueError("Timezone required")
    return dt.timestamp()


def rescore(folder):
    plan = read(folder / "plan.json")
    names = plan["names"]
    source = read(Path(__file__).parent / "static/inference.json")
    if not 1 <= len(names) <= 19 or len(set(names)) != len(names):
        raise ValueError("Invalid model list")
    if any(plan[k] != v for k, v in source["settings"].items()):
        raise ValueError("Unexpected ticket settings")
    cases = source["cases"]
    expected = {(n, c["id"], c["text"]) for n in names for c in cases}
    if (
        len(plan["jobs"]) != len(expected)
        or {(j["model"], j["id"], j["text"]) for j in plan["jobs"]} != expected
    ):
        raise ValueError("Unexpected ticket suite")
    records = [
        json.loads(line)
        for line in (folder / "results.jsonl").read_bytes().splitlines()
    ]
    if [(r["model"], r["id"]) for r in records] != [
        (r["model"], r["id"]) for r in plan["jobs"]
    ]:
        raise ValueError("Incomplete batch or unexpected order")
    before = read(folder / "preflight.json")
    after = read(folder / "postflight.json")
    ended = read(folder / "completed.json")["ended"]
    if (
        not stamp(before["at"])
        <= stamp(plan["started"])
        < stamp(ended)
        <= stamp(after["at"])
    ):
        raise ValueError("Invalid measurement times")
    answers = {c["id"]: c["expected"] for c in cases}
    for check in (before, after):
        catalog = Catalog.model_validate(check["catalog"])
        if catalog.captured_at.timestamp() > stamp(check["at"]):
            raise ValueError("Invalid catalog timestamp")
        for name, meta in check["models"].items():
            entry = catalog.models[name]
            if (
                str(entry.chute_id) != meta["chute_id"]
                or entry.pricing.model_dump(mode="json") != meta["rates"]
            ):
                raise ValueError("Catalog mismatch")
    scores = {}
    table = []
    for name in names:
        part = [r for r in records if r["model"] == name]
        meta = before["models"][name]
        rate = meta["rates"]
        if any(r["rates"] != rate for r in part):
            raise ValueError("Inconsistent pricing")
        usage = ["prompt_tokens", "completion_tokens"]
        for r in part:
            if any(k in r and (type(r[k]) is not int or r[k] < 0) for k in usage):
                raise ValueError("Invalid usage")
        unknown = sum(not all(k in r for k in usage) for r in part)
        tokens = {k: sum(r.get(k, 0) for r in part) for k in usage}
        known = sum(
            estimate(rate, r["prompt_tokens"], r["completion_tokens"])
            for r in part
            if all(k in r for k in usage)
        )
        ceiling = known + unknown * estimate(rate, 1800, 512)
        header = dict(
            name=name,
            chute_id=meta["chute_id"],
            version=meta["version"],
            started=plan["started"],
            ended=ended,
            requests=30,
            metered_usd=str(ceiling),
            **tokens,
        )
        scored = quality.summarize(header, part, answers)
        stable = meta == after["models"].get(name)
        status = (
            "Verified"
            if stable and not unknown
            else ("Missing usage" if stable else "Deployment or price changed")
        )
        if status == "Verified":
            scores[name] = scored
        table.append(
            dict(
                model=name,
                passed=scored["passed"],
                p95_ms=scored["p95_ms"],
                known_list_usd=str(known),
                missing_usage=unknown,
                status=status,
            )
        )
    return after, scores, table
