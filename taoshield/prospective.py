"""Frozen selection for a paired prospective metadata study. No network calls."""

from decimal import Decimal
from itertools import combinations
from pathlib import Path
import hashlib
import json

from . import advisor, study, tickets
from .models import Catalog, Observation
from .domain import ownership
from .policy import common

SLOTS = 7 * advisor.DAY
STEP = study.STEP
FIFTH = "Latest zero then cheapest"
RULES = ["Uniform random", "Lowest price", "Lowest P95", FIFTH, "Fallback Advisor"]


def choices(decision):
    options = advisor.allocations(decision)
    available = [
        r for r in decision["ranking"] if not r["reasons"] and r["last_pct"] == 0
    ]
    cheapest = min(
        available, key=lambda r: (Decimal(r["cost"]), r["name"]), default=None
    )
    options[FIFTH] = [cheapest["name"]] if cheapest else []
    return {key: options[key] for key in RULES}


def baseline(folder, scope, cutoff):
    start, names = study.read_plan(folder)
    keys = {frozenset(pair): i for i, pair in enumerate(combinations(names, 2))}
    cols = [keys[frozenset(pair)] for pair in combinations(scope, 2)]
    rows = []
    for i in range(study.SLOTS - advisor.DAY, study.SLOTS):
        path = folder / "samples" / f"{i:03}.json"
        if not path.exists():
            rows.append([None] * len(cols))
            continue
        s = tickets.read(path)
        _, values = study.sample_values(s, i, start + i * STEP, names)
        if tickets.stamp(s["finished"]) >= cutoff:
            raise ValueError("Decision history overlaps the experiment")
        rows.append([values[j] for j in cols])
    return rows, study.iso(start + study.SLOTS * STEP)


def protocol(history, refresh, snapshot, primaries, now):
    catalog = Catalog.model_validate(snapshot["catalog"])
    at = tickets.stamp(snapshot["at"])
    if not 0 <= now - at < 1800:
        raise ValueError("Repeat the unscored preflight before freezing")
    after, scores, _ = tickets.rescore(refresh)
    if tickets.stamp(after["at"]) > at:
        raise ValueError("Benchmark postflight must precede selection")
    names = list(catalog.models)
    rows, history_end = baseline(history, names, at)
    boundary = dict(
        catalog={
            n: dict(id=str(m.chute_id), pricing=m.pricing.model_dump(mode="json"))
            for n, m in catalog.models.items()
        },
        observations=snapshot["observations"],
    )
    snap = advisor.snapshot(names, rows, boundary, catalog, scores, at)
    from .failure import snapshot as project

    limits = advisor.Limits()
    groups = []
    for primary in primaries:
        for row in snap["matrix"][primary]:
            pair = project(boundary, [primary, row["name"]])
            row["last_pct"] = None
            if pair:

                def counts(name):
                    values = ownership(
                        Observation.model_validate(boundary["observations"][name])
                    )[0]
                    return dict(counts=values, total=sum(values.values()))

                row["last_pct"] = common(counts(primary), counts(row["name"]))[1]["pct"]
            if pair is None:
                row["issues"].append("Missing decision observation")
        pick = advisor.decide(snap, primary, limits)
        eligible = pick["eligible"]
        if len(eligible) < 2:
            raise ValueError(f"Insufficient eligible backups for {primary}")
        groups.append(
            dict(
                primary=primary,
                eligible=eligible,
                choices=choices(pick),
                ranking=pick["ranking"],
            )
        )
    scope = list(dict.fromkeys(primaries + [n for g in groups for n in g["eligible"]]))
    return dict(
        schema=1,
        step=STEP,
        slots=SLOTS,
        decision=snapshot["at"],
        baseline_end=history_end,
        baseline_slots=advisor.DAY,
        benchmark_at=after["at"],
        limits=limits.model_dump(mode="json"),
        rules=RULES,
        groups=groups,
        models=scope,
        bindings={n: list(advisor.binding(boundary, n)) for n in scope},
        rates={n: boundary["catalog"][n]["pricing"] for n in scope},
        design=dict(
            allocation="Freeze once. Uniform averages every eligible fixed choice. Empty choice abstains.",
            matching="All eligible primary-backup pairs valid per primary and slot, skew <=120s.",
            outcomes="Shared identity, both empty and mean backup fraction lost under largest and all-primary removal.",
            largest="Most primary instances, lexical miner ID breaks ties. Same removal across models.",
            windows="Daily and cumulative, all names plus same deployment/version subset. No backfill.",
            missing="Unknown is excluded, never success. Start under 300s late, finish within slot.",
            quality="Screened at decision only. Report version changes and age separately. No live SLA claim.",
        ),
    )


def digest(data):
    return hashlib.sha256(
        json.dumps(
            data, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def read_plan(folder):
    plan = tickets.read(Path(folder) / "plan.json")
    signature = (Path(folder) / "plan.sha256").read_text("ascii").strip()
    if digest(plan) != signature or plan["slots"] != SLOTS or plan["step"] != STEP:
        raise ValueError("Plan or protocol mismatch")
    return plan
