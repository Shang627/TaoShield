"""Scheduled strict pool checks, durable transitions and replayable evidence."""

import json
import re
import sys
import time
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import requests

from . import live, subnet_router
from .ci import STATUS
from .models import PoolConfig
from .monitor_page import render
from .service import prepare
from .storage import TRIAL, atomic_write, load

HISTORY = 288
EVIDENCE = 24


def arguments(p):
    p.add_argument(
        "--config",
        type=Path,
        required=True,
        help="Strict native JSON with an explicit budget",
    )
    p.add_argument(
        "--out", type=Path, required=True, help="Dedicated, local history directory"
    )
    p.add_argument(
        "--interval",
        type=int,
        help="Seconds between starts (60 to 86400). Omit for one check.",
    )
    p.add_argument(
        "--count",
        type=int,
        help="Stop after N checks. Defaults to continuous with --interval.",
    )
    p.add_argument(
        "--trial", action="store_true", help="Only use the bundled offline trial"
    )
    group = p.add_mutually_exclusive_group()
    group.add_argument(
        "--router-url",
        help="Subnet Router origin. Reads /v1/chat/models over HTTPS or loopback.",
    )
    group.add_argument(
        "--router-catalog",
        type=Path,
        help="Saved /v1/chat/models JSON. Requires --trial.",
    )


def read_template(path):
    if path.stat().st_size > 65536:
        raise ValueError("config too large")
    cfg = PoolConfig.model_validate_json(path.read_bytes())
    if not cfg.route or cfg.policy.mode != "strict" or cfg.budget_usd is None:
        raise ValueError("strict native config with explicit budget required")
    return cfg


def source(args):
    if args.router_url is not None:
        return "router-live"
    if args.router_catalog:
        return "router-trial"
    return "trial" if args.trial else "live"


def inspect_pool(args, cfg):
    if args.router_catalog:
        if args.router_catalog.stat().st_size > 1048576:
            raise subnet_router.RouterError("router_response_too_large")
        cfg = subnet_router.resolve(cfg, json.loads(args.router_catalog.read_bytes()))
    original = cfg
    if args.router_url is not None:
        cfg = subnet_router.resolve(
            original, subnet_router.catalog_from(args.router_url)
        )
    base = load(TRIAL) if args.trial else live.collect(cfg)
    if args.router_url is not None:
        current = subnet_router.resolve(
            original, subnet_router.catalog_from(args.router_url)
        )
        if current != cfg:
            raise subnet_router.RouterError("router_changed_during_check")
    bundle, _, diffs, _ = prepare(base, cfg if args.trial else None)
    if diffs:
        raise ValueError("inconsistent evidence")
    frame = next(f for f in bundle.frames if f.frame_id == bundle.selection.frame_id)
    if (
        not args.trial
        and not 0 <= (live.now() - frame.scheduled_at).total_seconds() < 300
    ):
        raise ValueError("stale observation")
    analysis = bundle.analysis
    pool = analysis["pool"]
    pairs = []
    for pair in pool["pairs"]:
        risk = pair["concentration"]
        pairs.append(
            dict(
                left=pair["left"],
                right=pair["right"],
                status=STATUS[pair["exit_code"]],
                pct=risk["pct"] if risk and pair["state"] != "unknown" else None,
                shared_identity=risk["hotkey"] if risk else None,
                reasons=sorted({r["code"] for r in pair["reasons"]}),
            )
        )
    return dict(
        status=STATUS[analysis["decision"]["exit_code"]],
        observed_at=frame.scheduled_at.isoformat(),
        model=pool["model"],
        pairs=pairs,
        change=pool["change"],
        limit_pct=cfg.policy.max_common_pct,
        budget_usd=str(cfg.budget_usd),
        unavailable=bundle.catalog.unavailable_candidates,
    ), bundle


def transitions(previous, row):
    """Track the last *known* result across observation gaps. Never impute a pass."""
    same = previous and previous["scope"] == row["scope"]
    last = previous if same else {}
    before = last.get("status")
    known = last.get("last_known")
    status = row["status"]
    flags = []
    if not same:
        flags.append("baseline" if not previous else "configuration_changed")
    elif datetime.fromisoformat(row["checked_at"]) > datetime.fromisoformat(
        last["valid_until"]
    ):
        flags.append("monitoring_gap")
    if status == "unknown":
        if before != "unknown" or row.get("error") != last.get("error"):
            flags.append("evidence_missing")
    else:
        if before == "unknown":
            flags.append("evidence_restored")
        if status == "blocked" and known != "blocked":
            flags.append("risk_detected")
        if status == "pass" and known == "blocked":
            flags.append("recovered")
    if (
        row.get("model")
        and last.get("last_model")
        and row["model"] != last["last_model"]
    ):
        flags.append("fallback_changed")
    failed = [
        [p["left"], p["right"], p["reasons"]]
        for p in row["pairs"]
        if p["status"] != "pass"
    ]
    if before == status and failed != last.get("failed_pairs"):
        flags.append("affected_pairs_changed")
    # Detect movement even when the threshold verdict stays the same.
    previous_pairs = {(p["left"], p["right"]): p for p in last.get("pairs", [])}
    for pair in row["pairs"]:
        old = previous_pairs.get((pair["left"], pair["right"]))
        if not old or old["pct"] is None or pair["pct"] is None:
            continue
        if old.get("shared_identity") != pair.get("shared_identity"):
            flags.append("shared_identity_changed")
        if old["pct"] < 80 <= pair["pct"]:
            flags.append("high_concentration")
    row.update(
        events=list(dict.fromkeys(flags)),
        last_known=known if status == "unknown" else status,
        last_model=row.get("model") or last.get("last_model"),
        failed_pairs=failed,
    )


def tick(args):
    out = args.out
    history = out / "history.json"
    if not history.exists() and any(
        (out / name).exists()
        for name in ("index.html", "latest.json", "alerts.jsonl", "evidence")
    ):
        raise ValueError("output already in use")
    rows = json.loads(history.read_bytes()) if history.exists() else []
    mode = source(args)
    if not isinstance(rows, list) or (rows and rows[-1]["source"] != mode):
        raise ValueError("history source mismatch")
    previous = rows[-1] if rows else None
    # A source or policy change must never masquerade as a recovery.
    scope = previous["scope"] if previous else None
    bundle = None
    error = "invalid_config"
    try:
        cfg = read_template(args.config)
        signature = [cfg.native_config(), args.router_url, str(args.router_catalog)]
        scope = sha256(json.dumps(signature, sort_keys=True).encode()).hexdigest()
        error = "unverified_evidence"
        result, bundle = inspect_pool(args, cfg)
        if read_template(args.config) != cfg:
            bundle = None
            error = "configuration_changed_during_check"
            raise ValueError(error)
    except (
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        OSError,
        requests.RequestException,
    ) as exc:
        bundle = None
        if isinstance(exc, subnet_router.RouterError):
            error = str(exc)
        elif isinstance(exc, live.Limited) or (not args.trial and live.cooldown()):
            error = "rate_limited"
        elif isinstance(exc, requests.RequestException):
            error = "router_unavailable"
        elif str(exc).startswith("当前目录未收录"):
            error = "model_unavailable"
        elif str(exc).startswith("已有本机采集"):
            error = "collector_busy"
        elif str(exc).startswith("无法读取公开模型目录"):
            error = "catalog_unavailable"
        result = dict(status="unknown", error=error, pairs=[])
    now = live.now()
    if previous and now <= datetime.fromisoformat(previous["checked_at"]):
        raise ValueError("clock moved backwards")
    row = dict(
        **result,
        checked_at=now.isoformat(),
        source=mode,
        scope=scope,
        valid_until=(now + timedelta(seconds=(args.interval or 900) * 1.5)).isoformat(),
    )
    transitions(previous, row)
    if bundle:
        filename = now.strftime("%Y%m%dT%H%M%S%fZ.json")
        atomic_write(out / "evidence" / filename, bundle.model_dump_json())
        row["evidence"] = "evidence/" + filename
    rows.append(row)
    snapshots = [entry["evidence"] for entry in rows if "evidence" in entry]
    expired = set(snapshots[:-EVIDENCE])
    expired.update(
        entry["evidence"] for entry in rows[:-HISTORY] if "evidence" in entry
    )
    rows = rows[-HISTORY:]
    for entry in rows:
        if entry.get("evidence") in expired:
            entry.pop("evidence")
    publish(out, rows)
    for filename in expired:
        if re.fullmatch(r"evidence/[0-9]{8}T[0-9]{12}Z\.json", filename):
            (out / filename).unlink(missing_ok=True)
    return row


def publish(out, rows):
    """The history is authoritative. Other files are regenerated on each check."""
    page = render(rows)
    alerts = [r for r in rows if r["events"]]
    atomic_write(out / "history.json", json.dumps(rows, ensure_ascii=False))
    atomic_write(
        out / "latest.json", json.dumps(rows[-1], indent=2, ensure_ascii=False)
    )
    atomic_write(out / "alerts.jsonl", "".join(json.dumps(r) + "\n" for r in alerts))
    atomic_write(out / "index.html", page)


def main(args):
    if (
        args.count is not None
        and args.count < 1
        or args.interval is not None
        and not 60 <= args.interval <= 86400
        or not args.interval
        and args.count not in (None, 1)
        or args.trial
        and (args.router_url is not None or args.interval)
        or args.router_catalog
        and not args.trial
    ):
        print(
            "Invalid monitor options. Use --help. Offline trials are single checks.",
            file=sys.stderr,
        )
        return 2
    try:
        with live.exclusive(args.out / ".monitor.lock"):
            count = 0
            while True:
                start = time.monotonic()
                row = tick(args)
                count += 1
                print(json.dumps(row), flush=True)
                if row["events"]:
                    print(
                        "TaoShield",
                        row["source"],
                        row["status"],
                        *row["events"],
                        file=sys.stderr,
                        flush=True,
                    )
                if not args.interval or count == args.count:
                    return STATUS.index(row["status"])
                remaining = args.interval - (time.monotonic() - start)
                time.sleep(remaining if remaining > 0 else args.interval)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        print(
            "Monitor stopped. Check output path, lock, clock and history format. Use a separate directory for each source.",
            file=sys.stderr,
        )
        return 2
