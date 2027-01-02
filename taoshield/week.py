"""Local, de-identified observations for a seven-day frozen-plan study."""

from collections import Counter
import json
from decimal import Decimal

from . import advisor, failure, prospective as p, study, tickets
from .storage import atomic_write


def project(plan, meta, obs):
    """No hotkeys, instance IDs or raw catalog responses in the time series."""
    sample = dict(
        catalog=meta,
        observations={n: v.model_dump(mode="json") for n, v in obs.items()},
    )
    changed, missing, repriced = [], [], []
    for name in plan["models"]:
        binding = advisor.binding(sample, name)
        if not all(binding):
            missing.append(name)
        elif list(binding) != plan["bindings"][name]:
            changed.append(name)
        if name in meta:
            try:
                if any(
                    Decimal(str(meta[name]["pricing"][k]))
                    != Decimal(str(plan["rates"][name][k]))
                    for k in ("prompt", "completion")
                ):
                    repriced.append(name)
            except (KeyError, ArithmeticError, ValueError):
                repriced.append(name)
    groups = {}
    for g in plan["groups"]:
        name = g["primary"]
        scope = [name, *g["eligible"]]
        row = failure.snapshot(sample, scope)
        groups[name] = dict(
            row=row, stable=bool(row and not set(scope).intersection(changed + missing))
        )
    return dict(groups=groups, changed=changed, missing=missing, repriced=repriced)


def valid_slot(s, i, plan):
    scheduled = plan["start"] + i * p.STEP
    if (
        s["slot"] != i
        or s["plan"] != p.digest(plan)
        or not scheduled <= s["started"] < scheduled + 300
        or not s["started"] <= s["finished"] < scheduled + p.STEP
    ):
        raise ValueError("Slot timing or plan mismatch")
    for g in plan["groups"]:
        result = s["groups"][g["primary"]]
        row = result["row"]
        if row is not None and (
            len(row) != 1 + len(g["eligible"])
            or any(
                not all(type(x) is int for x in triple)
                or len(triple) != 3
                or not 0 <= triple[1] <= triple[2] <= triple[0]
                or triple[0] < 1
                for triple in row
            )
            or row[0][2] != row[0][0]
            or row[0][1] < 1
        ):
            raise ValueError("Invalid instance projection")
        stable = bool(
            row
            and not {g["primary"], *g["eligible"]}.intersection(
                s["changed"] + s["missing"]
            )
        )
        if result["stable"] is not stable:
            raise ValueError("Invalid version flag")
    return s


def summary(group, samples, stable, shock):
    name = group["primary"]
    rows = []
    for s in samples:
        result = s["groups"][name] if s else None
        rows.append(
            result["row"] if result and (not stable or result["stable"]) else None
        )
    scope = [name, *group["eligible"]]
    for rule, names in group["choices"].items():
        if not names:
            continue
        ids = [scope.index(n) for n in names]
        stats = failure.summarize(rows, ids, shock)
        shared = sum(r[j][2] > 0 for r in rows if r for j in ids)
        yield dict(
            primary=name,
            strategy=rule,
            backup=names[0] if len(names) == 1 else "uniform",
            versions="same" if stable else "all",
            shock=("largest" if shock == 1 else "all-primary"),
            shared_pct=study.percent(shared, stats["matched"] * len(ids)),
            **stats,
        )


def report(folder, now):
    plan = p.read_plan(folder)
    start = plan["start"]
    elapsed = max(0, min(p.SLOTS, int((now - start) // p.STEP)))
    n = elapsed
    if n < p.SLOTS and now >= start and (folder / "slots" / f"{n:03}.json").is_file():
        n += 1
    samples, invalid = [], []
    for i in range(n):
        path = folder / "slots" / f"{i:03}.json"
        s = None
        if path.is_file():
            try:
                s = valid_slot(tickets.read(path), i, plan)
                if s["finished"] > now:
                    raise ValueError("Future slot")
            except (ValueError, TypeError, KeyError, IndexError):
                invalid.append(i)
                s = None
        samples.append(s)
    records = [s for s in samples if s]
    rows = []
    for day in range((n + 95) // 96 + 1):
        period = samples[(day - 1) * 96 : day * 96] if day else samples
        for g in plan["groups"]:
            for stable in (False, True):
                for shock in (1, 2):
                    rows.extend(
                        dict(day=day, **r) for r in summary(g, period, stable, shock)
                    )
    next_index = max(n, int((now - start - 300) // p.STEP) + 1)
    expiry = (
        min(
            tickets.stamp(r["test"]["ended"])
            for g in plan["groups"]
            for r in g["ranking"]
            if r["name"] in g["eligible"]
        )
        + advisor.AGE * 3600
    )
    status = dict(
        schema=1,
        plan=p.digest(plan),
        as_of=study.iso(now),
        start=plan["start_utc"],
        end=plan["end_utc"],
        final=elapsed == p.SLOTS,
        planned=p.SLOTS,
        elapsed=n,
        recorded=len(records),
        missed=n - len(records) - len(invalid),
        invalid=invalid,
        errors=dict(Counter(s["error"] for s in records if s["error"])),
        next=study.iso(start + next_index * p.STEP) if next_index < p.SLOTS else None,
        expired_after=study.iso(expiry),
        frozen_at=plan["frozen"],
        changes={
            key: dict(Counter(name for s in records for name in s[key]))
            for key in ("changed", "missing", "repriced")
        },
        groups=[
            {k: g[k] for k in ("primary", "eligible", "choices")}
            for g in plan["groups"]
        ],
        metrics=rows,
    )
    payload = json.dumps(status, allow_nan=False)
    atomic_write(folder / "status.json", payload)
    atomic_write(
        folder / "status.js", "window.WEEK = " + payload.replace("<", "\\u003c") + ";\n"
    )
    if rows:
        atomic_write(
            folder / "metrics.csv",
            study.csv_text(list(rows[0]), [list(r.values()) for r in rows]),
        )
    return status


def tick(folder, capture, clock):
    """The scheduler wakes every 15 minutes. Never replay an expired slot."""
    plan = p.read_plan(folder)
    now = clock()
    i = int((now - plan["start"]) // p.STEP)
    target = folder / "slots" / f"{i:03}.json"
    if (
        0 <= i < p.SLOTS
        and now - plan["start"] - i * p.STEP < 300
        and not target.exists()
    ):
        error = None
        try:
            meta, obs = capture(plan["models"])
            data = project(plan, meta, obs)
            if any("429" in (o.error or "") for o in obs.values()):
                error = "rate_limit"
            elif any(o.error for o in obs.values()):
                error = "partial"
        except Exception as exc:
            data = project(plan, {}, {})
            error = type(exc).__name__
        sample = dict(
            slot=i,
            plan=p.digest(plan),
            started=now,
            finished=clock(),
            error=error,
            **data,
        )
        atomic_write(target, json.dumps(sample, allow_nan=False))
    return report(folder, clock())
