"""Prepare immutable, de-identified UI observations. Never expose local output directories."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from taoshield.domain import ownership, price, capabilities
from taoshield.models import Observation, Usage, Task, Entry
from taoshield.quality import fixtures, verdict
from taoshield.storage import load


def read(path):
    return json.loads((ROOT / path).read_bytes())


def view(obs, models, names):
    out = {}
    for name in names:
        o = obs.get(name)
        m = models.get(name)
        data, err, uncertain = ownership(o)
        reason = None
        if err or uncertain or not m:
            reason = (
                "No active, verified instances"
                if o and not o.error and not o.active
                else "Incomplete or stale miner evidence"
            )
        out[name] = dict(
            counts=data if not reason else {},
            error=reason,
            time=o.started_at.timestamp() if o else None,
            usd=price(m, Usage()) if m else None,
            capability=capabilities(m.caps, Task())["state"] if m else "unknown",
            version=o.version if o else None,
            deployment=str(m.chute_id) if m else None,
        )
    return out


def main():
    data = {}
    b = load()
    names = list(b.catalog.models)
    a, q, d, g = [
        next(n for n in names if t in n)
        for t in ("Inkling", "Qwen3.5-27", "GLM-5.3-Flash", "gemma-4-26B")
    ]
    data["names"] = [a, q, d, g]
    for label, stage in (("pr", "before"), ("fixed", "after")):
        x = load(ROOT / f"output/pr1/{stage}/artifact/evidence.json")
        f = x.frames[0]
        data[label] = dict(
            utc=f.scheduled_at.isoformat(),
            models=view(f.observations, x.catalog.models, [a, q, d, g]),
        )
    s = read("output/watch72/samples/000.json")
    if set(names) != set(s["observations"]):
        raise ValueError("Incomplete catalogue")
    observed = {n: Observation.model_validate(o) for n, o in s["observations"].items()}
    models = {
        n: Entry(chute_id=m["id"], pricing=m["pricing"], caps=b.catalog.models[n].caps)
        for n, m in s["catalog"].items()
    }
    fresh = view(observed, models, names)
    for v in fresh.values():
        # No capability records were collected in the campaign.
        v.pop("capability")
    data["watch"] = dict(
        utc=s["started"],
        models=fresh,
        valid=s["valid"],
        unknown=190 - s["valid"],
        shared=s["shared"],
    )
    data["history"] = []
    for f in b.frames:
        if len(f.targets) != 20:
            continue
        data["history"].append(
            dict(
                utc=f.scheduled_at.isoformat(),
                models=view(f.observations or {}, b.catalog.models, [a, q, d, g]),
            )
        )
    original = read("taoshield/static/inference.json")
    supp = read("taoshield/data/inkling.json")
    extra = {r["id"]: r for r in supp["records"]}
    data["metrics"] = {}
    data["cases"] = []
    for n, m in fixtures()[2].items():
        data["metrics"][n] = {
            k: m[k]
            for k in (
                "passed",
                "requests",
                "metered_usd",
                "p95_ms",
                "version",
                "chute_id",
                "ended",
            )
        }
    for case in original["cases"]:
        r = {original["models"][o["index"]]["name"]: o for o in case["results"]}
        r[a] = extra[case["id"]]
        results = {
            n: dict(
                result=verdict(o, case["expected"]),
                ms=o["elapsed_ms"],
                answer=o["text"],
            )
            for n, o in r.items()
        }
        data["cases"].append(
            dict(
                id=case["id"],
                ticket=case["text"],
                expected=case["expected"],
                results=results,
            )
        )
    live = read("output/v04-cloud/report.json")
    assert live["exit_code"] == 0 and live["prompt_verified"]
    data["qualityAt"] = live["observed_at"]
    assert len(data["history"]) == 25
    assert sum(o["requests"] for o in data["metrics"].values()) == 120
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    keys = sorted(
        {
            hotkey
            for x in [data["pr"], data["fixed"], data["watch"], *data["history"]]
            for m in x["models"].values()
            for hotkey in m["counts"]
        }
    )
    for i, key in enumerate(keys, 1):
        text = text.replace('"' + key + '"', f'"Miner {i:02}"')
    (ROOT / "demo").mkdir(exist_ok=True)
    (ROOT / "demo/records.js").write_text(
        "const RECORDS=" + text + ";\n", encoding="utf8"
    )
    print("Built", len(text), "characters", len(keys), "miner labels")


if __name__ == "__main__":
    main()
