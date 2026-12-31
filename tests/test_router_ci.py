import json
from pathlib import Path
import pytest

from taoshield import router_ci, subnet_router, live

DIR = Path(__file__).resolve().parents[1] / "examples/subnet-router"
CONFIG = ["--config", str(DIR / "policy.json")]


@pytest.mark.parametrize(
    "file,policy,code,exit_code",
    [
        ("models.json", "warn", 1, 0),
        ("models.json", "block", 1, 1),
        ("models-fixed.json", "block", 0, 0),
        ("missing.json", "block", 2, 2),
        ("missing.json", "warn", 2, 0),
    ],
)
def test_contract(tmp_path, monkeypatch, file, policy, code, exit_code):
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "outputs"))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "md"))
    monkeypatch.setattr(
        live, "collect", lambda _: pytest.fail("trial made a live request")
    )
    assert (
        router_ci.main(
            CONFIG
            + [
                "--out",
                str(out),
                "--mode",
                "trial",
                "--enforcement",
                policy,
                "--router-catalog",
                str(DIR / file),
            ]
        )
        == exit_code
    )
    r = json.loads((out / "report.json").read_bytes())
    assert set(p.name for p in out.iterdir()) == {"summary.md", "report.json"}
    assert r["exit_code"] == code and "shared_identity" not in str(r)
    assert (tmp_path / "md").read_bytes() == (out / "summary.md").read_bytes()
    assert "Historical replay" in (tmp_path / "md").read_text(encoding="utf8")
    outputs = dict(
        s.split("=", 1) for s in (tmp_path / "outputs").read_text().splitlines()
    )
    assert outputs["exit-code"] == str(code)
    assert outputs["verdict"] == ["pass", "blocked", "unknown"][code]
    if code == 2:
        assert not outputs["fallback"] and "pct" not in r
    else:
        assert r["pct"] == 100 * code
        assert outputs["fallback"] == r["fallback"]
        assert ("Qwen" if code else "GLM") in r["fallback"]


def test_catalog_drift_fails_closed(tmp_path, monkeypatch):
    catalogs = iter(
        json.loads((DIR / name).read_bytes())
        for name in ["models.json", "models-fixed.json"]
    )
    monkeypatch.setattr(subnet_router, "catalog_from", lambda base: next(catalogs))
    monkeypatch.setattr(live, "collect", lambda cfg: None)
    assert (
        router_ci.main(
            CONFIG
            + [
                "--out",
                str(tmp_path),
                "--mode",
                "live",
                "--router-url",
                "https://example.org",
                "--enforcement",
                "block",
            ]
        )
        == 2
    )
    assert (
        json.loads((tmp_path / "report.json").read_bytes())["error"]
        == "router_changed_during_check"
    )


def test_origin_redacted(tmp_path):
    assert (
        router_ci.main(
            CONFIG
            + [
                "--out",
                str(tmp_path),
                "--mode",
                "live",
                "--router-url",
                "https://example.org?secret-demo",
                "--enforcement",
                "block",
            ]
        )
        == 2
    )
    assert all(
        "secret-demo" not in p.read_text(encoding="utf8") for p in tmp_path.iterdir()
    )


@pytest.mark.parametrize(
    "mode,source", [("live", "--router-catalog"), ("trial", "--router-url")]
)
def test_no_mixed_sources(tmp_path, mode, source):
    with pytest.raises(SystemExit) as raised:
        router_ci.main(
            CONFIG + ["--out", str(tmp_path), "--mode", mode, source, "test"]
        )
    assert raised.value.code == 2
