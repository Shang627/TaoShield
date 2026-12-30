import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from taoshield.monitor import read_template
from taoshield.subnet_router import RouterError, catalog_from, resolve


ROOT = Path(__file__).resolve().parents[1]
CFG = read_template(ROOT / "examples/native-blocked.json")
CAT = json.loads((ROOT / "examples/subnet-router/models.json").read_bytes())


def test_exact_order_and_whitelist():
    a, b, c, d = CAT["models"]
    parsed = resolve(CFG, dict(CAT, models=[a, a, c, b, "unrelated"]))
    assert parsed.members == [a, c]
    assert parsed.candidates == [b]
    assert parsed.policy == CFG.policy and parsed.budget_usd == CFG.budget_usd
    assert resolve(CFG, dict(CAT, models=[d, b, c, a])).backup == d
    assert CFG.members == [a, b]


@pytest.mark.parametrize(
    "change",
    [
        {"provider": "other"},
        {"subnet": 1},
        {"models": []},
        {"models": [CFG.primary]},
        {"models": [CFG.backup]},
        {"models": [CFG.primary, None]},
        {"models": [CFG.primary, "a,b", CFG.backup]},
        {"models": [CFG.primary, "a:throughput"]},
        {"models": [CFG.primary, "sk-private"]},
    ],
)
def test_unsupported_catalog(change):
    with pytest.raises(RouterError):
        resolve(CFG, dict(CAT, **change))


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com",
        "https://user:secret@example.com",
        "https://example.org/redirect",
        "https://example.org?a=b",
        "http://localhost@evil.test",
        "",
    ],
)
def test_restrict_origin(url):
    with pytest.raises(RouterError):
        catalog_from(url)


def test_read_public_get_only_and_reject_redirect(monkeypatch):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append((self.path, self.headers.get("Authorization")))
            self.send_response(200 if len(requests) == 1 else 302)
            self.send_header("Location", "/other")
            self.end_headers()
            self.wfile.write(json.dumps(CAT).encode())

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        th = Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}"
            assert catalog_from(url + "/") == CAT
            with pytest.raises(RouterError):
                catalog_from(url)
        finally:
            server.shutdown()
            th.join()
    assert requests == [("/v1/chat/models", None)] * 2
