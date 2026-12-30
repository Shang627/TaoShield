"""The only adapter that talks to the public network. No prompts, routing or authentication."""

import os
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

from .domain import index
from .models import Bundle, Caps, Catalog, Frame, Observation, ResponseInfo
from .storage import atomic_write

STATE = Path(os.environ.get("TAOSHIELD_HOME", Path.home() / ".taoshield"))
BASE = "https://api.chutes.ai/chutes/"
CATALOG = "https://llm.chutes.ai/v1/models"


def now():
    return datetime.now(UTC)


def retry_time(header, ts):
    try:
        if header and header.isdigit():
            return ts + int(header)
        return max(ts, parsedate_to_datetime(header or "").timestamp())
    except (TypeError, ValueError, OverflowError, AttributeError):
        return ts + 600


def cooldown():
    try:
        until = float((STATE / "retry-after").read_text())
        if until > time.time():
            return datetime.fromtimestamp(until, UTC).isoformat()
    except (OSError, ValueError, OverflowError):
        pass
    return None


@contextmanager
def exclusive(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as f:
        f.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("已有本机采集任务，请稍后再试") from exc
        yield


@contextmanager
def lease():
    with exclusive(STATE / "live.lock"):
        if cooldown():
            raise ValueError("接口限流，请等待冷却结束")
        yield


class Limited(ValueError):
    pass


def fetch(session, url, row=None, part=None):
    r = session.get(url, timeout=(5, 10), allow_redirects=False)
    received = now()
    if r.status_code == 429:
        atomic_write(
            STATE / "retry-after",
            str(retry_time(r.headers.get("Retry-After"), time.time())),
        )
        raise Limited("HTTP 429 接口限流")
    if row is not None:
        date = r.headers.get("Date")
        row[part] = ResponseInfo(
            status=r.status_code,
            at=received,
            date=parsedate_to_datetime(date) if date else None,
            age=r.headers.get("Age"),
        )
    if r.status_code != 200:
        raise ValueError(f"HTTP {r.status_code}")
    return r.json()


def read_catalog(session, cfg):
    models = {}
    try:
        data = fetch(session, CATALOG)["data"]
        for m in data:
            name = m["id"]
            if name not in cfg.names:
                continue
            if name in models:
                raise ValueError("目录中模型 ID 重复")
            models[name] = dict(
                chute_id=m["chute_id"],
                caps={k: m.get(k) for k in Caps.model_fields},
                pricing={
                    k: (m.get("pricing") or {}).get(k) for k in ("prompt", "completion")
                },
            )
        missing = [s for s in cfg.members if s not in models]
        if missing:
            raise ValueError(
                "当前目录未收录在用模型，请检查池成员：" + "、".join(missing)
            )
        catalog = Catalog(
            captured_at=now(),
            models=models,
            unavailable_candidates=[n for n in cfg.candidates if n not in models],
        )
        return catalog
    except (KeyError, TypeError, AttributeError, requests.RequestException) as exc:
        raise ValueError("无法读取公开模型目录，请稍后重试") from exc


def observe(session, name, cid):
    row = dict(started_at=now())
    try:
        d = fetch(session, BASE + cid, row, "details")
        if d["chute_id"] != cid or d["name"] != name:
            raise ValueError("名称或 UUID 不一致")
        row["version"] = d.get("version")
        active = {
            v["instance_id"]
            for v in d["instances"]
            if v.get("active") is True and v.get("verified") is True
        }
        row["active"] = sorted(active)
        time.sleep(0.25)
        owners = {i: set() for i in active}
        for v in fetch(session, BASE + "miner_means/" + cid + ".json", row, "means"):
            if v["instance_id"] in active and v.get("miner_hotkey"):
                owners[v["instance_id"]].add(v["miner_hotkey"])
        row["owners"] = {k: sorted(v) for k, v in owners.items()}
        return Observation(**row)
    except Limited:
        row["error"] = "HTTP 429 接口限流"
    except requests.RequestException:
        row["error"] = "请求超时或连接失败"
    except (ValueError, KeyError, TypeError, AttributeError):
        status = next(
            (
                row[k].status
                for k in ("details", "means")
                if k in row and row[k].status != 200
            ),
            None,
        )
        row["error"] = f"HTTP {status}" if status else "公开数据字段或标识不一致"
        for key in ("active", "owners", "version"):
            row.pop(key, None)
    return Observation(**row)


def collect(cfg, progress=lambda bundle, done: None):
    with lease(), requests.Session() as session:
        session.trust_env = False
        catalog = read_catalog(session, cfg)
        if catalog.unavailable_candidates:
            cfg = cfg.model_copy(
                update={
                    "candidates": [n for n in cfg.candidates if n in catalog.models]
                }
            )
        index(catalog, cfg)
        obs = {}
        started = now()
        failures = 0

        def freeze():
            frame = Frame(
                frame_id="0", scheduled_at=started, targets=cfg.names, observations=obs
            )
            return Bundle(
                schema_version="1",
                rules_version="2.0",
                source="live",
                catalog=catalog,
                frames=[frame],
                selection={"frame_id": "0"},
                config=cfg,
            )

        for name in cfg.names:
            if failures >= 3 or cooldown():
                break
            row = observe(session, name, str(catalog.models[name].chute_id))
            obs[name] = row
            progress(freeze(), len(obs))
            failures = failures + 1 if row.error else 0
            if row.error and "429" in row.error:
                break
            time.sleep(0.25)
        for name in cfg.names:
            if name not in obs:
                obs[name] = Observation(
                    started_at=now(), error="skipped · 本轮提前结束"
                )
        return freeze()
