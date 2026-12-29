"""Release policy for one observed pair. No network, wall clock or deployment writes."""

import json
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from .models import PoolConfig


@lru_cache(maxsize=1)
def trial_data():
    # Read only the packaged, metered trial. Uploaded analyses never supply scores.
    try:
        data = json.loads(
            (Path(__file__).parent / "static/inference.json").read_text("utf8")
        )
        end = datetime.fromisoformat(data["ended"])
        start = datetime.fromisoformat(data["snapshot"]["at"].replace("Z", "+00:00"))
        if end < start or end - start > timedelta(hours=1):
            return None
        models = {m["name"]: m for m in data["models"]}
        if len(models) != 3 or any(
            m["requests"] != 30 or not m["version"] or not m["chute_id"]
            for m in models.values()
        ):
            return None
        return start, end, models
    except (OSError, ValueError, KeyError, TypeError):
        return None


def measured(cfg, frame, entry, source):
    data = trial_data()
    if not data:
        return {"error": "内置工单实测不可用"}
    start, end, models = data
    m = models.get(entry["name"])
    if m is None:
        return {"error": "未参加工单实测"}
    obs = (frame.observations or {}).get(entry["name"])
    at = frame.scheduled_at
    # Only the paired preflight may look at the results at batch completion.
    if source == "trial" and at == start:
        at = end
    if at < end:
        return {"error": "该时点尚无已完成的工单实测"}
    if at - end > timedelta(hours=cfg.policy.max_age_hours):
        return {"error": "工单实测已过期"}
    if not obs or obs.version != m["version"] or entry["chute_id"] != m["chute_id"]:
        return {"error": "模型版本或部署标识与实测不符"}
    if (
        cfg.task.inputs != ["text"]
        or not cfg.task.structured
        or cfg.task.output_min > 512
    ):
        return {"error": "工单实测仅覆盖文本、结构化输出和 512 token 输出上限"}
    return dict(
        error=None,
        end=end.isoformat(),
        version=m["version"],
        passed=m["passed"],
        n=m["requests"],
        p95_ms=m["p95_ms"],
        metered_usd=m["metered_usd"],
        avg_usd=format(Decimal(m["metered_usd"]) / m["requests"], ".9f"),
    )


def common(left, right):
    """Worst common single identity, using the smaller of its two instance shares."""
    x, y = left["counts"], right["counts"]

    def ratio(k):
        return min(Fraction(x[k], left["total"]), Fraction(y[k], right["total"]))

    shared = x.keys() & y.keys()
    key = min(shared, key=lambda k: (-ratio(k), k), default=None)
    value = ratio(key) * 100 if key else Fraction(0)
    return value, dict(
        hotkey=key,
        pct=round(float(value), 4),
        primary=x.get(key, 0),
        backup=y.get(key, 0),
        primary_total=left["total"],
        backup_total=right["total"],
        shared_instances=sum(y[h] for h in shared),
    )


def check_row(row, left, right, cfg, frame, source, limit, timing_ok):
    """Evaluate the installed backup and replacements under the same strict policy."""
    current = row is right
    policy = cfg.policy
    strict = policy.mode == "strict"
    issues = []

    def flag(code, message):
        issues.append(dict(code=code, message=message, evidence_ref=row["name"]))

    caps = row["capabilities"]
    if caps["missing"]:
        flag("evidence", "未声明 " + "、".join(caps["missing"]))
    if caps["failed"]:
        flag("capability", "不满足 " + "、".join(caps["failed"]))
    row["risk"] = None
    if row["error"] or not timing_ok:
        flag("evidence", row["error"] or "采样时间差超过 120 秒")
    else:
        concentration, row["risk"] = common(left, row)
        if concentration == 100:
            flag("shared", "与主模型共用唯一身份")
        elif strict and concentration > policy.max_common_pct:
            flag(
                "shared",
                f"共同集中度 {float(concentration):.4g}% 超过 {policy.max_common_pct}%",
            )
        elif not strict and not current:
            overlap = (left["counts"].keys() | right["counts"].keys()) & row[
                "counts"
            ].keys()
            if overlap:
                flag("shared", f"与原主备共享 {len(overlap)} 个身份")
        if strict and (row["freshness_unknown"] or left["freshness_unknown"]):
            flag("evidence", "响应新鲜度未知")
    if strict or not current:
        if row["cost"] is None or limit is None:
            flag("evidence", "单价或预算依据缺失")
        elif Decimal(row["cost"]) > limit:
            flag("budget", f"目录估价超支 {Decimal(row['cost']) - limit:f} 美元/次")
    metric = row["trial"] = measured(cfg, frame, row, source)
    if policy.benchmark == "tickets-v1":
        if metric["error"]:
            flag("evidence", metric["error"])
        else:
            if 100 * metric["passed"] < policy.min_pass_pct * metric["n"]:
                flag(
                    "quality",
                    f"按时正确 {metric['passed']}/{metric['n']}，低于 {policy.min_pass_pct}%",
                )
            if metric["p95_ms"] > policy.max_p95_ms:
                flag(
                    "latency", f"P95 {metric['p95_ms']} ms 超过 {policy.max_p95_ms} ms"
                )
            if (
                policy.max_avg_usd is not None
                and Decimal(metric["metered_usd"]) > policy.max_avg_usd * metric["n"]
            ):
                flag("cost", f"实测平均费用超过 {policy.max_avg_usd:f} 美元/次")
    row["issues"] = issues
    row["exit_code"] = (
        2 if any(i["code"] == "evidence" for i in issues) else int(bool(issues))
    )


def alternatives(right, candidates, hotkey):
    # Price baseline deliberately ignores release constraints. Keep rejected rows visible.
    comparable = [
        r
        for r in candidates
        if r["risk"] is not None
        and r["cost"] is not None
        and r["capabilities"]["state"] == "pass"
    ]

    def cheap(r):
        return Decimal(r["cost"]), r["name"]

    def low(r):
        return r["risk"]["pct"], r["exit_code"], -len(r["counts"]), cheap(r)

    def point(r):
        if r is None:
            return None
        gone = int(hotkey in r["counts"])
        return dict(
            name=r["name"],
            remaining=r["total"] - r["counts"].get(hotkey, 0),
            identities_left=len(r["counts"]) - gone,
        )

    return dict(
        hotkey=hotkey,
        current=point(right),
        cheapest=point(min(comparable, key=cheap, default=None)),
        low_common=point(min(comparable, key=low, default=None)),
    )


def replacement(cfg, row, limit):
    # Carry forward the ORIGINAL cap even if it was originally implicit.
    return PoolConfig.model_validate(
        dict(
            cfg.model_dump(),
            backup=row["name"],
            candidates=[cfg.backup, *[n for n in cfg.candidates if n != row["name"]]],
            budget_usd=limit,
        )
    ).model_dump(mode="json")
