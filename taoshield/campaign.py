"""Follow watch72's immutable samples locally. No API or inference requests."""

import argparse
from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import time

from . import live, monitor
from .domain import ownership
from .models import Observation
from .policy import common
from .storage import atomic_write


def measure(sample, left, right):
    """Recompute a pair instead of treating missing CSV entries as 0%."""
    observations = sample["observations"]
    entries = []
    times = []
    for name in (left, right):
        if name not in observations:
            return None
        obs = Observation.model_validate(observations[name])
        counts, error, uncertain = ownership(obs)
        if error or uncertain or not counts:
            return None
        times.append(obs.started_at)
        entries.append(dict(counts=counts, total=sum(counts.values())))
    if abs((times[0] - times[1]).total_seconds()) > 120:
        return None
    return common(*entries)


def point(sample, cfg, slot, scheduled, interval, previous):
    left, right = cfg.members
    result = measure(sample, left, right) if sample else None
    limit = cfg.policy.max_common_pct
    check = sample["started"] if sample else scheduled.isoformat()
    if result is None:
        status = "unknown"
        risk = {}
        reasons = ["evidence" if sample else "missed"]
    else:
        ratio, risk = result
        status = "blocked" if ratio > limit or ratio == 100 else "pass"
        reasons = ["shared"] if status == "blocked" else []
    pair = dict(
        left=left,
        right=right,
        pct=risk.get("pct"),
        shared_identity=risk.get("hotkey"),
        status=status,
        reasons=reasons,
    )
    row = dict(
        slot=slot,
        checked_at=check,
        status=status,
        pairs=[pair],
        source="campaign",
        scope=f"{cfg.model_string}/{limit}",
        model=cfg.model_string,
        limit_pct=limit,
        valid_until=(scheduled + timedelta(seconds=interval * 1.5)).isoformat(),
    )
    if sample:
        row["observed_at"] = check
    monitor.transitions(previous, row)
    return row


def follow(folder, out, configs, watch):
    plan = json.loads((folder / "plan.json").read_bytes())
    start = datetime.fromtimestamp(plan["start"], UTC)
    interval = plan["interval_seconds"]
    slots = plan["slots"]
    if slots != 288 or interval != 900:
        raise ValueError("Expected a 72-hour, 15-minute watch72 plan")
    for key in configs:
        dest = out / key
        if dest.exists() and any(dest.iterdir()):
            previous = json.loads((dest / "history.json").read_bytes())
            if not previous or previous[-1]["source"] != "campaign":
                raise ValueError("Choose a dedicated output folder")
    for cfg in configs.values():
        if len(cfg.members) != 2 or not set(cfg.members) <= set(plan["models"]):
            raise ValueError("Each pair must belong to the campaign")
    history = {key: [] for key in configs}
    index = 0
    end = start + timedelta(seconds=slots * interval)
    while True:
        now = live.now()
        dirty = False
        while index < slots:
            scheduled = start + timedelta(seconds=index * interval)
            if now < scheduled:
                break
            path = folder / "samples" / f"{index:03}.json"
            sample = None
            if path.is_file():
                sample = json.loads(path.read_bytes())
                if (
                    sample["index"] != index
                    or datetime.fromisoformat(sample["scheduled"]) != scheduled
                ):
                    raise ValueError("Sample does not match this plan")
            elif now < scheduled + timedelta(seconds=interval):
                break
            for key, cfg in configs.items():
                rows = history[key]
                row = point(
                    sample, cfg, index, scheduled, interval, rows[-1] if rows else None
                )
                rows.append(row)
            index += 1
            dirty = True
        if dirty:
            for key, rows in history.items():
                monitor.publish(out / key, rows)
            pairs = [
                (a["pairs"][0]["pct"], b["pairs"][0]["pct"])
                for a, b in zip(history["original"], history["repaired"])
                if "unknown" not in (a["status"], b["status"])
            ]
            summary = dict(
                slots=index,
                comparable=len(pairs),
                unknown=index - len(pairs),
                lower=sum(a > b for a, b in pairs),
                equal=sum(a == b for a, b in pairs),
                higher=sum(a < b for a, b in pairs),
                original_shared=sum(a > 0 for a, b in pairs),
                repaired_shared=sum(b > 0 for a, b in pairs),
                end=end.isoformat(),
            )
            atomic_write(out / "comparison.json", json.dumps(summary, indent=2))
            atomic_write(out / "index.html", comparison(summary, history))
            print(json.dumps(summary), flush=True)
        if not watch or index == slots or now >= end or (out / "STOP").exists():
            return
        time.sleep(30)


def comparison(summary, history):
    from html import escape
    from .monitor_page import comparison_page

    lines = []
    for name in ("original", "repaired"):
        rows = history[name]
        line = "".join(
            f'<i class="{row["status"]}" title="Slot {row["slot"]} · {row["status"]} · '
            f'{row["pairs"][0]["pct"] if row["pairs"][0]["pct"] is not None else "unknown"}"></i>'
            for row in rows
        )
        pair = rows[-1]["pairs"][0]
        lines.append(
            f'<section><div class="flex"><a href="{name}/index.html">{name.title()} ↗</a>'
            f"<strong>{summary[name + '_shared']} / {summary['comparable']} with overlap</strong></div>"
            f'<p>{escape(pair["left"])} + {escape(pair["right"])}</p><div class="track">{line}</div></section>'
        )
    return comparison_page(summary, "".join(lines), history["original"][-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, default=Path("output/watch72"))
    parser.add_argument("--out", type=Path, default=Path("output/v06/campaign"))
    parser.add_argument(
        "--original", type=Path, default=Path("examples/native-blocked.json")
    )
    parser.add_argument("--repaired", type=Path, default=Path("chutes.json"))
    parser.add_argument(
        "--follow",
        action="store_true",
        help="Poll local files every 30 seconds until the last sample or STOP",
    )
    args = parser.parse_args()
    configs = {
        k: monitor.read_template(getattr(args, k)) for k in ("original", "repaired")
    }
    if args.out.resolve().is_relative_to(args.campaign.resolve()):
        parser.error("Keep reports separate from campaign evidence")
    with live.exclusive(args.out / ".monitor.lock"):
        follow(args.campaign, args.out, configs, args.follow)


if __name__ == "__main__":
    main()
