"""A Chutes pool is audited as a set of pairs, without predicting live routing."""

from decimal import Decimal
from itertools import combinations

from .models import PoolConfig, Selection
from .policy import quality_check


def full_pool(frame, cfg, entries, source, focus, analyze):
    limit = focus["budget_usd"]
    dynamic = cfg.route != "ordered"
    members = cfg.members
    cache = {}
    selection = Selection(frame_id=frame.frame_id)

    def pair(a, b):
        if (a, b) not in cache:
            small = cfg.model_copy(
                update=dict(
                    primary=a,
                    backup=b,
                    candidates=[],
                    route=None,
                    extra_members=[],
                    budget_usd=Decimal(limit) if limit is not None else None,
                )
            )
            detail = analyze(frame, small, entries, selection, source)
            dep = detail["dependency"]
            reasons = detail["decision"]["reasons"].copy()
            # Dynamic routing has no guaranteed first member. Check both as serving models.
            if dynamic and cfg.policy.mode == "strict":
                reverse = analyze(
                    frame,
                    small.model_copy(update=dict(primary=b, backup=a)),
                    entries,
                    selection,
                    source,
                )
                for reason in reverse["decision"]["reasons"]:
                    if reason["code"] != "shared" and reason not in reasons:
                        reasons.append(reason)
            if cfg.policy.mode == "strict" and limit is None:
                reasons.append(
                    dict(
                        code="evidence",
                        message="原备用价格缺失，请显式设置目录预算",
                        evidence_ref=cfg.backup,
                    )
                )
            code = (
                2
                if any(i["code"] == "evidence" for i in reasons)
                else int(bool(reasons))
            )
            cache[a, b] = dict(
                left=a,
                right=b,
                state=dep["state"],
                concentration=dep["concentration"],
                exit_code=code,
                reasons=reasons,
            )
        return cache[a, b]

    pairs = [pair(a, b) for a, b in combinations(members, 2)]
    failed = [p for p in pairs if p["exit_code"]]
    code = max(p["exit_code"] for p in pairs)
    report = dict(
        model=cfg.model_string,
        members=members,
        strategy=cfg.route,
        pairs=pairs,
        blocked=sum(p["exit_code"] == 1 for p in pairs),
        unknown=sum(p["exit_code"] == 2 for p in pairs),
        change=None,
    )
    if cfg.policy.benchmark == "tickets-v1":
        report["quality"] = []
        for n in members if dynamic else members[1:]:
            scores, flags = quality_check(cfg, frame, entries[n], source)
            report["quality"].append(
                dict(
                    name=n,
                    metrics=scores,
                    issues=flags,
                    exit_code=2 if scores["error"] else int(bool(flags)),
                )
            )
    suggested = None
    if failed and limit is not None:
        # A single replacement can only repair edges that share the same endpoint.
        possible = set.intersection(*({p["left"], p["right"]} for p in failed))
        ranked = [r["name"] for r in focus["candidates"]]
        ranked += sorted(set(cfg.candidates) - set(ranked))
        for i in range(1, len(members)):
            old = members[i]
            if old not in possible:
                continue
            for name in ranked:
                new = members.copy()
                new[i] = name
                if any(pair(x, y)["exit_code"] for x, y in combinations(new, 2)):
                    continue
                # Standard mode additionally requires a candidate to be disjoint
                # from the previous pool, including the member it replaces.
                if cfg.policy.mode == "standard" and any(
                    pair(x, name)["exit_code"] or pair(x, name)["state"] != "distinct"
                    for x in members
                ):
                    continue
                if entries[name]["cost"] is None or Decimal(
                    entries[name]["cost"]
                ) > Decimal(limit):
                    continue
                fixed = PoolConfig.model_validate(
                    dict(
                        cfg.model_dump(),
                        backup=new[1],
                        extra_members=new[2:],
                        candidates=[old, *[c for c in cfg.candidates if c != name]],
                        budget_usd=limit,
                    )
                )
                suggested = fixed.native_config()
                report["change"] = dict(
                    position=i + 1, old=old, new=name, model=fixed.model_string
                )
                break
            if suggested:
                break
    reasons = []
    for p in failed:
        for reason in p["reasons"]:
            if reason not in reasons:
                reasons.append(reason)
    focus["pool"] = report
    focus["focus_decision"] = focus["decision"]
    focus["decision"] = dict(exit_code=code, mode=cfg.policy.mode, reasons=reasons)
    focus["suggestion"] = suggested
