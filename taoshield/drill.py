"""Controlled Inkling timeout -> GLM ticket replay. Only loopback connections."""

from collections import Counter
from decimal import Decimal, InvalidOperation
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from threading import Event, Thread
import time

from . import quality, tickets

BACKUP = "dealignai/GLM-5.3-Flash-UNCENSORED-TEE"
PRIMARY_USD = Decimal("0.000108")
BACKUP_USD = Decimal("0.00118")


def cases(refresh):
    src = tickets.read(Path(__file__).parent / "static/inference.json")
    if refresh:
        _, scores, _ = tickets.rescore(refresh)
        if BACKUP not in scores:
            raise ValueError("No verified GLM batch")
        model = scores[BACKUP]
        records = [
            json.loads(line)
            for line in (refresh / "results.jsonl").read_bytes().splitlines()
        ]
        indexed = {r["id"]: r for r in records if r["model"] == BACKUP}
    else:
        quality.fixtures()
        idx = next(i for i, m in enumerate(src["models"]) if m["name"] == BACKUP)
        model = src["models"][idx]
        indexed = {
            c["id"]: next(r for r in c["results"] if r["index"] == idx)
            for c in src["cases"]
        }
    return model, [(c, indexed[c["id"]]) for c in src["cases"]]


def endpoint(pairs, release):
    records = {c["id"]: (c["text"], r) for c, r in pairs}

    class Fixture(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            try:
                n = int(self.headers["Content-Length"])
                if not 0 < n <= 16384:
                    raise ValueError
                job = json.loads(self.rfile.read(n))
                prompt, record = records[job["id"]]
                if job["text"] != prompt or self.path not in ("/primary", "/fallback"):
                    raise ValueError
            except (ValueError, TypeError, KeyError):
                self.send_error(400)
                return
            if self.path == "/primary":
                # Confirm the request arrived before withholding its response body.
                self.send_response(200)
                self.send_header("Content-Length", "1")
                self.end_headers()
                release.wait(6)
                return
            body = json.dumps(
                {k: record.get(k) for k in ("text", "elapsed_ms", "status")}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Fixture


def post(port, route, body, seconds):
    conn = HTTPConnection("127.0.0.1", port, timeout=seconds)
    try:
        conn.request("POST", route, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Invalid loopback response")
        return json.loads(response.read())
    finally:
        conn.close()


def attempt(case, port, deadline, timeout, budget):
    started = time.perf_counter()

    def elapsed():
        return (time.perf_counter() - started) * 1000

    trace = dict(
        id=case["id"],
        primary="skipped",
        fallback=False,
        estimated_usd="0",
        schema_ok=None,
        correct=None,
        within_sla=None,
        projected_ms=None,
    )

    def done(state):
        return dict(**trace, outcome=state, local_ms=round(elapsed(), 2))

    if budget < PRIMARY_USD:
        return done("primary_budget")
    body = json.dumps(dict(id=case["id"], text=case["text"])).encode()
    trace["estimated_usd"] = str(PRIMARY_USD)
    try:
        post(port, "/primary", body, min(timeout, deadline) / 1000)
        raise ValueError("Injected timeout did not fire")
    except TimeoutError:
        trace["primary"] = "timeout"
    if elapsed() >= deadline:
        return done("deadline")
    if budget < PRIMARY_USD + BACKUP_USD:
        return done("fallback_budget")
    trace.update(fallback=True, estimated_usd=str(PRIMARY_USD + BACKUP_USD))
    try:
        response = post(
            port, "/fallback", body, max(0.001, (deadline - elapsed()) / 1000)
        )
    except (HTTPException, OSError):
        return done("fallback_transport")
    verdict = quality.verdict(response, case["expected"])
    projected = elapsed() + response["elapsed_ms"]
    trace.update(
        schema_ok=verdict in ("pass", "late", "wrong"),
        correct=verdict in ("pass", "late"),
        within_sla=projected <= deadline,
        projected_ms=round(projected, 2),
        recorded_ms=response["elapsed_ms"],
        verdict=verdict,
    )
    return done(
        ("recovered" if projected <= deadline else "deadline")
        if trace["correct"]
        else verdict
    )


def replay(refresh, deadline, timeout, budget):
    try:
        cap = Decimal(budget)
    except InvalidOperation as exc:
        raise ValueError("Invalid budget") from exc
    if (
        not cap.is_finite()
        or cap < 0
        or not 1 <= timeout <= 2000
        or not 1 <= deadline <= quality.DEADLINE
    ):
        raise ValueError(
            "Expected nonnegative budget, timeout 1..2000ms and SLA 1..10000ms"
        )
    model, pairs = cases(refresh)
    stop = Event()
    with ThreadingHTTPServer(("127.0.0.1", 0), endpoint(pairs, stop)) as server:
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            traces = [
                attempt(c, server.server_port, deadline, timeout, cap) for c, _ in pairs
            ]
        finally:
            stop.set()
            server.shutdown()
            thread.join()
    values = sorted(r["projected_ms"] for r in traces if r["projected_ms"] is not None)
    return dict(
        mode="loopback timeout + historical GLM response and latency replay",
        paid_calls=0,
        backup=BACKUP,
        version=model["version"],
        tickets=len(traces),
        deadline_ms=deadline,
        timeout_ms=timeout,
        scenario_budget_usd=str(cap),
        fallback_attempts=sum(r["fallback"] for r in traces),
        schema_ok=sum(r["schema_ok"] is True for r in traces),
        correct=sum(r["correct"] is True for r in traces),
        projected_p95_ms=values[28] if len(values) == 30 else None,
        outcomes=dict(Counter(r["outcome"] for r in traces)),
        traces=traces,
    )
