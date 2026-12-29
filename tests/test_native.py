import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from taoshield import ci, live
from taoshield.__main__ import main
from taoshield.api import app
from taoshield.models import PoolConfig
from taoshield.service import prepare
from taoshield.storage import load

A = "thinkingmachines/Inkling-2-Mini-TEE"
B = "sn120/SN120-I-9B-TEE"
C = "Qwen/Qwen3.5-27B-TEE"
D = "dealignai/GLM-5.3-Flash-UNCENSORED-TEE"
DEMO = dict(
    model=f"{A},{B},{C}:latency",
    candidates=[D],
    policy={"mode": "strict"},
    budget_usd="0.00118",
)
EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


@pytest.mark.parametrize("suffix", ["", ":latency", ":throughput"])
def test_native_roundtrip(suffix):
    cfg = PoolConfig(model=f"{B}, {A},{D}{suffix}")
    assert cfg.members == [B, A, D]
    assert cfg.model_string == f"{B},{A},{D}{suffix}"
    assert PoolConfig.model_validate(cfg.native_config()) == cfg


@pytest.mark.parametrize(
    "value",
    [
        "one",
        "x,,y",
        "x,x",
        "a,b:random",
        "x,y:latency:throughput",
        "x:latency,y",
        "x,y\n",
        "cpk_secret,y",
        "x,sk-secret",
        "x,y|z",
        ",".join(f"m{i}" for i in range(21)),
    ],
)
def test_bad_pools(value):
    with pytest.raises(ValueError):
        PoolConfig(model=value)


def test_invalid_mix():
    for fields in [
        dict(primary="a"),
        dict(candidates=["a"]),
        dict(candidates=["d,e"]),
        dict(candidates=["d:throughput"]),
        dict(candidates=[str(i) for i in range(18)]),
    ]:
        with pytest.raises(ValueError):
            PoolConfig(model="a,b,c", **fields)


def test_three_way_web_repair():
    with TestClient(app, base_url="http://127.0.0.1") as web:
        body = web.post("/v1/checks", json={"config": DEMO}).json()
        a = body["analysis"]
        assert body["timeline_members"] == [A, B]
        assert body["rules_version"] == "3.0"
        assert a["focus_decision"]["exit_code"] == 0
        assert a["decision"]["exit_code"] == 1
        assert a["pool"]["blocked"] == 1
        assert a["pool"]["change"]["position"] == 3
        assert a["suggestion"]["model"] == f"{A},{B},{D}:latency"
        assert a["suggestion"]["candidates"] == [C]
        exported = web.get("/v1/bundles/" + body["check_id"]).json()
        replay = web.post("/v1/checks", json={"bundle": exported}).json()
        assert replay["differences"] == {}
        fixed = web.post(
            "/v1/checks", json={"base_id": body["check_id"], "config": a["suggestion"]}
        ).json()
        assert fixed["analysis"]["decision"]["exit_code"] == 0
        assert len(fixed["analysis"]["pool"]["pairs"]) == 3
        assert fixed["selection"] == body["selection"]


def test_partial_observation_is_unknown():
    b = load()
    next(f for f in b.frames if f.frame_id == "132").observations.pop(C)
    a = prepare(b, PoolConfig(**DEMO), "132")[0].analysis
    assert a["pool"]["unknown"] == 2
    assert a["decision"]["exit_code"] == 2


def test_dynamic_checks_budget_for_first_member():
    for suffix, code in [("", 0), (":latency", 1), (":throughput", 1)]:
        cfg = PoolConfig(
            model=f"{A},{B}{suffix}", policy={"mode": "strict"}, budget_usd="0.00006"
        )
        a = prepare(load(), cfg, "132")[0].analysis
        assert a["decision"]["exit_code"] == code


def test_all_twenty():
    b = load()
    names = [A, B, *sorted(set(b.catalog.models) - {A, B})]
    cfg = PoolConfig(model=",".join(names) + ":throughput", policy={"mode": "strict"})
    a = prepare(b, cfg, "132")[0].analysis
    assert len({(p["left"], p["right"]) for p in a["pool"]["pairs"]}) == 190


def test_live_optional_candidate(monkeypatch, tmp_path):
    b = load()
    rows = [dict(id=n, chute_id=b.catalog.models[n].chute_id) for n in [A, B]]
    monkeypatch.setattr(live, "STATE", tmp_path)
    monkeypatch.setattr(live, "fetch", lambda *a: {"data": rows})
    monkeypatch.setattr(
        live,
        "observe",
        lambda session, name, cid: next(
            f for f in b.frames if f.frame_id == "132"
        ).observations[name],
    )
    monkeypatch.setattr(live.time, "sleep", lambda *_: None)
    raw = live.collect(PoolConfig(model=f"{A},{B}", candidates=[C]))
    assert raw.catalog.unavailable_candidates == [C]
    assert raw.config.candidates == []
    with pytest.raises(ValueError, match="在用模型"):
        live.collect(PoolConfig(**DEMO))


def test_cli_native(tmp_path, capsys):
    evidence = tmp_path / "evidence.json"
    suggestion = tmp_path / "suggested.json"
    assert (
        main(["check", "--pool", f"{A},{C}", "--strict", "--export", str(evidence)])
        == 1
    )
    assert json.loads(capsys.readouterr().out)["model"] == f"{A},{C}"
    assert main(["replay", str(evidence)]) == 1
    assert not json.loads(capsys.readouterr().out)["differences"]
    assert (
        main(
            [
                "check",
                "--config",
                str(EXAMPLES / "native-blocked.json"),
                "--trial",
                "--suggest",
                str(suggestion),
            ]
        )
        == 1
    )
    assert main(["check", "--config", str(suggestion), "--trial"]) == 0


def test_action_contract(tmp_path, monkeypatch):
    out = tmp_path / "outputs"
    summary = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    def check(path, folder):
        return ci.main(
            ["--config", str(path), "--mode", "trial", "--out", str(tmp_path / folder)]
        )

    assert check(EXAMPLES / "native-blocked.json", "before") == 1
    proposed = tmp_path / "before/suggested.json"
    assert json.loads(proposed.read_bytes()) == json.loads(
        (EXAMPLES / "native-fixed.json").read_bytes()
    )
    assert check(proposed, "after") == 0
    assert prepare(load(tmp_path / "after/evidence.json"))[2] == {}
    invalid = tmp_path / "invalid.json"
    for i, config in enumerate(
        [
            dict(model="cpk_secret,x"),
            dict(model=f"{A},{C}"),
            dict(model="x,y", policy={"mode": "strict"}),
        ]
    ):
        invalid.write_text(json.dumps(config))
        assert check(invalid, f"bad{i}") == 2
        assert "cpk_secret" not in (tmp_path / f"bad{i}/report.json").read_text(
            encoding="utf8"
        )
    lines = out.read_text().splitlines()
    assert [line for line in lines if line.startswith("exit-code=")] == [
        "exit-code=1",
        "exit-code=0",
        *["exit-code=2"] * 3,
    ]
    assert "Offline replay only" in summary.read_text(encoding="utf8")
    assert "cpk_secret" not in summary.read_text(encoding="utf8")
    assert check(invalid, "after") == 2
