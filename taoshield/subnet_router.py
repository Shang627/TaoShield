"""Read-only adapter for Goodluckigweze/subnet-router, GET /v1/chat/models."""

import json
from urllib.parse import urlsplit

import requests

from .models import PoolConfig, parse_pool


class RouterError(ValueError):
    """A fixed diagnostic, never an upstream response body or URL."""


def catalog_from(base):
    url = urlsplit(base)
    local = url.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or url.path not in ("", "/")
        or any(c.isspace() or c == "\\" for c in base)
        or not (url.scheme == "https" or (local and url.scheme == "http"))
    ):
        raise RouterError("router_origin_invalid")
    # A public read only. Do not inherit credentials, redirects or proxy settings.
    with requests.Session() as http:
        http.trust_env = False
        with http.get(
            base.rstrip("/") + "/v1/chat/models",
            timeout=(4, 8),
            allow_redirects=False,
            stream=True,
        ) as reply:
            if reply.status_code != 200:
                raise RouterError("router_unavailable")
            data = bytearray()
            for chunk in reply.iter_content(16384):
                data.extend(chunk)
                if len(data) > 1048576:
                    raise RouterError("router_response_too_large")
    return json.loads(data)


def resolve(template: PoolConfig, payload: dict) -> PoolConfig:
    """For an explicitly requested Chutes model, reproduce the first other ID.

    Upstream passes None to fallback_model on a blank request. That can retry
    the default itself. Do not infer a distinct backup for such requests.
    """
    if template.route != "ordered" or template.extra_members:
        raise RouterError("router_requires_ordered_pair")
    if (
        not isinstance(payload, dict)
        or payload.get("provider") != "chutes"
        or type(payload.get("subnet")) is not int
        or payload["subnet"] != 64
    ):
        raise RouterError("router_wrong_provider")
    models = payload.get("models")
    if not isinstance(models, list) or not models:
        raise RouterError("router_empty_catalog")
    if any(not isinstance(m, str) or not m or m.strip() != m for m in models):
        raise RouterError("router_invalid_catalog")
    if template.primary not in models:
        raise RouterError("router_primary_missing")
    fallback = next((m for m in models if m != template.primary), None)
    if fallback is None:
        raise RouterError("router_no_alternative")
    # Reject a malformed first fallback. Skipping ahead would audit another route.
    raw = template.primary + "," + fallback
    try:
        if parse_pool(raw) != ([template.primary, fallback], "ordered"):
            raise RouterError("router_invalid_fallback")
    except ValueError:
        raise RouterError("router_invalid_fallback") from None
    return PoolConfig.model_validate(
        {
            **template.native_config(),
            "model": raw,
            "candidates": [
                m
                for m in [template.backup, *template.candidates]
                if m in models and m != fallback
            ],
        }
    )
