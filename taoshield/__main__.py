import argparse
import json
import sys
from pathlib import Path

from .models import PoolConfig, Selection
from .domain import run, summary
from .service import prepare
from .storage import TRIAL, atomic_write, load


def main(argv=None):
    from . import advisor, lab, monitor, study

    parser = argparse.ArgumentParser(prog="taoshield")
    sub = parser.add_subparsers(dest="cmd", required=True)
    lab.arguments(sub)
    advisor.arguments(sub.add_parser("advisor", help="Rank fallbacks and backtest four strategies locally"))
    study.arguments(sub.add_parser("study", help="Build or follow a local 72-hour SN64 study"))
    monitor.arguments(
        sub.add_parser("monitor", help="Watch a Chutes pool or Subnet Router fallback")
    )
    server = sub.add_parser("serve")
    server.add_argument("--port", type=int, default=8765)
    replay = sub.add_parser("replay")
    replay.add_argument("bundle", type=Path)
    check = sub.add_parser("check")
    inputs = check.add_mutually_exclusive_group()
    inputs.add_argument("--config", type=Path)
    inputs.add_argument(
        "--pool", help="Chutes model 字段，逗号分隔，可带 :latency / :throughput"
    )
    check.add_argument(
        "--alternative",
        action="append",
        default=[],
        help="为 --pool 添加池外候选，可重复",
    )
    check.add_argument(
        "--strict", action="store_true", help="为 --pool 启用零重合严格策略"
    )
    sources = check.add_mutually_exclusive_group()
    sources.add_argument("--snapshot", type=Path)
    sources.add_argument("--live", action="store_true")
    sources.add_argument("--trial", action="store_true", help="离线复盘 90 次推理批次")
    check.add_argument(
        "--suggest", type=Path, help="存在合格替代时写出新配置，不覆盖已有文件"
    )
    for command in (check, replay):
        command.add_argument("--frame")
        command.add_argument("--export", type=Path)
        command.add_argument("--simulate", action="store_true")
        command.add_argument("--hotkey")
        command.add_argument("--candidate")
    args = parser.parse_args(argv)
    if args.cmd == "serve":
        import uvicorn

        uvicorn.run(
            "taoshield.api:app", host="127.0.0.1", port=args.port, access_log=False
        )
        return 0
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.cmd == "advisor":
        return advisor.main(args)
    if args.cmd == "monitor":
        return monitor.main(args)
    if args.cmd == "study":
        return study.main(args)
    try:
        if args.cmd in ("week", "drill", "pilot"):
            return lab.main(args)
        cfg = None
        if args.cmd == "replay":
            raw = load(args.bundle)
        else:
            if args.config:
                cfg = PoolConfig.model_validate_json(args.config.read_bytes())
            if args.pool is not None:
                cfg = PoolConfig.model_validate(
                    dict(
                        model=args.pool,
                        candidates=args.alternative,
                        policy={"mode": "strict" if args.strict else "standard"},
                    )
                )
            elif args.strict or args.alternative:
                raise ValueError(
                    "--strict 和 --alternative 仅用于 --pool，配置文件请填写 policy 和 candidates"
                )
            if args.live:
                from .live import collect

                if not cfg:
                    raise ValueError("--live 需要 --config 或 --pool")
                raw = collect(cfg)
            else:
                raw = (
                    load(TRIAL)
                    if args.trial
                    else load(args.snapshot)
                    if args.snapshot
                    else load()
                )
        bundle, series, diffs, notes = prepare(raw, cfg, args.frame)
        if args.simulate or args.hotkey or args.candidate:
            h = args.hotkey or bundle.analysis["dependency"]["default_hotkey"]
            if not h:
                raise ValueError("数据不足，无法模拟")
            bundle, notes = run(
                bundle,
                Selection(
                    frame_id=bundle.selection.frame_id,
                    hotkey=h,
                    candidate=args.candidate,
                ),
            )
            if notes:
                raise ValueError(notes[0])
        if (
            getattr(args, "suggest", None)
            and not diffs
            and bundle.analysis["suggestion"]
        ):
            if args.suggest.exists() or (
                args.export and args.export.resolve() == args.suggest.resolve()
            ):
                raise ValueError("建议配置需要独立的新路径")
            atomic_write(
                args.suggest,
                json.dumps(bundle.analysis["suggestion"], ensure_ascii=False, indent=2),
            )
        if args.export:
            if args.export.exists():
                raise ValueError("导出文件已存在，请指定新路径")
            atomic_write(args.export, bundle.model_dump_json())
        result = dict(
            model=bundle.config.model_string if bundle.config.route else None,
            selection=bundle.selection.model_dump(),
            analysis=bundle.analysis,
            differences=diffs,
            notes=notes,
            timeline=series,
            timeline_members=bundle.config.members[:2],
            rules_version=bundle.rules_version,
            summary=summary(series),
            source=bundle.source,
        )
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        return 2 if diffs else bundle.analysis["decision"]["exit_code"]
    except (OSError, ValueError) as exc:
        print(
            json.dumps(
                {"error": str(exc).splitlines()[0], "exit_code": 2}, ensure_ascii=False
            )
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
