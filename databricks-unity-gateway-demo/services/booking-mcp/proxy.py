"""Authenticated HTTP proxy; Azure ingress terminates TLS before port 8080."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import hmac
import os
import re

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, StreamingResponse
from starlette.routing import Route
from starlette.background import BackgroundTask

UPSTREAM = "http://127.0.0.1:8000/mcp"
MAX_BODY_BYTES = 1024 * 1024
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade"}


def configuration() -> tuple[bytes, str]:
    token = os.environ.get("MCP_PROVIDER_BEARER", "")
    if len(token) < 32 or not all(33 <= ord(c) <= 126 for c in token):
        raise ValueError("MCP_PROVIDER_BEARER must be a nonempty secret of at least 32 ASCII characters")
    public_host = os.environ.get("MCP_PUBLIC_HOST", "")
    if not re.fullmatch(r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", public_host):
        raise ValueError("MCP_PUBLIC_HOST must be a DNS hostname without scheme or port")
    return ("Bearer " + token).encode("ascii"), public_host.lower()


def stripped_headers(headers, extra=()):
    connection_tokens = set()
    for name, value in headers:
        if name.decode("latin-1").lower() == "connection":
            connection_tokens.update(v.strip().lower() for v in value.decode("latin-1").split(","))
    blocked = HOP_HEADERS | connection_tokens | set(extra)
    return [(name, value) for name, value in headers if name.decode("latin-1").lower() not in blocked]


def create_app(*, transport=None):
    expected_auth, public_host = configuration()

    @asynccontextmanager
    async def lifespan(app):
        async with httpx.AsyncClient(transport=transport, follow_redirects=False,
                                    trust_env=False, timeout=httpx.Timeout(120.0, connect=5.0)) as client:
            app.state.client = client
            yield

    async def health(request):
        return PlainTextResponse("ok")

    async def readiness(request):
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 8000), 2.0)
            writer.close()
            await writer.wait_closed()
        except (OSError, asyncio.TimeoutError):
            return PlainTextResponse("not ready", status_code=503)
        return PlainTextResponse("ready")

    async def mcp(request: Request):
        authorizations = [v for k, v in request.scope["headers"] if k.lower() == b"authorization"]
        if len(authorizations) != 1 or not hmac.compare_digest(authorizations[0], expected_auth):
            return PlainTextResponse("Unauthorized", status_code=401,
                                     headers={"WWW-Authenticate": "Bearer"})
        hosts = [v.decode("latin-1").lower() for k, v in request.scope["headers"] if k.lower() == b"host"]
        if len(hosts) != 1 or hosts[0] not in {public_host, public_host + ":443"}:
            return PlainTextResponse("Invalid Host", status_code=421)
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BODY_BYTES:
                return PlainTextResponse("Request too large", status_code=413)
        headers = stripped_headers(request.scope["headers"],
                                   {"authorization", "host", "content-length", "forwarded", "x-forwarded-host"})
        headers.append((b"host", b"127.0.0.1:8000"))
        outbound = request.app.state.client.build_request(request.method, UPSTREAM,
                    headers=headers, content=bytes(body))
        try:
            response = await request.app.state.client.send(outbound, stream=True)
        except httpx.HTTPError:
            return PlainTextResponse("Backend unavailable", status_code=502)
        # Raw bytes preserve Content-Encoding and streaming without buffering responses.
        result = StreamingResponse(response.aiter_raw(), status_code=response.status_code,
                                   background=BackgroundTask(response.aclose))
        result.raw_headers = stripped_headers(response.headers.raw)
        return result

    return Starlette(routes=[Route("/healthz", health), Route("/readyz", readiness),
                            Route("/mcp", mcp, methods=["POST", "GET", "DELETE"])], lifespan=lifespan)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(create_app(), host="0.0.0.0", port=8080, access_log=False, log_level="warning",
                proxy_headers=False)
