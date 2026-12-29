"""One optional 30-ticket run. No API key is saved or passed on the command line."""

import json
import os
import sys
import time
from decimal import Decimal
from queue import Queue
from threading import Thread

import requests
import run90
from score import ROOT, rows

from taoshield.live import collect
from taoshield.models import PoolConfig

OUT = ROOT.parent / "output" / "inkling-v04"
LIMIT = Decimal("0.01")
NAME = run90.MAIN


def preflight():
    base = PoolConfig.model_validate_json((ROOT.parent / "chutes.json").read_bytes())
    if base.primary != NAME:
        raise ValueError("Unexpected pool")
    raw = collect(base.model_copy(update={"candidates": []}))
    obs = raw.frames[0].observations[NAME]
    model = raw.catalog.models[NAME]
    if (
        obs.error
        or not obs.version
        or not obs.active
        or "json_mode" not in (model.caps.supported_features or [])
        or not model.caps.confidential_compute
    ):
        raise ValueError("Missing model evidence")
    rates = model.pricing.model_dump(mode="json")
    if None in rates.values() or run90.reserve(rates) * 30 > LIMIT:
        raise ValueError("Price unavailable or over budget")
    return raw, rates


def execute(key, log):
    OUT.mkdir(exist_ok=True, parents=True)
    marker = OUT / "started.json"
    if marker.exists():
        raise ValueError("Batch already started. Check the local results first.")
    spec = run90.plan()
    jobs = [dict(t, model=NAME) for t in rows(ROOT / "tasks.jsonl")]
    if len(jobs) != 30 or len({j["id"] for j in jobs}) != 30:
        raise ValueError("Expected 30 unique tickets")
    raw, rates = preflight()
    # Exclusive creation prevents two windows from sending duplicate requests.
    with marker.open("x", encoding="utf8") as f:
        json.dump({"started": run90.now(), "budget": str(LIMIT), "model": NAME}, f)
    run90.save(OUT / "preflight.json", raw.model_dump(mode="json"))
    spent = Decimal(0)
    failures = 0
    with (
        requests.Session() as session,
        (OUT / "results.jsonl").open("x", encoding="utf8") as f,
    ):
        session.trust_env = False
        for i, job in enumerate(jobs, 1):
            if spent + run90.reserve(rates) > LIMIT:
                raise ValueError("Budget exhausted")
            row = run90.invoke(session, key, job, spec, rates)
            if row.get("http") in (400, 401, 402, 403, 404, 422, 429):
                if i == 1 and row["http"] in (401, 403):
                    # Explicit authentication rejection, no inference completed.
                    f.close()
                    (OUT / "results.jsonl").unlink()
                    marker.unlink()
                raise ValueError(f"Chutes HTTP {row['http']}. No automatic retry.")
            if key in row.get("text", ""):
                raise ValueError("Unexpected response")
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
            spent += Decimal(row["reserved_usd"])
            failures = 0 if row["status"] == "ok" else failures + 1
            log(f"Inkling  {i} / 30    {row['status']}    {row['elapsed_ms']} ms")
            if (
                failures >= 3
                or row.get("prompt_tokens", 0) > run90.INPUT_RESERVE
                or spent > LIMIT
            ):
                raise ValueError("Stopped after errors or unexpected usage")
            if i != 30:
                time.sleep(0.4)
    run90.save(
        OUT / "completed.json", {"ended": run90.now(), "reserved_usd": str(spent)}
    )
    after, _ = preflight()
    run90.save(OUT / "postflight.json", after.model_dump(mode="json"))
    if (
        after.frames[0].observations[NAME].version
        != raw.frames[0].observations[NAME].version
        or after.catalog.models[NAME].chute_id != raw.catalog.models[NAME].chute_id
    ):
        raise ValueError("Deployment changed during evaluation")


def window():
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("TaoShield v0.4 · Inkling")
    root.geometry("550x290")
    root.attributes("-topmost", True)
    root.after(2000, lambda: root.attributes("-topmost", False))
    frame = ttk.Frame(root, padding=22)
    frame.pack(fill="both", expand=True)
    ttk.Label(
        frame, text="Chutes · Inkling 补测", font=("Microsoft YaHei", 15, "bold")
    ).pack(anchor="w")
    ttk.Label(
        frame,
        text="30 条模拟工单  ·  预算 USD 0.01  ·  不自动重试\n请输入 Chutes API Key。只在本进程中使用，关闭后请在 Chutes 管理密钥。",
    ).pack(anchor="w", pady=10)
    entry = ttk.Entry(frame, show="*", exportselection=False)
    entry.pack(fill="x", ipady=4)
    entry.focus_force()
    status = tk.StringVar(value="等待本机输入，不要把密钥发送到聊天中。")
    q = Queue()

    def worker(key):
        try:
            execute(key, lambda s: q.put((False, s)))
            q.put((True, "30 / 30 已完成，可关闭此窗口。"))
        except Exception as exc:
            msg = (
                str(exc)
                if type(exc) is ValueError and str(exc).startswith("Chutes HTTP")
                else type(exc).__name__
            )
            q.put((True, "任务已暂停，请告诉助手。" + msg))

    def start():
        key = entry.get().strip()
        entry.delete(0, "end")
        if not key or not key.isascii() or any(c.isspace() for c in key):
            status.set("请检查密钥格式。")
            return
        entry.configure(state="disabled")
        submit.configure(state="disabled")
        status.set("正在核验价格和部署版本…")
        Thread(target=worker, args=(key,), daemon=True).start()

    submit = ttk.Button(frame, text="开始 30 次补测", command=start)
    submit.pack(fill="x", pady=12, ipady=3)
    ttk.Label(frame, textvariable=status, wraplength=490).pack(anchor="w")

    def poll():
        while not q.empty():
            done, msg = q.get()
            status.set(msg)
            if done:
                submit.configure(text="关闭", command=root.destroy, state="normal")
        root.after(300, poll)

    poll()
    root.mainloop()


if __name__ == "__main__":
    if sys.argv[1:] == ["--window"]:
        window()
    else:
        print("Dry run. Use --window for an opt-in local run. No inference sent.")
