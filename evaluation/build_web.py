"""Build one read-only web fixture from the completed, metered Chutes batch."""

import json
from datetime import datetime, timedelta
from statistics import median

from score import DEADLINE_MS, MODELS, ROOT, rows, schedule, score, verdict

SOURCE = ROOT.parent / "output" / "live90"
TARGET = ROOT.parent / "taoshield" / "static" / "inference.json"
TRIAL = ROOT.parent / "taoshield" / "data" / "trial.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def build(source=SOURCE):
    records = rows(source / "results.jsonl")
    plan = read(source / "plan.json")
    bill = read(source / "metered.json")
    snapshot = read(source / "preflight.json")
    analysis = snapshot["analysis"]
    answers = read(ROOT / "answers.json")
    report = score(records)
    require(plan["jobs"] == schedule(), "工单或顺序与实测计划不一致")
    require(
        plan["prompt"] == (ROOT / "prompt.txt").read_text("utf8").strip(),
        "提示词已变更",
    )
    require(bill["requests"] == len(records) == 90, "计费请求数不符")
    require(set(bill["by_model"]) == set(MODELS.values()), "计费模型不符")
    for field in ("prompt_tokens", "completion_tokens", "cached_input"):
        require(sum(m[field] for m in bill["by_model"].values()) == bill[field], field)
    primary = analysis["primary"]
    peers = {
        r["name"]: r
        for r in [analysis["backup"], *analysis["candidates"], *analysis["rejected"]]
    }
    cases = {
        t["id"]: dict(id=t["id"], text=t["text"], expected=answers[t["id"]], results=[])
        for t in rows(ROOT / "tasks.jsonl")
    }
    fields = (
        "started_at",
        "text",
        "elapsed_ms",
        "ttft_ms",
        "prompt_tokens",
        "completion_tokens",
        "finish",
        "http",
        "status",
        "complete",
    )
    for task, record in zip(plan["jobs"], records, strict=True):
        key = record["id"]
        require((task["id"], task["model"]) == (key, record["model"]), "请求顺序不一致")
        cases[key]["results"].append(
            dict(
                index=list(MODELS.values()).index(record["model"]),
                verdict=verdict(record, answers[key]),
                **{k: record.get(k) for k in fields},
            )
        )
    models = []
    for role, name in MODELS.items():
        group = [r for r in records if r["model"] == name]
        charges = bill["by_model"][name]
        require(len(group) == charges["requests"] == 30, name)
        for field in ("prompt_tokens", "completion_tokens"):
            require(sum(r[field] for r in group) == charges[field], name + " " + field)
        row = peers[name]
        require(not row["error"] and not primary["error"], "身份快照不完整")
        shared = sum(n for h, n in row["counts"].items() if h in primary["counts"])
        times = sorted(r["elapsed_ms"] for r in group)
        models.append(
            dict(
                role=role,
                name=name,
                version=snapshot["frames"][0]["observations"][name]["version"],
                chute_id=snapshot["catalog"]["models"][name]["chute_id"],
                passed=report[role]["on_time_correct"],
                median_ms=median(times),
                p95_ms=times[(95 * len(times) - 1) // 100],
                shared=shared,
                total=row["total"],
                scenario_usd=row["cost"],
                **{
                    k: charges[k]
                    for k in (
                        "metered_usd",
                        "prompt_tokens",
                        "completion_tokens",
                        "cached_input",
                        "requests",
                    )
                },
            )
        )
    for case in cases.values():
        case["results"].sort(key=lambda r: r["index"])
    end = datetime.fromisoformat(records[-1]["started_at"]) + timedelta(
        milliseconds=records[-1]["elapsed_ms"]
    )
    return dict(
        started=records[0]["started_at"],
        ended=end.isoformat(),
        deadline_ms=DEADLINE_MS,
        metered_usd=bill["metered_usd"],
        requests=len(records),
        snapshot=dict(
            at=snapshot["frames"][0]["scheduled_at"],
            primary=primary["name"],
            usage=snapshot["config"]["usage"],
            budget_usd=analysis["budget_usd"],
        ),
        settings={
            k: plan[k]
            for k in ("prompt", "max_tokens", "temperature", "json_mode", "thinking")
        },
        models=models,
        cases=list(cases.values()),
    )


if __name__ == "__main__":
    data = build()
    snapshot = read(SOURCE / "preflight.json")
    snapshot.update(source="trial", rules_version="2.0", analysis=None)
    snapshot["config"].update(
        budget_usd=data["snapshot"]["budget_usd"],
        policy=dict(mode="strict", benchmark="tickets-v1", max_avg_usd="0.0006"),
    )
    TRIAL.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf8"
    )
    TARGET.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf8"
    )
