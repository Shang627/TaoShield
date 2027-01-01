"""Offline analysis of a fixed SN64 watch72 plan. Never mutate campaign files."""

import csv
import json
import os
import time
from datetime import UTC, datetime
from io import StringIO
from itertools import combinations
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZipFile, ZIP_DEFLATED

from .domain import ownership
from .live import exclusive
from .models import Observation
from .policy import common
from .storage import atomic_write, load

STEP, SLOTS = 900, 288
PRIMARY = "thinkingmachines/Inkling-2-Mini-TEE"
ORIGINAL = "Qwen/Qwen3.5-27B-TEE"
REPAIRED = "dealignai/GLM-5.3-Flash-UNCENSORED-TEE"


def iso(epoch):
    return datetime.fromtimestamp(epoch, UTC).isoformat()


def read_plan(folder):
    plan = json.loads((folder / "plan.json").read_bytes())
    start = plan["start"]
    if (
        type(start) is not int
        or plan["interval_seconds"] != STEP
        or plan["slots"] != SLOTS
        or plan["start_utc"] != iso(start)
        or plan["end_utc"] != iso(start + STEP * SLOTS)
        or plan["models"] != list(load().catalog.models)
    ):
        raise ValueError("unexpected campaign plan")
    return start, plan["models"]


def sample_values(sample, slot, epoch, names):
    """Recompute from ownership, including the collector's 120-second skew limit."""
    started = datetime.fromisoformat(sample["started"])
    if (
        sample["index"] != slot
        or sample["scheduled"] != iso(epoch)
        or not started.tzinfo
        or not 0 <= started.timestamp() - epoch < 300
    ):
        raise ValueError("slot mismatch")
    valid = {}
    for name in names:
        if name not in sample["observations"]:
            continue
        obs = Observation.model_validate(sample["observations"][name])
        counts, error, uncertain = ownership(obs)
        if counts and not error and not uncertain:
            valid[name] = (
                obs.started_at,
                dict(counts=counts, total=sum(counts.values())),
            )
    pairs = []
    for a, b in combinations(names, 2):
        value = None
        if (
            a in valid
            and b in valid
            and abs((valid[a][0] - valid[b][0]).total_seconds()) <= 120
        ):
            value = common(valid[a][1], valid[b][1])[1]["pct"]
        pairs.append([a, b, value])
    if pairs != sample["pairs"]:
        raise ValueError("stored pairs disagree with observations")
    return started.astimezone(UTC).isoformat(), [p[2] for p in pairs]


def percent(n, d):
    return round(n * 100 / d, 2) if d else None


def describe(a, b, series):
    values = [x for x in series if x is not None]
    high = run = longest = 0
    for v in series:
        if v is not None and v >= 80:
            high += 1
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    valid = len(values)
    shared = sum(x > 0 for x in values)
    return dict(
        left=a,
        right=b,
        valid=valid,
        shared=shared,
        high=high,
        coverage_pct=percent(valid, len(series)),
        shared_pct=percent(shared, valid),
        high_pct=percent(high, valid),
        longest_high_slots=longest,
    )


def matched(rows, before, after):
    both = [
        (r[before], r[after])
        for r in rows
        if r[before] is not None and r[after] is not None
    ]
    n = len(both)
    original = sum(a > 0 for a, b in both)
    repaired = sum(b > 0 for a, b in both)
    return dict(
        slots=len(rows),
        comparable=n,
        excluded=len(rows) - n,
        original_shared=original,
        repaired_shared=repaired,
        original_pct=percent(original, n),
        repaired_pct=percent(repaired, n),
        lower=sum(a > b for a, b in both),
        equal=sum(a == b for a, b in both),
        higher=sum(a < b for a, b in both),
    )


def analyze(folder, start, names, now, *, on_sample=None):
    keys = list(combinations(names, 2))
    before, after = [
        next(i for i, k in enumerate(keys) if set(k) == {PRIMARY, other})
        for other in (ORIGINAL, REPAIRED)
    ]
    times = []
    rows = []
    for i in range(SLOTS):
        epoch = start + i * STEP
        if epoch > now:
            break
        path = folder / "samples" / f"{i:03}.json"
        if path.is_file():
            sample = json.loads(path.read_bytes())
            stamp, values = sample_values(sample, i, epoch, names)
            if on_sample is not None:
                on_sample(i, sample)
        elif now < epoch + STEP:
            break  # collector may still be writing this slot
        else:
            stamp, values = None, [None] * len(keys)
        rows.append(values)
        times.append(stamp)
    stats = [describe(a, b, [row[i] for row in rows]) for i, (a, b) in enumerate(keys)]
    n = len(rows)
    missed = times.count(None)
    good = sum(s["valid"] for s in stats)
    unknown = (n - missed) * len(keys) - good
    ranked = [
        i
        for i, s in enumerate(stats)
        if s["valid"] and s["valid"] * 5 >= 4 * n and s["high"]
    ]
    ranked.sort(
        key=lambda i: (
            -stats[i]["high"] / stats[i]["valid"],
            -stats[i]["longest_high_slots"],
            -stats[i]["valid"],
            i,
        )
    )
    end = start + STEP * SLOTS
    report = dict(
        schema="taoshield.study.v1",
        start=iso(start),
        end=iso(end),
        final=now >= end,
        as_of=iso(int(now)),
        planned=SLOTS,
        interval_seconds=STEP,
        models=names,
        recorded=n - missed,
        missed=missed,
        valid_pairs=good,
        unknown_pairs=unknown,
        missing_pct=percent(unknown + missed * len(keys), n * len(keys)),
        comparison=matched(rows, before, after),
        original_index=before,
        repaired_index=after,
        days=[matched(rows[i : i + 96], before, after) for i in range(0, n, 96)],
        ranking=ranked,
        pairs=stats,
    )
    return report, times, rows


def csv_text(headers, rows):
    stream = StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return stream.getvalue()


def publish(out, report, times, rows):
    start = datetime.fromisoformat(report["start"]).timestamp()
    stats = report["pairs"]
    timeline = csv_text(
        [
            "slot",
            "scheduled_utc",
            "observed_utc",
            "left",
            "right",
            "common_pct",
            "state",
        ],
        (
            [
                i,
                iso(start + i * STEP),
                times[i],
                s["left"],
                s["right"],
                v,
                "missed"
                if times[i] is None
                else "unknown"
                if v is None
                else "observed",
            ]
            for i, row in enumerate(rows)
            for s, v in zip(stats, row, strict=True)
        ),
    )
    ranks = {k: i + 1 for i, k in enumerate(report["ranking"])}
    pairs = csv_text(
        ["rank", *stats[0]], ([ranks.get(i), *s.values()] for i, s in enumerate(stats))
    )
    data = json.dumps(
        dict(report=report, times=times, rows=rows),
        separators=(",", ":"),
        allow_nan=False,
    ).replace("<", "\\u003c")
    page = (
        Path(__file__)
        .with_name("study.html")
        .read_text(encoding="utf8")
        .replace("/*DATA*/", data)
    )
    files = {
        "observations.csv": timeline,
        "pairs.csv": pairs,
        "summary.json": json.dumps(report, indent=2, allow_nan=False) + "\n",
        "index.html": page,
    }
    out.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=out, delete=False) as temp:
        path = Path(temp.name)
    try:
        with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
            for name, content in files.items():
                if name == "index.html":
                    content = content.replace(
                        'href="TaoShield-study.zip" download>Report + CSV',
                        'href="observations.csv" download>All observations',
                    )
                archive.writestr(name, content)
        for name, content in files.items():
            atomic_write(out / name, content)
        os.replace(path, out / "TaoShield-study.zip")
    finally:
        path.unlink(missing_ok=True)


def follow(folder, out, watch):
    start, names = read_plan(folder)
    previous = None
    end = start + SLOTS * STEP
    while True:
        now = time.time()
        # One atomic snapshot per change. Include the end boundary even if slot 287 is present.
        signature = (
            min(SLOTS, int((now - start) // STEP)),
            tuple(
                sorted(
                    (p.name, p.stat().st_mtime_ns)
                    for p in (folder / "samples").glob("???.json")
                )
            ),
        )
        if previous != signature:
            report, times, rows = analyze(folder, start, names, now)
            publish(out, report, times, rows)
            previous = signature
            print(
                json.dumps(
                    {
                        k: report[k]
                        for k in ("as_of", "final", "recorded", "missed", "comparison")
                    }
                ),
                flush=True,
            )
        if not watch or now >= end or (out / "STOP").exists():
            return
        time.sleep(min(30, end - now))


def arguments(p):
    p.add_argument("--campaign", type=Path, default=Path("output/watch72"))
    p.add_argument("--out", type=Path, default=Path("output/v07/study"))
    p.add_argument(
        "--follow",
        action="store_true",
        help="Refresh locally until the window closes or STOP exists",
    )


def main(args):
    folder, out = args.campaign.resolve(), args.out.resolve()
    if out.is_relative_to(folder) or folder.is_relative_to(out):
        print("Keep the study separate from its input.")
        return 2
    try:
        with exclusive(out / ".study.lock"):
            follow(folder, out, args.follow)
        return 0
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError):
        print(
            "Study failed. Check the plan, evidence, output lock and directory. No missing value was imputed.",
            flush=True,
        )
        return 2
