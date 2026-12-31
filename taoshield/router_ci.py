"""One read-only Subnet Router check, with separate policy and CI outcomes."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .ci import STATUS
from .monitor import tick
from .storage import atomic_write


def summary(r):
    title = f"## TaoShield · Subnet Router · {r['verdict'].upper()}"
    lines = [title, "", f"**{r['mode']}** · {r['enforcement']} · {r['checked_at']}", ""]
    if r["mode"] == "trial":
        lines += [
            "Historical replay with a saved catalog. Do not use for release approval.",
            "",
        ]
    if "error" in r:
        lines.append(f"Could not verify the first retry. Reason: `{r['error']}`.")
    else:
        pct = "Unknown" if r["pct"] is None else f"{r['pct']}%"
        lines += [
            "| Requested | Predicted first retry | Common share | Limit |",
            "|---|---|---:|---:|",
            f"| `{r['primary']}` | `{r['fallback']}` | {pct} | {r['limit_pct']}% |",
            "",
            f"Observed {r['observed_at']} · reasons: {', '.join(r['reasons']) or 'none'}",
        ]
        if r.get("alternative"):
            lines += [
                "",
                f"Review `{r['alternative']}` within the configured budget. Change the catalog order and recheck.",
            ]
    lines += [
        "",
        "Explicit Chutes model error only. No routing changes or live inference.",
        "",
    ]
    return "\n".join(lines)


def run(args):
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("fresh output directory required")
    # Keep the raw monitor history and replay bundle private to the runner.
    with TemporaryDirectory() as tmp:
        row = tick(
            argparse.Namespace(
                out=Path(tmp),
                config=args.config,
                trial=args.mode == "trial",
                interval=None,
                router_url=args.router_url,
                router_catalog=args.router_catalog,
            )
        )
    code = STATUS.index(row["status"])
    r = dict(
        mode=args.mode,
        enforcement=args.enforcement,
        verdict=row["status"],
        exit_code=code,
        checked_at=row["checked_at"],
    )
    if "error" in row:
        r["error"] = row["error"]
    else:
        (pair,) = row["pairs"]
        r.update(
            primary=pair["left"],
            fallback=pair["right"],
            pct=pair["pct"],
            limit_pct=row["limit_pct"],
            budget_usd=row["budget_usd"],
            observed_at=row["observed_at"],
            reasons=pair["reasons"],
            alternative=(row.get("change") or {}).get("new"),
        )
    md = summary(r)
    atomic_write(args.out / "report.json", json.dumps(r, indent=2) + "\n")
    atomic_write(args.out / "summary.md", md)
    outputs = (
        f"exit-code={code}\nverdict={r['verdict']}\nfallback={r.get('fallback', '')}\n"
    )
    for key, value in [("GITHUB_STEP_SUMMARY", md), ("GITHUB_OUTPUT", outputs)]:
        if key in os.environ:
            with open(os.environ[key], "a", encoding="utf-8") as stream:
                stream.write(value)
    severity = "warning" if args.enforcement == "warn" else "error"
    prefix = f"::{severity}::" if code else ""
    print(f"{prefix}Subnet Router {args.mode} {r['verdict']} ({code})")
    return 0 if args.enforcement == "warn" else code


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--mode", choices=("live", "trial"), required=True)
    p.add_argument("--enforcement", choices=("warn", "block"), default="warn")
    p.add_argument("--out", type=Path, required=True)
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--router-url")
    src.add_argument("--router-catalog", type=Path)
    args = p.parse_args(argv)
    if (args.mode == "trial") != bool(args.router_catalog) or args.router_url == "":
        p.error("use --router-url for live, --router-catalog for trial")
    try:
        return run(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print(
            "::error::Unable to create the Subnet Router report. Use a fresh output directory."
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
