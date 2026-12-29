"""Pure analysis. Never consult the clock or an earlier frame to fill missing evidence."""

from collections import Counter
from decimal import Decimal, localcontext

from .models import Bundle, PoolConfig, Selection
from .policy import alternatives, check_row, replacement
from .poolgate import full_pool


def ownership(obs):
    if not obs:
        return {}, "没有采集记录", False
    if obs.error:
        return {}, obs.error.removeprefix("ValueError "), False
    fresh_unknown = False
    for label, meta in (("实例", obs.details), ("矿工", obs.means)):
        if not meta or meta.status != 200:
            return (
                {},
                label + (f"接口 HTTP {meta.status}" if meta else "响应缺失"),
                False,
            )
        if (meta.age or 0) >= 300 or (
            meta.date and abs((meta.date - meta.at).total_seconds()) >= 300
        ):
            return {}, label + "响应过期", False
        fresh_unknown |= meta.date is None and meta.age is None
    if not obs.active:
        return {}, "没有可见的活跃且已验证实例", fresh_unknown
    counts = Counter()
    for instance in set(obs.active):
        owners = set(obs.owners.get(instance, []))
        if len(owners) != 1:
            return {}, "实例归属冲突" if owners else "实例归属不完整", fresh_unknown
        counts[next(iter(owners))] += 1
    return dict(sorted(counts.items())), None, fresh_unknown


def classify(left, right):
    if not left or not right:
        return "unknown"
    if left == right:
        return "single" if len(left) == 1 else "same"
    return "partial" if left & right else "distinct"


def capabilities(caps, task):
    missing, failed = [], []

    def require(value, test, label):
        if value is None:
            missing.append(label)
        elif not test(value):
            failed.append(label)

    for direction, values, declared in [
        ("输入", task.inputs, caps.input_modalities),
        ("输出", task.outputs, caps.output_modalities),
    ]:
        for item in values:
            require(declared, lambda items: item in items, item + " " + direction)
    if task.structured:
        require(
            caps.supported_features, lambda v: "structured_outputs" in v, "结构化输出"
        )
    if task.confidential:
        require(caps.confidential_compute, bool, "机密计算")
    require(caps.context_length, lambda v: v >= task.context_min, "上下文长度")
    require(caps.max_output_length, lambda v: v >= task.output_min, "最大输出长度")
    return dict(
        state="unknown" if missing else "fail" if failed else "pass",
        missing=missing,
        failed=failed,
    )


def price(entry, usage):
    r = entry.pricing
    if r.prompt is None or r.completion is None:
        return None
    with localcontext() as ctx:
        ctx.prec = 48
        cost = (usage.input * r.prompt + usage.output * r.completion) / 1_000_000
        return format(cost.normalize(), "f")


def index(catalog, cfg):
    if not set(cfg.names) <= catalog.models.keys():
        raise ValueError("所选模型不在证据目录中")
    ids = [catalog.models[n].chute_id for n in cfg.names]
    if len(set(ids)) != len(ids):
        raise ValueError("多个模型指向同一 chute_id，请重新选择")
    return {
        name: dict(
            name=name,
            chute_id=str(catalog.models[name].chute_id),
            cost=price(catalog.models[name], cfg.usage),
            capabilities=capabilities(catalog.models[name].caps, cfg.task),
        )
        for name in cfg.names
    }


def analyze(frame, cfg: PoolConfig, entries, selection: Selection, source="sample"):
    obs = frame.observations or {}

    def describe(name):
        counts, reason, uncertain = ownership(obs.get(name))
        if name not in frame.targets:
            reason = "本时点未安排采集"
        if frame.observations is None:
            reason = "整轮缺测"
        return dict(
            **entries[name],
            counts=counts,
            total=sum(counts.values()) if counts else None,
            error=reason,
            freshness_unknown=uncertain,
        )

    def apart(a, b):
        return abs((obs[a].started_at - obs[b].started_at).total_seconds()) > 120

    a, b = cfg.primary, cfg.backup
    left, right = describe(a), describe(b)
    x, y = set(left["counts"]), set(right["counts"])
    kind = classify(x, y)
    reason = left["error"] or right["error"]
    if x and y and apart(a, b):
        kind, reason = "unknown", "两侧采集起点相差超过 120 秒"
    valid = kind != "unknown"
    limit = cfg.budget_usd
    if limit is None and right["cost"] is not None:
        limit = Decimal(right["cost"])
    accepted, rejected = [], []
    strict = cfg.policy.mode == "strict"
    if valid:
        check_row(right, left, right, cfg, frame, source, limit, True)
        for name in sorted(cfg.candidates):
            row = describe(name)
            timing_ok = not row["error"] and not apart(a, name) and not apart(b, name)
            check_row(row, left, right, cfg, frame, source, limit, timing_ok)
            (rejected if row["issues"] else accepted).append(row)
    default = None
    if valid:
        default = right["risk"]["hotkey"] or min(
            x, key=lambda h: (-left["counts"][h], h)
        )
    h, chosen = selection.hotkey, selection.candidate
    notes = []
    if h and (not valid or h not in x | y):
        notes.append("该身份在当前时点不可模拟，已取消预览")
        h = chosen = None

    def ordering(row):
        baseline = (-len(row["counts"]), Decimal(row["cost"]), row["name"])
        if not strict:
            return baseline
        quality = ()
        if cfg.policy.benchmark == "tickets-v1":
            m = row["trial"]
            quality = (-m["passed"], m["p95_ms"], Decimal(m["metered_usd"]))
        return (row["risk"]["pct"], *quality, *baseline)

    accepted.sort(key=ordering)
    if chosen and (not h or not any(r["name"] == chosen for r in accepted)):
        notes.append("所选候选在此时点不再符合条件，已清除候选预览")
        chosen = None
    sim = None
    if h:
        sim = dict(
            hotkey=h,
            candidate=chosen,
            rows=[
                dict(
                    name=r["name"],
                    total=r["total"],
                    remaining=r["total"] - r["counts"].get(h, 0),
                )
                for r in [left, right, *accepted]
                if r["name"] in (a, b, chosen)
            ],
        )
    primary_caps = left["capabilities"]
    reasons = list(right.get("issues", []))
    if not valid:
        reasons.append(
            dict(code="evidence", message=reason or "主备映射不完整", evidence_ref=b)
        )
    if primary_caps["state"] != "pass":
        missing = primary_caps["state"] == "unknown"
        reasons.append(
            dict(
                code="evidence" if missing else "capability",
                message="主模型任务能力未确认" if missing else "主模型任务能力不匹配",
                evidence_ref=a,
            )
        )
    code = 2 if any(i["code"] == "evidence" for i in reasons) else int(bool(reasons))
    comparison = (
        alternatives(right, accepted + rejected, h or default) if valid else None
    )
    suggestion = None
    if code and accepted and primary_caps["state"] == "pass":
        suggestion = replacement(cfg, accepted[0], limit)
    return dict(
        dependency=dict(
            state=kind,
            shared=sorted(x & y) if valid else [],
            default_hotkey=default,
            concentration=right.get("risk"),
            error=reason,
        ),
        primary=left,
        backup=right,
        candidates=accepted,
        rejected=rejected,
        budget_usd=format(limit, "f") if limit is not None else None,
        decision=dict(exit_code=code, mode=cfg.policy.mode, reasons=reasons),
        comparison=comparison,
        suggestion=suggestion,
        simulation=sim,
        notes=notes,
    )


def timeline(bundle: Bundle):
    cfg = bundle.config
    entries = index(bundle.catalog, cfg)
    series = []
    for f in sorted(bundle.frames, key=lambda f: f.scheduled_at):
        if not {cfg.primary, cfg.backup} <= set(f.targets):
            continue
        analysis = analyze(
            f, cfg, entries, Selection(frame_id=f.frame_id), bundle.source
        )
        state = "missing" if f.observations is None else analysis["dependency"]["state"]
        series.append(
            dict(
                frame_id=f.frame_id,
                time=f.scheduled_at.isoformat(),
                state=state,
                count=None
                if state in ("missing", "unknown")
                else len(analysis["candidates"]),
            )
        )
    if not series:
        raise ValueError("该组合没有共同的计划时点")
    return series


def summary(series):
    """A gap or an indeterminate frame terminates the current sequence."""
    valid = shared = streak = longest = 0
    for item in series:
        state = item["state"]
        if state not in ("missing", "unknown"):
            valid += 1
        if state in ("single", "same", "partial"):
            shared += 1
        streak = streak + 1 if state == "single" else 0
        longest = max(longest, streak)
    return dict(
        planned=len(series),
        valid=valid,
        shared=shared,
        longest_single=longest,
        coverage=round(100 * valid / len(series), 1) if series else None,
        shared_percent=round(100 * shared / valid, 1) if valid else None,
    )


def run(bundle: Bundle, selection: Selection):
    cfg = bundle.config
    f = next((f for f in bundle.frames if f.frame_id == selection.frame_id), None)
    if not f or not {cfg.primary, cfg.backup} <= set(f.targets):
        raise ValueError("所选时点不属于当前模型对")
    entries = index(bundle.catalog, cfg)
    result = analyze(f, cfg, entries, selection, bundle.source)
    if cfg.route:
        full_pool(f, cfg, entries, bundle.source, result, analyze)
    if bundle.catalog.unavailable_candidates:
        result["notes"].append(
            "实时目录未收录以下池外候选，已跳过："
            + "、".join(bundle.catalog.unavailable_candidates)
        )
    sim = result["simulation"] or {}
    actual = Selection(
        frame_id=f.frame_id, hotkey=sim.get("hotkey"), candidate=sim.get("candidate")
    )
    notes = result.pop("notes")
    return bundle.model_copy(
        update={
            "analysis": result,
            "selection": actual,
            "rules_version": "3.0" if cfg.route else "2.0",
        }
    ), notes
