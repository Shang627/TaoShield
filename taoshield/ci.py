"""GitHub Actions entry point, also runnable locally without a GitHub account."""

import argparse
import json
import os
from pathlib import Path

from .live import collect
from .models import PoolConfig
from .service import prepare
from .storage import TRIAL, load

STATUS = ("pass", "blocked", "unknown")


def _pairs(items):
    for p in items:
        risk = p["concentration"]
        pct = f"{risk['pct']:.2f}%" if risk else "—"
        flags = ", ".join(dict.fromkeys(r["code"] for r in p["reasons"]))
        yield f"| `{p['left']}` | `{p['right']}` | {pct} | {STATUS[p['exit_code']]} | {flags or '—'} |"


def summary(report):
    code = report["exit_code"]
    mode = report["mode"]
    lines = [f"## TaoShield · {STATUS[code].upper()} · {mode}", ""]
    if mode != "live":
        lines += ["**Offline replay only. This is not a live release approval.**", ""]
    if "error" in report:
        return "\n".join(lines + [report["error"], ""])
    pool = report["pool"]
    pairs = len(pool["pairs"])
    lines += [
        f"`{pool['model']}`",
        "",
        f"Strategy **{pool['strategy']}** · {len(pool['members'])} models · {pairs} {'pair' if pairs == 1 else 'pairs'} · {pool['blocked']} blocked · {pool['unknown']} unknown",
        f"Observed {report['observed_at']} · shared concentration limit {report['policy']['max_common_pct']}% · directory budget USD {report['budget_usd'] or 'unknown'} per request",
        "",
        "| Member A | Member B | Common share | Decision | Reasons |",
        "|---|---|---:|---|---|",
        *_pairs(pool["pairs"]),
        "",
    ]
    if report["unavailable_candidates"]:
        lines.append("Some optional candidates were unavailable. See report.json.")
    if pool["change"]:
        lines += [
            "### Suggested pool (same evidence only)",
            f"`{pool['change']['model']}`",
            "Review suggested.json and rerun the live check before deploying.",
        ]
    if code == 2:
        lines.append(
            "Required public evidence or matching benchmark data is missing. Do not release."
        )
    return "\n".join(lines) + "\n"


def check(config, mode, directory):
    if mode not in ("live", "trial", "sample"):
        raise ValueError("invalid source")
    if config.stat().st_size > 65536:
        raise ValueError("oversized config")
    raw = json.loads(config.read_bytes())
    if not isinstance(raw, dict) or "model" not in raw:
        raise ValueError("expected model")
    cfg = PoolConfig.model_validate(raw)
    if cfg.policy.mode != "strict":
        raise ValueError("strict policy required")
    base = (
        collect(cfg) if mode == "live" else load(TRIAL) if mode == "trial" else load()
    )
    bundle, _, diffs, _ = prepare(base, cfg if mode != "live" else None)
    if diffs:
        raise ValueError("inconsistent evidence")
    a = bundle.analysis
    pool = a["pool"]
    frame = next(f for f in bundle.frames if f.frame_id == bundle.selection.frame_id)
    report = dict(
        mode=mode,
        exit_code=a["decision"]["exit_code"],
        pool=pool,
        policy=cfg.policy.model_dump(mode="json"),
        budget_usd=a["budget_usd"],
        observed_at=frame.scheduled_at.isoformat(),
        decision=a["decision"],
        unavailable_candidates=bundle.catalog.unavailable_candidates,
    )
    (directory / "evidence.json").write_text(bundle.model_dump_json(), encoding="utf8")
    if a["suggestion"]:
        (directory / "suggested.json").write_text(
            json.dumps(a["suggestion"], ensure_ascii=False, indent=2) + "\n",
            encoding="utf8",
        )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=("live", "trial", "sample"), default="live")
    args = parser.parse_args(argv)
    directory = args.out
    if directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        print("TaoShield requires a fresh output directory.")
        return 2
    directory.mkdir(parents=True, exist_ok=True)
    try:
        report = check(args.config, args.mode, directory)
    except (ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        # Validation exceptions may contain untrusted raw input, including accidental secrets.
        detail = "Cannot read the pool or verify evidence. Use a strict native model config with 2–20 members."
        if isinstance(exc, ValueError) and str(exc).startswith(
            (
                "当前目录未收录",
                "HTTP 429",
                "无法读取公开模型目录",
                "接口限流",
                "所选模型不在证据目录中",
                "已有本机采集任务",
            )
        ):
            detail = str(exc).split("：")[0]
        report = dict(mode=args.mode, exit_code=2, error=detail)
    code = report["exit_code"]
    md = summary(report)
    (directory / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    (directory / "summary.md").write_text(md, encoding="utf8")
    for key, value in [
        ("GITHUB_STEP_SUMMARY", md),
        (
            "GITHUB_OUTPUT",
            f"exit-code={code}\nverdict={STATUS[code]}\nsource={args.mode}\n",
        ),
    ]:
        if key in os.environ:
            with open(os.environ[key], "a", encoding="utf8") as f:
                f.write(value)
    print(f"TaoShield {args.mode} · {STATUS[code]} ({code})")
    if code:
        print(
            "::error title=TaoShield::"
            + report.get(
                "error",
                "Pool blocked by policy."
                if code == 1
                else "Incomplete evidence. See the job summary.",
            )
        )
    return code


if __name__ == "__main__":
    raise SystemExit(main())
