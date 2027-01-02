"""Local CLI for a frozen campaign, cost trade-offs and an advisory PR trial."""

import json
import time
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from . import live, policy, prospective, week
from .models import PoolConfig
from .service import prepare
from .storage import atomic_write, load


def frontier(group):
    """Screen on latest zero, preserve all undominated risk/cost/latency choices."""

    def objectives(r):
        return Fraction(r["shared"], r["valid"]), Decimal(r["cost"]), r["test"]["p95"]

    def dominates(a, b):
        x, y = objectives(a), objectives(b)
        return x != y and all(i <= j for i, j in zip(x, y))

    eligible = [r for r in group["ranking"] if not r["reasons"] and r["last_pct"] == 0]
    out = []
    for r in eligible:
        if any(dominates(other, r) for other in eligible):
            continue
        out.append(
            dict(
                name=r["name"],
                cost=r["cost"],
                p95=r["test"]["p95"],
                passed=r["test"]["passed"],
                n=r["test"]["n"],
                valid=r["valid"],
                shared_pct=r["shared_pct"],
                shared=r["shared"],
            )
        )
    return out


def build(folder):
    with live.exclusive(folder / "tick.lock"):
        plan = prospective.read_plan(folder)
        status = week.report(folder, time.time())
        data = dict(
            plan=status["plan"],
            decision=plan["decision"],
            baseline_end=plan["baseline_end"],
            limits=plan["limits"],
            options={g["primary"]: frontier(g) for g in plan["groups"]},
        )
        atomic_write(
            folder / "options.js",
            "window.OPTIONS = "
            + json.dumps(data, allow_nan=False).replace("<", "\\u003c")
            + ";\n",
        )
        atomic_write(
            folder / "index.html",
            Path(__file__).with_name("week.html").read_text("utf8"),
        )
        return {k: v for k, v in status.items() if k not in ("metrics", "groups")}


def audit(raw, cfg):
    bundle, _, differences, notes = prepare(raw, cfg)
    if differences:
        raise ValueError("Stored decision differs from replay")
    analysis = bundle.analysis
    frame = next(f for f in bundle.frames if f.frame_id == bundle.selection.frame_id)
    quality = {}
    for name in cfg.members:
        metric = policy.measured(
            cfg,
            frame,
            dict(name=name, chute_id=str(bundle.catalog.models[name].chute_id)),
            bundle.source,
        )
        quality[name] = metric
    gaps = [name for name, metric in quality.items() if metric["error"]]
    return dict(
        observed_at=frame.scheduled_at.isoformat(),
        quality_policy=cfg.policy.benchmark,
        packaged_quality=quality,
        next_step=(
            "Request a reviewed tickets-v1 refresh for the exact deployment and version before relying on quality. This trial cannot update the release gate."
            if gaps
            else "Check the current prompt and policy before deploying."
        ),
        model=bundle.config.model_string,
        decision=analysis["decision"],
        overlap_pct=[
            (r.get("concentration") or {}).get("pct") for r in analysis["pool"]["pairs"]
        ],
        notes=notes,
    ), analysis["suggestion"]


def trial(config, snapshot, latest):
    """Advisory throughout. Never write the reviewed configuration."""
    cfg = PoolConfig.model_validate_json(config.read_bytes())
    raw = load(snapshot) if snapshot else live.collect(cfg)
    original, suggestion = audit(raw, cfg)
    report = dict(
        mode="advisory",
        source="snapshot" if snapshot else "public metadata",
        original=original,
        proposal=None,
        same_snapshot=None,
        latest=None,
    )
    if suggestion and original["decision"]["exit_code"] != 0:
        repaired = PoolConfig.model_validate(suggestion)
        check, _ = audit(raw, repaired)
        report["same_snapshot"] = check
        if check["decision"]["exit_code"] == 0:
            report["proposal"] = suggestion
            cfg = repaired
    if latest:
        try:
            report["latest"] = audit(live.collect(cfg), cfg)[0]
        except (ValueError, OSError, RuntimeError) as exc:
            report["latest"] = dict(
                model=cfg.model_string,
                decision=dict(exit_code=2),
                error=type(exc).__name__,
            )
    return report


def arguments(sub):
    report = sub.add_parser(
        "week", help="Rebuild the offline seven-day report from a frozen plan"
    )
    report.add_argument("--folder", type=Path, default=Path("output/v10"))
    trial = sub.add_parser(
        "pilot", help="Read-only PR review with a same-snapshot repair check"
    )
    trial.add_argument("--config", type=Path, required=True)
    src = trial.add_mutually_exclusive_group(required=True)
    src.add_argument("--snapshot", type=Path)
    src.add_argument("--live", action="store_true", help="Use public Chutes metadata")
    trial.add_argument(
        "--latest",
        action="store_true",
        help="Recheck proposed or original pool with fresh public metadata",
    )
    drill = sub.add_parser(
        "drill", help="Loopback HTTP timeout and ticket replay, with no provider calls"
    )
    drill.add_argument(
        "--refresh", type=Path, help="Verified local ticket refresh directory"
    )
    drill.add_argument("--deadline-ms", type=int, default=10000)
    drill.add_argument("--timeout-ms", type=int, default=100)
    drill.add_argument(
        "--budget",
        default="0.001288",
        help="Illustrative combined USD estimate per ticket",
    )
    drill.add_argument("--out", type=Path, help="New file for the full trace")


def main(args):
    if args.cmd == "week":
        result = build(args.folder)
    elif args.cmd == "pilot":
        result = trial(args.config, args.snapshot, args.latest)
    else:
        from .drill import replay

        result = replay(args.refresh, args.deadline_ms, args.timeout_ms, args.budget)
        if args.out:
            with args.out.open("x", encoding="utf8") as f:
                json.dump(result, f, allow_nan=False, indent=2)
            del result["traces"]
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2))
    return 0
