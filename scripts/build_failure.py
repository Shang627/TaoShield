"""Rebuild the fixed v0.9 study locally, without network or paid inference."""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT))
from taoshield import failure  # noqa: E402


def build(campaign, refresh):
    import recompare
    from taoshield import study

    now = datetime.fromisoformat("2027-01-01T15:36:59+00:00").timestamp()
    start, _ = study.read_plan(campaign)
    samples = {}
    trial = recompare.evaluate(refresh, campaign, now, samples_out=samples)
    if start != 1798558597 or not trial["final"] or trial["first_forward"] != 276:
        raise ValueError("Expected the completed v0.8 decision windows")
    output = dict(schema=1, start=start, step=study.STEP, decision=trial["decision"])
    original = [study.PRIMARY, study.ORIGINAL, study.REPAIRED]
    pairs = [failure.snapshot(samples[i], original) if i in samples else None
             for i in range(study.SLOTS)]
    output["routes"] = dict(first=0, models=original, rows=pairs,
                            choices={"Original": [1], "Repaired": [2]})
    for name in ("replay", "forward"):
        exp = trial[name]["experiment"]
        strategies = exp["results"]
        models = [study.PRIMARY, *strategies[0]["models"]]
        if len(set(models)) != 10 or len(models) != 10 or len(strategies) != 4:
            raise ValueError("Expected nine eligible backups and four rules")
        choices = {r["strategy"]: [models.index(n) for n in r["models"]] for r in strategies}
        rows, stable = [], []
        obs = exp["observations"]
        for offset, record in enumerate(obs):
            i = record["slot"]
            if i != obs[0]["slot"] + offset:
                raise ValueError("Non-contiguous observations")
            row = failure.snapshot(samples[i], models) if record["matched"] else None
            if record["matched"] and row is None:
                raise ValueError("Inconsistent ownership data")
            rows.append(row)
            stable.append(bool(row and record["same_version"]))
        output[name] = dict(first=obs[0]["slot"], models=models, rows=rows,
                            stable=stable, choices=choices)
    return output


def report(data):
    results = []
    for group in ("routes", "replay", "forward"):
        pool = data[group]
        for stable in ([False, True] if group == "replay" else [False]):
            rows = [r if not stable or pool["stable"][i] else None
                    for i, r in enumerate(pool["rows"])]
            for scenario, label in enumerate(("largest", "all-primary"), 1):
                for name, ids in pool["choices"].items():
                    results.append(dict(window="stable" if stable else group, shock=label,
                                        strategy=name, **failure.summarize(rows, ids, scenario)))
    return results


def read_demo():
    # Parse a literal JSON payload. Never execute downloaded JavaScript.
    text = (ROOT / "demo/failure-data.js").read_text("utf8").strip()
    data = json.loads(text.removeprefix("const FAILURE = ").removesuffix(";"))
    if data["schema"] != 1:
        raise ValueError("Unsupported data layout")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "output/v09")
    parser.add_argument("--from-demo", action="store_true",
                        help="Recompute the CSV from the public counts with Python alone.")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.from_demo:
        data = read_demo()
    else:
        from taoshield.storage import atomic_write

        data = build(ROOT / "output/watch72", ROOT / "output/v08/refresh")
        payload = json.dumps(data, separators=(",", ":"), allow_nan=False)
        atomic_write(args.out / "failure-data.js", "const FAILURE = " + payload + ";\n")
    results = report(data)
    summary = args.out / "summary.csv"
    with summary.open("w", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    print(summary.read_text("utf8"))
