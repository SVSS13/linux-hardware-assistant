"""Loopback-only HTTP security middleware: DNS-rebinding Host check & CSRF Origin check."""

from __future__ import annotations

from urllib.parse import urlparse

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from hwassistant.llm.ollama import is_loopback_hostname

SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def is_allowed_host_header(host_header: str | None) -> bool:
    """Allow strictly loopback Host headers (localhost, 127.0.0.0/8, [::1]) with optional port."""
    if not host_header:
        return False
    raw = host_header.strip()
    if not raw:
        return False
    # Handle bracketed IPv6 like [::1]:8765
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1:
            return False
        hostname = raw[1:end]
    else:
        # Reject multiple colons without brackets or embedded whitespace/slashes
        if "/" in raw or " " in raw:
            return False
        hostname = raw.split(":", 1)[0]
    return is_loopback_hostname(hostname)


def is_allowed_origin(origin: str | None) -> bool:
    """Allow strictly http/https loopback origins (no wildcards, no remote origins)."""
    if not origin:
        return False
    parsed = urlparse(origin.strip())
    if parsed.scheme not in ("http", "https"):
        return False
    return is_loopback_hostname(parsed.hostname)


class LoopbackSecurityMiddleware(BaseHTTPMiddleware):
    """Defends local API against DNS rebinding and cross-site requests.

    - Enforces loopback-only Host header on every request.
    - Enforces loopback Origin (and Referer if Origin absent) on non-GET requests.
    - Adds explicit loopback-only CORS headers (never `*`, never credentials).
    - Attaches defensive security headers (`X-Content-Type-Options`, `X-Frame-Options`, etc.).
    """

    async def dispatch(self, request: Request, call_next) -> Response:  # type: ignore[override]
        host_header = request.headers.get("host")
        if not is_allowed_host_header(host_header):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": (
                        "Forbidden Host header. Local API only accepts loopback hosts "
                        "(127.0.0.1, localhost, [::1]) to prevent DNS rebinding."
                    )
                },
            )

        origin = request.headers.get("origin")
        if origin is not None and not is_allowed_origin(origin):
            return JSONResponse(
                status_code=403,
                content={
                    "detail": (
                        "Forbidden Origin header. Cross-site requests from non-loopback "
                        "origins are blocked."
                    )
                },
            )

        if request.method.upper() not in SAFE_HTTP_METHODS:
            # Non-GET requests from browsers carry Origin; if absent, also verify Referer if set.
            referer = request.headers.get("referer")
            if referer is not None and not is_allowed_origin(referer):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Forbidden Referer header on non-GET request."},
                )

        # Handle CORS preflight strictly for loopback origins (never wildcard `*`).
        if request.method.upper() == "OPTIONS":
            resp = Response(status_code=204)
        else:
            resp = await call_next(request)

        if origin is not None and is_allowed_origin(origin):
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Vary"] = "Origin"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type"

        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp
