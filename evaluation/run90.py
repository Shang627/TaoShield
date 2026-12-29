"""Opt-in, single-use Chutes evaluation. No prompts or credentials are sent by the web app."""

import argparse
import getpass
import json
import os
import sys
import time
import warnings
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal

import requests
from score import MODELS, ROOT, rows, schedule, score

sys.path.insert(0, str(ROOT.parent))
from taoshield.live import collect
from taoshield.models import PoolConfig
from taoshield.service import prepare
from taoshield.storage import atomic_write

OUT = ROOT.parent / "output" / "live90"
URL = "https://llm.chutes.ai/v1/chat/completions"
INPUT_RESERVE = 1800
MAX_TOKENS = 512
LIMIT = Decimal("0.15")
MAIN = "thinkingmachines/Inkling-2-Mini-TEE"


def now():
    return datetime.now(timezone.utc).isoformat()


def save(path, value):
    atomic_write(path, json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))


def plan():
    jobs = schedule()
    if len(jobs) != 90 or len({(r["id"], r["model"]) for r in jobs}) != 90:
        raise ValueError("计划不完整或有重复项")
    if Counter(j["model"] for j in jobs) != Counter({m: 30 for m in MODELS.values()}):
        raise ValueError("模型数量不符")
    if any(len(j["text"]) > 180 for j in jobs):
        raise ValueError("工单长度超出预期")
    prompt = (ROOT / "prompt.txt").read_text("utf-8").strip()
    if len(prompt) > 600:
        raise ValueError("提示词长度超出预期")
    return dict(
        prompt=prompt,
        jobs=jobs,
        temperature=0,
        max_tokens=MAX_TOKENS,
        json_mode=True,
        thinking=False,
    )


def payload(job, spec):
    return dict(
        model=job["model"],
        max_tokens=spec["max_tokens"],
        temperature=spec["temperature"],
        stream=True,
        stream_options={"include_usage": True},
        response_format={"type": "json_object"},
        chat_template_kwargs={"enable_thinking": False},
        messages=[
            dict(role="system", content=spec["prompt"]),
            dict(role="user", content=job["text"]),
        ],
    )


def prices_and_evidence():
    cfg = PoolConfig(
        primary=MAIN,
        backup=MODELS["original"],
        candidates=[MODELS["cheapest"], MODELS["disjoint"]],
    )
    bundle = prepare(collect(cfg))[0]
    prices = {}
    for name in MODELS.values():
        m = bundle.catalog.models[name]
        if (
            "json_mode" not in (m.caps.supported_features or [])
            or m.caps.confidential_compute is not True
        ):
            raise ValueError("模型能力有变，请复核后再运行")
        if m.pricing.prompt is None or m.pricing.completion is None:
            raise ValueError("公开单价缺失")
        prices[name] = m.pricing.model_dump(mode="json")
    save(OUT / "preflight.json", bundle.model_dump(mode="json"))
    if any("429" in (o.error or "") for o in bundle.frames[0].observations.values()):
        raise ValueError("公开接口限流，已暂停")
    return prices


def estimate(rates, inputs, outputs):
    return (
        Decimal(rates["prompt"]) * inputs + Decimal(rates["completion"]) * outputs
    ) / 1_000_000


def reserve(rates):
    return estimate(rates, INPUT_RESERVE, MAX_TOKENS)


def read_stream(res, start):
    answer = []
    usage = {}
    first = None
    finish = None
    done = False
    for line in res.iter_lines(chunk_size=1):
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            done = True
            break
        event = json.loads(data)
        if event.get("error"):
            break
        if event.get("usage"):
            usage = event["usage"]
        for c in event.get("choices", []):
            text = (c.get("delta") or {}).get("content")
            if text:
                if first is None:
                    first = round((time.perf_counter() - start) * 1000)
                answer.append(text)
            if c.get("finish_reason"):
                finish = c["finish_reason"]
    result = dict(
        text="".join(answer),
        ttft_ms=first,
        finish=finish,
        complete=done,
        status="ok" if done and finish == "stop" else "error",
    )
    for k in ("prompt_tokens", "completion_tokens"):
        if type(usage.get(k)) is int and usage[k] >= 0:
            result[k] = usage[k]
    return result


def invoke(session, key, job, spec, rates):
    row = dict(
        id=job["id"],
        model=job["model"],
        started_at=now(),
        status="error",
        actual_usd=None,
        rates=rates,
        estimated_usd=None,
    )
    start = time.perf_counter()
    try:
        with session.post(
            URL,
            json=payload(job, spec),
            headers={"Authorization": "Bearer " + key},
            timeout=(6, 30),
            stream=True,
            allow_redirects=False,
        ) as res:
            row["http"] = res.status_code
            if res.status_code == 200:
                row.update(read_stream(res, start))
    except requests.Timeout:
        row["status"] = "timeout"
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        row["error"] = "connection_or_stream_error"
    row["elapsed_ms"] = round((time.perf_counter() - start) * 1000)
    if "prompt_tokens" in row and "completion_tokens" in row:
        row["estimated_usd"] = str(
            estimate(rates, row["prompt_tokens"], row["completion_tokens"])
        )
    row["reserved_usd"] = str(max(reserve(rates), Decimal(row["estimated_usd"] or 0)))
    return row


def report(records):
    result = score(records)
    for role, m in MODELS.items():
        group = [r for r in records if r["model"] == m]

        def p95(field):
            values = sorted(r[field] for r in group if r.get(field) is not None)
            return values[(len(values) * 95 + 99) // 100 - 1] if values else None

        costs = [
            Decimal(r["estimated_usd"]) for r in group if r["estimated_usd"] is not None
        ]
        result[role].update(
            p95_first_content_ms=p95("ttft_ms"),
            p95_elapsed_ms=p95("elapsed_ms"),
            usage_reported=len(costs),
            known_list_cost_usd=str(sum(costs)) if costs else None,
        )
    save(OUT / "report.json", result)
    for name in MODELS:
        print(name, result[name]["on_time_correct"], "/ 30")
    print("已保存", OUT / "report.json")


def key_for_run():
    key = os.environ.get("CHUTES_API_KEY", "").strip()
    if not key and os.name == "nt":
        import winreg

        for root, sub in [
            (winreg.HKEY_CURRENT_USER, "Environment"),
            (
                winreg.HKEY_LOCAL_MACHINE,
                r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
            ),
        ]:
            try:
                with winreg.OpenKey(root, sub) as reg:
                    key = winreg.QueryValueEx(reg, "CHUTES_API_KEY")[0].strip()
                    if key:
                        break
            except OSError:
                pass
    if not key and sys.stdin.isatty():
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            key = getpass.getpass(
                "仅在这里输入 Chutes 推理密钥（隐藏输入，回车开始，空白取消）："
            ).strip()
    if not key or not key.isascii() or any(c.isspace() for c in key):
        raise ValueError("未取得有效的 CHUTES_API_KEY，未启动推理")
    return key


def run(live):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "evaluation.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("另一场测试正在运行，请勿重复启动。") from exc
        run_batch(live)


def run_batch(live):
    spec = plan()
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / "results.jsonl"
    manifest = OUT / "plan.json"
    pending = OUT / "inflight.json"
    if manifest.exists() and json.loads(manifest.read_text("utf8")) != spec:
        raise ValueError("计划有变化，请先核对已运行的批次")
    records = rows(target) if target.exists() else []
    jobs = spec["jobs"]
    if [(r["id"], r["model"]) for r in records] != [
        (j["id"], j["model"]) for j in jobs[: len(records)]
    ]:
        raise ValueError("现有记录与任务顺序不一致")
    if len(records) == 90:
        return report(records)
    if pending.exists():
        raise ValueError(
            "上一条请求状态不确定，请先核对 inflight.json 和用量记录，避免重复收费"
        )
    rates = prices_and_evidence()
    left = jobs[len(records) :]
    total = sum(reserve(rates[j["model"]]) for j in left) + sum(
        Decimal(r["reserved_usd"]) for r in records
    )
    print(
        f"已完成 {len(records)}/90。按每次输入 {INPUT_RESERVE}、输出 {MAX_TOKENS} token 预留，全批约 {total:.5f} 美元。"
    )
    if total > LIMIT:
        raise ValueError("按目录单价预留超过 0.15 美元，暂停")
    if not live:
        print("仅预检，未调用推理。")
        return
    key = key_for_run()
    save(manifest, spec)
    with requests.Session() as session:
        session.trust_env = False
        for job in left:
            with pending.open("x", encoding="utf8") as f:
                json.dump(dict(id=job["id"], model=job["model"], started_at=now()), f)
            row = invoke(session, key, job, spec, rates[job["model"]])
            if row.get("http") in (400, 401, 402, 403, 404, 422, 429):
                pending.unlink()
                raise ValueError(
                    f"HTTP {row['http']}，本轮暂停，未自动重试。请核对密钥、额度、参数或限流。"
                )
            with target.open("a", encoding="utf8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                f.flush()
                os.fsync(f.fileno())
            pending.unlink()
            records.append(row)
            print(
                f"{len(records):2}/90  {row['id']} {row['model']} {row['status']} {row['elapsed_ms']} ms",
                flush=True,
            )
            total += Decimal(row["reserved_usd"]) - reserve(row["rates"])
            if len(records) == 90:
                return report(records)
            if total > LIMIT or row.get("prompt_tokens", 0) > INPUT_RESERVE:
                raise ValueError("用量超预期，已暂停")
            if len(records) >= 3 and all(r["status"] != "ok" for r in records[-3:]):
                raise ValueError("连续三次请求异常，已暂停")
            time.sleep(0.4)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live", action="store_true", help="Send billable inference requests"
    )
    try:
        run(parser.parse_args().live)
    except (
        ValueError,
        OSError,
        KeyError,
        requests.RequestException,
        getpass.GetPassWarning,
    ) as e:
        print(
            str(e).splitlines()[0]
            if type(e) is ValueError
            else "服务连接、数据读取或本地输入异常，已暂停。"
        )
        sys.exit(2)
