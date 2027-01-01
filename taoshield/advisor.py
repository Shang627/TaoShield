"""Local fallback planning and exploratory out-of-time evaluation. No paid calls."""

from datetime import datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from itertools import combinations
import json
from pathlib import Path
import time

from pydantic import Field

from . import study, tickets
from .domain import capabilities, price
from .live import exclusive
from .models import Catalog, Model, Policy, PoolConfig, Price, Rates, Task, Usage
from .quality import fixtures
from .storage import atomic_write, load

DAY = 96
AGE = 168
MAX_MEAN = Decimal("0.0006")
DEFAULT_BUDGET = "0.00118"
MODES = ("risk", "balanced", "cost")


class Limits(Model):
    budget: Price = Decimal(DEFAULT_BUDGET)
    p95: int = Field(default=6000, strict=True, ge=1, le=3600000)
    accuracy: int = Field(default=90, strict=True, ge=1, le=100)
    coverage: int = Field(default=80, strict=True, ge=1, le=100)


def binding(sample, name):
    meta = sample.get("catalog", {}).get(name) or {}
    obs = sample.get("observations", {}).get(name) or {}
    return meta.get("id"), obs.get("version")


def profile(name, sample, catalog, scores, at):
    """Only benchmark evidence already available at decision time may be used."""
    entry = catalog.models[name]
    deployment, version = binding(sample, name)
    reasons = []
    if not deployment or not version or deployment != str(entry.chute_id):
        reasons.append("Unverified deployment")
    if (
        catalog.captured_at.timestamp() > at
        or capabilities(entry.caps, Task())["state"] != "pass"
    ):
        reasons.append("Task support unverified")
    meta = sample.get("catalog", {}).get(name) or {}
    try:
        rates = Rates.model_validate(meta.get("pricing") or {})
        cost = price(entry.model_copy(update={"pricing": rates}), Usage())
    except (ValueError, InvalidOperation):
        cost = None
    score = scores.get(name)
    test = None
    if not score:
        state = "No benchmark"
    elif (deployment, version) != (score["chute_id"], score["version"]):
        state = "Version mismatch"
    elif (age := at - datetime.fromisoformat(score["ended"]).timestamp()) < 0:
        state = "Not yet measured"
    elif age > AGE * 3600:
        state = "Expired benchmark"
    else:
        state = "Matched"
        test = dict(
            passed=score["passed"],
            n=score["requests"],
            p95=score["p95_ms"],
            ended=score["ended"],
            total_usd=score["metered_usd"],
        )
    return dict(cost=cost, issues=reasons, quality=state, test=test)


def rank_key(row):
    # Fractions preserve ties before rounding for presentation.
    n = row["valid"]
    test = row["test"]
    return (
        Fraction(row["shared"], n) if n else 2,
        Fraction(row["high"], n) if n else 2,
        row["mean_pct"] if n else 101,
        -n,
        Decimal(row["cost"]) if row["cost"] else Decimal("Infinity"),
        test["p95"] if test else float("inf"),
        row["name"],
    )


def snapshot(names, history, boundary, catalog, scores, at):
    """A compact, identifier-free decision table for each primary at one time."""
    if len(history) != DAY:
        raise ValueError("A complete 24-hour decision window is required")
    models = {n: profile(n, boundary, catalog, scores, at) for n in names}
    matrix = {n: [] for n in names}
    for i, (a, b) in enumerate(combinations(names, 2)):
        values = [r[i] for r in history]
        facts = study.describe(a, b, values)
        valid = facts["valid"]
        mean = sum(x for x in values if x is not None) / valid if valid else None
        for first, other in ((a, b), (b, a)):
            issues = list(models[other]["issues"])
            if models[first]["issues"]:
                issues.append("Primary unverified")
            if (
                binding(boundary, first)[0]
                and binding(boundary, first)[0] == binding(boundary, other)[0]
            ):
                issues.append("Same deployment")
            if models[other]["cost"] is None:
                issues.append("Missing price")
            t = models[other]["test"]
            if not t:
                issues.append(models[other]["quality"])
            elif Decimal(t["total_usd"]) > MAX_MEAN * t["n"]:
                issues.append("Measured cost exceeds cap")
            matrix[first].append(
                dict(
                    name=other,
                    **{k: v for k, v in facts.items() if k not in ("left", "right")},
                    mean_pct=mean,
                    last_pct=values[-1],
                    cost=models[other]["cost"],
                    test=t,
                    quality=models[other]["quality"],
                    issues=issues,
                )
            )
    for items in matrix.values():
        items.sort(key=rank_key)
    return dict(at=study.iso(at), matrix=matrix)


def assess(row, limits):
    reasons = list(row["issues"])
    if row["valid"] * 100 < limits.coverage * DAY:
        reasons.append("Low coverage")
    if row["cost"] is not None and Decimal(row["cost"]) > limits.budget:
        reasons.append("Over budget")
    t = row["test"]
    if t:
        if t["p95"] > limits.p95:
            reasons.append("Too slow")
        if t["passed"] * 100 < limits.accuracy * t["n"]:
            reasons.append("Low accuracy")
    return reasons


def preference_order(eligible, mode, tolerance):
    """Input is already risk-ranked. Keep price ties in that order."""
    if mode not in MODES or type(tolerance) is not int or not 0 <= tolerance <= 100:
        raise ValueError("Invalid decision preferences")
    if not eligible or mode == "risk":
        return eligible
    by_price = sorted(eligible, key=lambda row: Decimal(row["cost"]))
    if mode == "cost":
        return by_price
    first = eligible[0]
    limit = Fraction(first["shared"], first["valid"]) + Fraction(tolerance, 100)
    near = [r for r in by_price if Fraction(r["shared"], r["valid"]) <= limit]
    return near + [r for r in eligible if r not in near]


def decide(snap, primary, limits, mode="risk", tolerance=0):
    if primary not in snap["matrix"]:
        raise ValueError("Unknown primary")
    ranking = [dict(r, reasons=assess(r, limits)) for r in snap["matrix"][primary]]
    ranking.sort(key=lambda r: bool(r["reasons"]))
    eligible = preference_order(
        [r for r in ranking if not r["reasons"]], mode, tolerance
    )
    ranking = eligible + [r for r in ranking if r["reasons"]]
    # All four strategies share the same feasible pool. The release guard is separate.
    pick = eligible[0] if eligible else None
    config = None
    if pick and pick["last_pct"] == 0:
        cfg = PoolConfig(
            model=primary + "," + pick["name"],
            budget_usd=limits.budget,
            policy=Policy(
                mode="strict",
                max_common_pct=0,
                benchmark="tickets-v1",
                min_pass_pct=limits.accuracy,
                max_p95_ms=limits.p95,
                max_avg_usd=MAX_MEAN,
                max_age_hours=AGE,
            ),
        )
        config = cfg.native_config()
    return dict(
        at=snap["at"],
        primary=primary,
        limits=limits.model_dump(mode="json"),
        ranking=ranking,
        eligible=[r["name"] for r in eligible],
        choice=pick["name"] if pick else None,
        config=config,
    )


def allocations(decision):
    pool = [r for r in decision["ranking"] if not r["reasons"]]
    if not pool:
        return {}
    cheapest = min(pool, key=lambda r: (Decimal(r["cost"]), r["name"]))
    fastest = min(pool, key=lambda r: (r["test"]["p95"], r["name"]))
    return {
        "Uniform random": sorted(decision["eligible"]),
        "Lowest price": [cheapest["name"]],
        "Lowest P95": [fastest["name"]],
        "Fallback Advisor": [pool[0]["name"]],
    }


def compare(
    decision, names, values, unchanged, *, offset=DAY, planned=study.SLOTS - DAY
):
    """Use one complete-case denominator. Integrate the random draw exactly."""
    if len(values) != len(unchanged):
        raise ValueError("Version masks differ")
    pool = decision["eligible"]
    primary = decision["primary"]
    choices = allocations(decision)
    pairs = {frozenset(p): i for i, p in enumerate(combinations(names, 2))}
    indices = {n: pairs[frozenset((primary, n))] for n in pool}
    subset = [{n: row[i] for n, i in indices.items()} for row in values]
    ok = [i for i, row in enumerate(subset) if row and None not in row.values()]
    stable = [i for i in ok if unchanged[i]]
    info = {r["name"]: r for r in decision["ranking"]}

    def score(ids, slots):
        if not slots:
            return dict(
                shared_pct=None, high_pct=None, mean_pct=None, shared_expected=None
            )
        v = [subset[i][n] for i in slots for n in ids]
        shared = sum(x > 0 for x in v)
        return dict(
            shared_pct=study.percent(shared, len(v)),
            high_pct=study.percent(sum(x >= 80 for x in v), len(v)),
            mean_pct=round(sum(v) / len(v), 2),
            shared_expected=round(shared / len(ids), 4),
        )

    results = []
    for method, ids in choices.items():
        cost = sum(Decimal(info[n]["cost"]) for n in ids) / len(ids)
        results.append(
            dict(
                strategy=method,
                models=ids,
                expected_cost_usd=format(cost, ".10f"),
                **score(ids, ok),
                same_version=score(ids, stable),
            )
        )
    return dict(
        slots=len(values),
        planned=planned,
        matched=len(ok),
        excluded=len(values) - len(ok),
        stable=len(stable),
        results=results,
        observations=[
            dict(
                slot=offset + i,
                matched=bool(row) and None not in row.values(),
                same_version=unchanged[i],
                common_pct=row,
            )
            for i, row in enumerate(subset)
        ],
    )


def build(folder, primary, limits, now, *, mode="risk", tolerance=0, refresh=None):
    start, names = study.read_plan(folder)
    split = start + DAY * study.STEP
    if now < split:
        raise ValueError("The selection window is still open")
    samples = [{} for _ in range(study.SLOTS)]

    def retain(i, sample):
        # Keep only the metadata from the exact read used to verify these pairs.
        samples[i] = dict(
            finished=sample["finished"],
            catalog=sample.get("catalog") or {},
            observations={
                n: {"version": v.get("version"), "at": v["started_at"]}
                for n, v in sample["observations"].items()
            },
        )

    report, times, rows = study.analyze(folder, start, names, now, on_sample=retain)
    catalog = load().catalog
    scores = fixtures()[2]
    samples = samples[: len(times)]
    for i, stamp in enumerate(times):
        if stamp:
            sample = samples[i]
            finished = datetime.fromisoformat(sample["finished"])
            if not finished.tzinfo or finished < datetime.fromisoformat(stamp):
                raise ValueError("Invalid completion time")
            # Ignore a late result that was unavailable by the selection cutoff.
            if any(
                datetime.fromisoformat(o["at"]) > finished
                for o in sample["observations"].values()
            ):
                raise ValueError("Observation after completion")
            if finished.timestamp() > min(
                now, split if i < DAY else start + study.SLOTS * study.STEP
            ):
                samples[i] = {}
                rows[i] = [None] * len(rows[i])
                times[i] = None
    day1 = snapshot(names, rows[:DAY], samples[DAY - 1], catalog, scores, split)
    frozen = decide(day1, primary, limits)
    involved = [primary, *frozen["eligible"]]
    mask = [
        all(binding(s, n) == binding(samples[DAY - 1], n) for n in involved)
        for s in samples[DAY:]
    ]
    experiment = compare(frozen, names, rows[DAY:], mask)
    # The closed campaign can be replayed indefinitely. Old metadata must not
    # authorize a new "latest" export after a whole sampling interval has passed.
    current = samples[-1] if now <= start + len(rows) * study.STEP else {}
    refreshed = None
    if refresh is not None:
        check, scores, results = tickets.rescore(refresh)
        if tickets.stamp(check["at"]) > now or not {r["model"] for r in results} <= set(
            names
        ):
            raise ValueError("Refresh outside campaign scope")
        # Use only rechecked scores in the latest window. Never fall back to
        # a prior run for a model with missing usage or a changed deployment.
        fresh = Catalog.model_validate(check["catalog"])
        catalog = catalog.model_copy(
            update={"models": {**catalog.models, **fresh.models}}
        )
        refreshed = dict(at=check["at"], count=30 * len(results), verified=len(scores))
    latest = snapshot(names, rows[-DAY:], current, catalog, scores, now)
    preferences = {m: decide(latest, primary, limits, m, tolerance) for m in MODES}
    options = {
        m: dict(choice=d["choice"], exportable=d["config"] is not None)
        for m, d in preferences.items()
    }
    return dict(
        schema="taoshield.advisor.v1",
        exploratory=True,
        start=report["start"],
        end=report["end"],
        cutoff=study.iso(split),
        as_of=report["as_of"],
        final=report["final"],
        recorded=report["recorded"],
        missed=report["missed"],
        catalog_at=catalog.captured_at.isoformat(),
        last_sample=times[-1],
        current_available=bool(current),
        selection=frozen,
        refresh=refreshed,
        mode=mode,
        tolerance_pp=tolerance,
        options=options,
        latest=preferences[mode],
        experiment=experiment,
    ), dict(selection=day1, latest=latest)


def render(out, result, views):
    if any(
        (out / name).exists()
        for name in ("index.html", "strategies.csv", "holdout.csv", "report.json")
    ):
        existing = json.loads((out / "report.json").read_bytes())
        if (
            existing.get("schema") != result["schema"]
            or existing.get("start") != result["start"]
        ):
            raise ValueError("Use a dedicated report directory for this campaign")
    exp = result["experiment"]
    selection = result["selection"]
    cols = [
        "strategy",
        "models",
        "expected_cost_usd",
        "shared_expected",
        "shared_pct",
        "high_pct",
        "mean_pct",
    ]
    table = study.csv_text(
        cols + ["matched", "stable", "stable_shared_pct"],
        (
            [
                x["strategy"],
                " | ".join(x["models"]),
                *[x[k] for k in cols[2:]],
                exp["matched"],
                exp["stable"],
                x["same_version"]["shared_pct"],
            ]
            for x in exp["results"]
        ),
    )
    detail = study.csv_text(
        ["slot", "scheduled_utc", "matched", "same_version", *selection["eligible"]],
        (
            [
                v["slot"],
                study.iso(
                    datetime.fromisoformat(result["start"]).timestamp()
                    + study.STEP * v["slot"]
                ),
                v["matched"],
                v["same_version"],
                *v["common_pct"].values(),
            ]
            for v in exp["observations"]
        ),
    )
    base = PoolConfig(
        model=study.PRIMARY + "," + study.REPAIRED,
        policy=Policy(mode="strict", benchmark="tickets-v1", max_avg_usd=MAX_MEAN),
    ).native_config()
    data = json.dumps(
        dict(report=result, views=views, base=base),
        separators=(",", ":"),
        allow_nan=False,
    ).replace("<", "\\u003c")
    html = (
        Path(__file__)
        .with_name("advisor.html")
        .read_text(encoding="utf8")
        .replace("/*DATA*/", data)
    )
    out.mkdir(parents=True, exist_ok=True)
    for name, content in [
        ("report.json", json.dumps(result, indent=2, allow_nan=False) + "\n"),
        ("strategies.csv", table),
        ("holdout.csv", detail),
        ("index.html", html),
    ]:
        atomic_write(out / name, content)


def arguments(p):
    p.add_argument("--campaign", type=Path, default=Path("output/watch72"))
    p.add_argument("--primary", default=study.PRIMARY)
    p.add_argument(
        "--mode", choices=MODES, default="risk", help="Latest-window recommendation"
    )
    p.add_argument(
        "--tolerance-pp",
        type=int,
        default=0,
        help="Balanced mode allows this many extra overlap percentage points (0–100)",
    )
    p.add_argument(
        "--refresh",
        type=Path,
        help="Re-score a completed local ticket batch for the latest window only",
    )
    p.add_argument(
        "--budget",
        default=DEFAULT_BUDGET,
        help="USD per fallback at 1000 input + 200 output tokens",
    )
    p.add_argument("--p95", type=int, default=6000, help="Max ticket P95 in ms")
    p.add_argument(
        "--accuracy", type=int, default=90, help="Minimum on-time correct percent"
    )
    p.add_argument(
        "--coverage",
        type=int,
        default=80,
        help="Minimum valid training slots in percent",
    )
    p.add_argument("--out", type=Path, default=Path("output/v08/advisor"))
    p.add_argument(
        "--follow", action="store_true", help="Refresh until campaign end or OUT/STOP"
    )
    p.add_argument(
        "--export",
        type=Path,
        help="Write a new ordered config from the selected window",
    )
    p.add_argument(
        "--window",
        choices=("latest", "selection"),
        default="latest",
        help="Export from latest or historical day one",
    )


def main(args):
    folder, out = args.campaign.resolve(), args.out.resolve()
    if out.is_relative_to(folder) or folder.is_relative_to(out):
        print("Keep the report separate from the campaign.")
        return 2
    try:
        if args.refresh and (
            out.is_relative_to(args.refresh.resolve())
            or args.refresh.resolve().is_relative_to(out)
        ):
            raise ValueError("Keep ticket evidence separate from reports")
        if args.window == "selection" and args.export and args.mode != "risk":
            raise ValueError("Historical replay uses the frozen risk rule")
        limits = Limits(
            budget=args.budget,
            p95=args.p95,
            accuracy=args.accuracy,
            coverage=args.coverage,
        )
        if args.export and (
            args.follow
            or args.export.resolve().is_relative_to(folder)
            or (
                args.refresh
                and args.export.resolve().is_relative_to(args.refresh.resolve())
            )
            or args.export.exists()
            or args.export.suffix.lower() != ".json"
            or args.export.resolve() == out / "report.json"
        ):
            raise ValueError("Use a new JSON path outside the campaign and export once")
        start, _ = study.read_plan(folder)
        end = start + study.STEP * study.SLOTS
        previous = None
        with exclusive(out / ".advisor.lock"):
            while True:
                files = tuple(
                    sorted(
                        (p.name, p.stat().st_mtime_ns)
                        for p in (folder / "samples").glob("???.json")
                    )
                )
                now = time.time()
                signature = (
                    min(study.SLOTS, int((now - start) // study.STEP)),
                    files,
                )
                if previous != signature:
                    result, views = build(
                        folder,
                        args.primary,
                        limits,
                        now,
                        mode=args.mode,
                        tolerance=args.tolerance_pp,
                        refresh=args.refresh,
                    )
                    if previous and (out / "report.json").exists():
                        saved = json.loads((out / "report.json").read_bytes())
                        if saved["selection"] != result["selection"]:
                            raise ValueError("Selection evidence changed")
                    render(out, result, views)
                    previous = signature
                    exp = result["experiment"]
                    print(
                        json.dumps(
                            dict(
                                as_of=result["as_of"],
                                final=result["final"],
                                frozen=result["selection"]["choice"],
                                latest=result["latest"]["choice"],
                                mode=args.mode,
                                options=result["options"],
                                matched=exp["matched"],
                                slots=exp["slots"],
                                stable=exp["stable"],
                            )
                        ),
                        flush=True,
                    )
                    if args.export:
                        config = result[args.window]["config"]
                        if not config:
                            print(
                                "No exportable fallback for this window. Inspect report.json."
                            )
                            return 2
                        args.export.parent.mkdir(parents=True, exist_ok=True)
                        with args.export.open("x", encoding="utf8") as f:
                            json.dump(config, f, indent=2)
                if not args.follow or now >= end or (out / "STOP").exists():
                    return 0
                time.sleep(min(30, max(0, end - time.time())))
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        InvalidOperation,
        AttributeError,
        OverflowError,
    ):
        print(
            "Cannot verify advisor inputs. Check the 24-hour window, model ID, limits and output paths."
        )
        return 2
