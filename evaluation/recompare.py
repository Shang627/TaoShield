"""Offline re-score, conditional historical replay and forward-only follow-up."""

import argparse
from datetime import datetime
from html import escape
from itertools import combinations
import json
import time

import refresh as batch
from refresh import run90, ROOT, PRIMARY, OUT
from score import rows
from taoshield import advisor as a, study, quality, live
from taoshield.models import Catalog
from taoshield.storage import atomic_write

CAMPAIGN = ROOT.parent / "output/watch72"
DAY = a.DAY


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
    expected = batch.schedule(names)
    if (
        not set(names) <= set(batch.FULL)
        or len(set(names)) != len(names)
        or any(plan[k] != v for k, v in expected.items())
    ):
        raise ValueError("Invalid ticket plan")
    records = rows(folder / "results.jsonl")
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
    answers = {
        c["id"]: c["expected"]
        for c in read(ROOT.parent / "taoshield/static/inference.json")["cases"]
    }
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
            run90.estimate(rate, r["prompt_tokens"], r["completion_tokens"])
            for r in part
            if all(k in r for k in usage)
        )
        ceiling = known + unknown * run90.reserve(rate)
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


def evaluate(folder, campaign, now):
    after, scores, table = rescore(folder)
    decision = stamp(after["at"])
    start, names = study.read_plan(campaign)
    end = start + study.STEP * study.SLOTS
    if not start + DAY * study.STEP <= decision <= now:
        raise ValueError("No verified selection window")
    samples = {}

    def retain(i, s):
        samples[i] = s

    report, times, values = study.analyze(campaign, start, names, now, on_sample=retain)
    for i, s in samples.items():
        if stamp(s["finished"]) < stamp(times[i]) or any(
            stamp(o["started_at"]) > stamp(s["finished"])
            for o in s["observations"].values()
        ):
            raise ValueError("Invalid observation time")
        if stamp(s["finished"]) > min(now, end):
            values[i] = [None] * len(values[i])
    # Every slot scheduled before the verified postflight is historical.
    split = min(study.SLOTS, int((decision - start) // study.STEP) + 1)
    historical = []
    for i in range(split):
        if i in samples and stamp(samples[i]["finished"]) <= decision:
            historical.append(values[i])
        else:
            historical.append([None] * len(values[0]))
    meta = after["models"]
    catalog = Catalog.model_validate(after["catalog"])
    if catalog.captured_at.timestamp() > decision:
        raise ValueError("Catalog timestamp exceeds decision")
    boundary = dict(
        catalog={
            n: dict(id=m["chute_id"], pricing=m["rates"]) for n, m in meta.items()
        },
        observations={n: dict(version=m["version"]) for n, m in meta.items()},
    )
    for n, m in meta.items():
        entry = catalog.models[n]
        if (
            str(entry.chute_id) != m["chute_id"]
            or entry.pricing.model_dump(mode="json") != m["rates"]
        ):
            raise ValueError("Catalog mismatch")
    models = [PRIMARY, *[r["model"] for r in table]]
    if not set(models) <= set(names):
        raise ValueError("Model outside campaign")
    # watch72 stores all 190 pairs in campaign order. The public postflight
    # catalog intentionally contains only the tested subset, in a different order.
    indices = {frozenset(pair): i for i, pair in enumerate(combinations(names, 2))}
    scope_models = [n for n in models if n in catalog.models]
    columns = [indices[frozenset(pair)] for pair in combinations(scope_models, 2)]

    def project(rows):
        return [[row[i] for i in columns] for row in rows]

    def run(history, validation, first, planned):
        snap = a.snapshot(
            scope_models, project(history), boundary, catalog, scores, decision
        )
        pick = a.decide(snap, PRIMARY, a.Limits())
        pick["ranking"] = [r for r in pick["ranking"] if r["name"] in models]
        for row in pick["ranking"]:
            item = next(t for t in table if t["model"] == row["name"])
            if item["status"] != "Verified":
                row["reasons"] = [item["status"]]
        pick.pop("config", None)
        scope = [PRIMARY, *pick["eligible"]]
        mask = [
            all(
                a.binding(samples.get(i, {}), n) == a.binding(boundary, n)
                for n in scope
            )
            for i in range(first, first + len(validation))
        ]
        exp = a.compare(
            pick, scope_models, project(validation), mask, offset=first, planned=planned
        )
        return dict(selection=pick, experiment=exp)

    return dict(
        as_of=report["as_of"],
        decision=after["at"],
        end=report["end"],
        final=report["final"],
        first_forward=split,
        quality=table,
        replay=run(historical[:DAY], historical[DAY:], DAY, split - DAY),
        forward=run(historical[-DAY:], values[split:], split, study.SLOTS - split),
    )


def publish(out, data):
    out.mkdir(parents=True, exist_ok=True)

    def table(head, records, filename):
        atomic_write(out / filename, study.csv_text(head, records))

        def row(items, cell):
            return (
                "<tr>"
                + "".join(
                    f"<{cell}>{escape(str(x)) if x is not None else '—'}</{cell}>"
                    for x in items
                )
                + "</tr>"
            )

        return (
            "<div><table>"
            + row(head, "th")
            + "".join(row(rec, "td") for rec in records)
            + "</table></div>"
        )

    html = """<!DOCTYPE html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width, initial-scale=1"><title>TaoShield · Candidate refresh</title>
<style>body{background:#0a1221;color:#cddded;font:16px/1.6 system-ui;margin:4% auto;padding:0 4%;max-width:1240px}h1,h2{color:white}h2{margin:36px 0 6px}b,th{color:#74e9c2}div{overflow:auto;border:1px solid #2a3f55;border-radius:12px}table{width:100%;border-collapse:collapse;text-align:left;font-size:14px}td,th{padding:12px;background:#101e30;white-space:nowrap;border-bottom:1px solid #26374c}</style>
<b>TAOSHIELD &nbsp; / &nbsp; SN64 &nbsp; / &nbsp; v0.8</b><h1>New evidence for Inkling fallbacks</h1>"""
    html += f"<p>Decision {escape(data['decision'])} · As of {escape(data['as_of'])} · {'Closed' if data['final'] else 'Interim'}</p>"
    html += "<p>30 tickets per backup. Require 27 correct within 10 seconds, P95 ≤ 6,000 ms, average ticket ≤ $0.0006, 1,000 input + 200 output price ≤ $0.00118, verified deployment and ≥ 80% pair coverage.</p>"
    html += table(
        [
            "Backup",
            "Passed / 30",
            "P95 ms",
            "Known list USD",
            "Missing usage",
            "Checks",
        ],
        [list(q.values()) for q in data["quality"]],
        "quality.csv",
    )
    for key, title, desc in [
        (
            "forward",
            "Forward observations",
            "Selection uses the preceding 96 slots. Only slots scheduled after the new measurements and version checks count here.",
        ),
        (
            "replay",
            "Conditional historical replay",
            "Applies today's quality and prices to the original day-one overlap history. These measurements were unavailable then. This is a retrospective sensitivity check.",
        ),
    ]:
        p = data[key]["selection"]
        e = data[key]["experiment"]
        html += f"<h2>{title}</h2><p>{desc}</p><p><b>{len(p['eligible'])} eligible · {e['matched']} matched · {e['stable']} with matching versions</b> · {e['slots']} / {e['planned']} slots elapsed · {e['excluded']} excluded</p>"
        if not e["matched"]:
            html += "<p>There are no comparable observations yet. Missing rates remain blank.</p>"
        if len(p["eligible"]) < 2:
            html += "<p>Fewer than two eligible backups. This window cannot distinguish selection strategies.</p>"
        html += table(
            [
                "Rule",
                "Selection",
                "USD / call",
                "Shared %",
                "High %",
                "Mean %",
                "Same versions %",
            ],
            [
                [
                    r["strategy"],
                    r["models"][0] if len(r["models"]) == 1 else "Equal weights",
                    r["expected_cost_usd"],
                    r["shared_pct"],
                    r["high_pct"],
                    r["mean_pct"],
                    r["same_version"]["shared_pct"],
                ]
                for r in e["results"]
            ],
            key + ".csv",
        )
        start = stamp(data["end"]) - study.SLOTS * study.STEP
        matched = [s for s in e["observations"] if s["matched"]]
        atomic_write(
            out / (key + "-matched.csv"),
            study.csv_text(
                ["slot", "scheduled_utc", "same_version", *p["eligible"]],
                (
                    [
                        s["slot"],
                        study.iso(start + s["slot"] * study.STEP),
                        s["same_version"],
                        *[s["common_pct"][n] for n in p["eligible"]],
                    ]
                    for s in matched
                ),
            ),
        )
        html += f'<p><a style="color:#74e9c2" href="{key}-matched.csv">Matched slots (CSV)</a> · <a style="color:#74e9c2" href="{key}.csv">Strategy metrics (CSV)</a></p>'
        html += "<h3>Eligibility and selection history</h3>"

        def shared_count(row):
            if not matched or row["name"] not in p["eligible"]:
                return None
            return sum(s["common_pct"][row["name"]] > 0 for s in matched)

        html += table(
            [
                "Backup",
                "Valid / 96",
                "History shared %",
                "Estimated USD",
                "Decision",
                "Matched slots with overlap",
            ],
            [
                [
                    r["name"],
                    r["valid"],
                    r["shared_pct"],
                    r["cost"],
                    ", ".join(r["reasons"]) or "Eligible",
                    shared_count(r),
                ]
                for r in p["ranking"]
            ],
            key + "-ranking.csv",
        )
    html += "<p>Uniform random is an exact expectation. Matched slots require valid observations for every eligible backup. Shared means any shared visible miner, high means at least 80% common concentration. The main estimate follows model names across changes. The sensitivity column requires all deployments and versions to match the new checks. Visible overlap cannot predict outages. USD values use catalog rates and exclude billing adjustments.</p></html>"
    atomic_write(out / "report.json", json.dumps(data, indent=2, allow_nan=False))
    atomic_write(out / "index.html", html)


def follow(folder, campaign, watch):
    out = folder / "comparison"
    with live.exclusive(folder / ".report.lock"):
        previous = None
        while True:
            files = tuple(
                sorted(p.name for p in (campaign / "samples").glob("???.json"))
            )
            now = time.time()
            start, _ = study.read_plan(campaign)
            state = (files, int((now - start) // study.STEP))
            if state != previous:
                data = evaluate(folder, campaign, now)
                if (out / "report.json").exists():
                    saved = read(out / "report.json")
                    if (
                        any(
                            saved[k] != data[k]
                            for k in ["decision", "replay", "quality"]
                        )
                        or saved["forward"]["selection"] != data["forward"]["selection"]
                    ):
                        raise ValueError("Frozen evidence changed")
                publish(out, data)
                for k in ["replay", "forward"]:
                    print(
                        k,
                        len(data[k]["selection"]["eligible"]),
                        "eligible",
                        data[k]["experiment"]["matched"],
                        "matched",
                        flush=True,
                    )
                previous = state
            if not watch or data["final"] or (folder / "STOP").exists():
                break
            time.sleep(30)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--follow", action="store_true")
    follow(OUT, CAMPAIGN, parser.parse_args().follow)
