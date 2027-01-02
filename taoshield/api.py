"""Single-worker localhost service. Saved reports belong to the browser session's local process."""

from collections import OrderedDict
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import live
from .domain import run
from .models import Bundle, Model, Name, PoolConfig, Selection, Policy
from .service import prepare, report
from .storage import TRIAL, load

app = FastAPI(version="0.10.0.dev0", docs_url=None, redoc_url=None, openapi_url=None)
checks = OrderedDict()
previews = OrderedDict()
guard = Lock()


@app.middleware("http")
async def local_only(req: Request, call_next):
    host = req.headers.get("host", "")
    origin = req.headers.get("origin")
    if host.split(":")[0] not in ("127.0.0.1", "localhost") or (
        origin and origin != "http://" + host
    ):
        return Response(status_code=403)
    if req.method == "POST" and not req.headers.get("content-type", "").startswith(
        "application/json"
    ):
        return Response(status_code=415)
    if int(req.headers.get("content-length") or 0) > 12_000_000:
        return JSONResponse({"detail": "文件超过 12 MB"}, status_code=413)
    resp = await call_next(req)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
    )
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.exception_handler(RequestValidationError)
async def validation(req, exc):
    err = exc.errors()[0]
    return JSONResponse(
        {"detail": ".".join(map(str, err["loc"][1:])) + " · " + err["msg"]},
        status_code=422,
    )


@app.exception_handler(ValueError)
async def invalid(req, exc):
    return JSONResponse({"detail": str(exc).splitlines()[0][:500]}, status_code=422)


class Check(Model):
    trial: bool = False
    high_risk: bool = False
    mode: Literal["offline", "live"] = "offline"
    config: PoolConfig | None = None
    bundle: Bundle | None = None
    base_id: Name | None = None
    frame_id: Name | None = None


class Preview(Selection):
    check_id: Name


def lookup(key):
    with guard:
        if key not in checks:
            raise HTTPException(404, "检查已失效，请重新导入或检查")
        checks.move_to_end(key)
        return checks[key]


def ready(key):
    item = lookup(key)
    if item["status"] != "completed":
        raise HTTPException(409, "本次检查尚未完成")
    return item["result"]


def present(key):
    job = lookup(key)
    envelope = dict(
        check_id=key, status=job["status"], mode=job["mode"], retry_at=live.cooldown()
    )
    if job["status"] == "completed":
        return {**envelope, **report(*job["result"])}
    return {**envelope, **job}


def update(key, **fields):
    with guard:
        checks[key] = {**checks[key], **fields}


def collect_job(key, cfg):
    def progress(bundle, done):
        initial = {}
        if done == 2:
            first = run(bundle, bundle.selection)[0].analysis
            initial["initial"] = first["dependency"]
        update(key, done=done, total=len(bundle.config.names), **initial)

    try:
        result = prepare(live.collect(cfg, progress))
        update(key, status="completed", result=result)
    except Exception as exc:
        update(
            key,
            status="failed",
            error=str(exc).splitlines()[0][:400]
            if isinstance(exc, ValueError)
            else "本机采集失败，请确认网络及数据目录权限",
        )


@app.post("/v1/checks")
def check(req: Check, response: Response, tasks: BackgroundTasks):
    key = uuid4().hex
    if req.high_risk:
        if (
            req.config
            or req.bundle
            or req.base_id
            or req.trial
            or req.mode != "offline"
        ):
            raise ValueError("高集中样例只能单独离线读取")
        req.config = load().config.model_copy(
            update={"policy": Policy(mode="strict", max_common_pct=80)}
        )
        req.frame_id = "60"
    if req.trial and (req.bundle or req.base_id or req.mode != "offline"):
        raise ValueError("实测复盘只能单独离线读取")
    if req.mode == "live":
        if not req.config or req.bundle or req.base_id:
            raise ValueError("实时检查需要配置且不能附带快照")
        if live.cooldown():
            return JSONResponse(
                {"detail": "接口限流", "retry_at": live.cooldown()}, status_code=429
            )
        item = dict(mode="live", status="running", done=0, total=len(req.config.names))
    else:
        base = req.bundle or (
            ready(req.base_id)[0]
            if req.base_id
            else load(TRIAL)
            if req.trial
            else load()
        )
        result = prepare(base, req.config, req.frame_id)
        item = dict(mode="offline", status="completed", result=result)
    with guard:
        if req.mode == "live" and any(
            i["status"] == "running" for i in checks.values()
        ):
            raise HTTPException(409, "正在采集，请等待当前任务完成")
        if len(checks) >= 12:
            expired = next(k for k, v in checks.items() if v["status"] != "running")
            del checks[expired]
        checks[key] = item
    if req.mode == "live":
        response.status_code = 202
        tasks.add_task(collect_job, key, req.config)
    return present(key)


@app.get("/v1/checks/{key}")
def status(key: str):
    return present(key)


@app.post("/v1/preview")
def preview(req: Preview):
    base, series, diffs, _ = ready(req.check_id)
    sel = Selection(**req.model_dump(exclude={"check_id"}))
    chosen, notes = run(base, sel)
    token = uuid4().hex
    with guard:
        previews[token] = (req.check_id, chosen.selection)
        if len(previews) > 120:
            previews.popitem(last=False)
    return dict(
        check_id=req.check_id,
        preview_id=token,
        mode=lookup(req.check_id)["mode"],
        status="completed",
        retry_at=live.cooldown(),
        **report(chosen, series, diffs, notes),
    )


@app.get("/v1/bundles/{key}")
def export(key: str, frame_id: str | None = None):
    with guard:
        parent, selection = previews.get(key, (key, None))
    base = ready(parent)[0]
    if frame_id is not None:
        selection = Selection(frame_id=frame_id)
    if selection:
        base = run(base, selection)[0]
    return Response(
        base.model_dump_json(exclude_none=False),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="taoshield-'
            + key[:12]
            + '.json"'
        },
    )


@app.get("/v1/version")
def version():
    return {"version": app.version}


app.mount("/", StaticFiles(directory=str(Path(__file__).parent / "static"), html=True))
