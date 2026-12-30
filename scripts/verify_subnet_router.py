"""Optional cross-repo contract test. Supply a trusted Subnet Router checkout.

Run after installing TaoShield with the test extra. All HTTP traffic stays inside
ASGI and MockTransport. Neither the router's probe loops nor paid APIs run.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import httpx

from taoshield.monitor import read_template, tick
from taoshield.subnet_router import resolve

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "native-blocked.json"


async def verify(checkout, out):
    results = []
    # Keep the upstream module's default app from loading credentials.
    os.environ.clear()
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    sys.path.insert(0, str(checkout.resolve()))
    from router.app import create_app
    from router.config import Settings
    from router.providers import ChutesProvider
    import router.app

    if Path(router.app.__file__).resolve() != (checkout / "router/app.py").resolve():
        raise RuntimeError("Unexpected router import")
    settings = Settings(chutes_api_key="offline-fixture")
    provider = ChutesProvider(settings)
    server = create_app(settings=settings, providers=[provider], start_background=False)
    cfg = read_template(EXAMPLE)
    catalog = json.loads((ROOT / "examples/subnet-router/models.json").read_bytes())
    model_ids = catalog["models"]
    calls = []

    def simulate(request):
        if request.method != "POST" or not request.url.path.endswith(
            "/chat/completions"
        ):
            raise AssertionError("unexpected upstream request")
        model = json.loads(request.content)["model"]
        calls.append(model)
        if model == cfg.primary:
            return httpx.Response(400, text="model unavailable")
        return httpx.Response(200, json={"model": model, "choices": []})

    with TemporaryDirectory() as temp:
        args = argparse.Namespace(
            config=EXAMPLE,
            interval=None,
            out=out,
            trial=True,
            router_url=None,
            router_catalog=Path(temp) / "catalog.json",
        )
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(simulate)) as upstream,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=server), base_url="http://router.test"
            ) as client,
        ):
            original = server.state.http_client
            server.state.http_client = upstream
            await original.aclose()
            for order, expected in [
                (model_ids, "blocked"),
                ([model_ids[2], model_ids[0], model_ids[1], model_ids[3]], "pass"),
            ]:
                provider.catalog = order
                payload = (
                    (await client.get("/v1/chat/models")).raise_for_status().json()
                )
                pair = resolve(cfg, payload)
                calls.clear()
                reply = await client.post(
                    "/v1/chat/completions",
                    json={
                        "model": cfg.primary,
                        "messages": [{"role": "user", "content": "fixture"}],
                    },
                )
                reply.raise_for_status()
                observed = reply.headers["X-Model-Fallback"]
                if (
                    calls != pair.members
                    or reply.json()["model"] != pair.backup
                    or observed != f"requested {cfg.primary}, served {pair.backup}"
                ):
                    raise AssertionError("Router retry and adapter disagree")
                args.router_catalog.write_text(json.dumps(payload), encoding="utf8")
                row = tick(args)
                if row["status"] != expected or row["model"] != pair.model_string:
                    raise AssertionError("Unexpected trial policy result")
                results.append(
                    dict(
                        order=order,
                        header=observed,
                        served=reply.json()["model"],
                        calls=list(calls),
                        pct=row["pairs"][0]["pct"],
                        observed_at=row["observed_at"],
                        status=row["status"],
                    )
                )
                print(
                    f"{observed} · {row['status']} · {row['pairs'][0]['pct']}% · {row['events']}"
                )

    (out / "contract.js").write_text(
        "const CONTRACT = " + json.dumps(results, indent=2) + ";\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    options.out.mkdir(exist_ok=False, parents=True)
    asyncio.run(verify(options.checkout, options.out))
