import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

import httpx

SERVICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVICE))
sys.path.insert(0, str(SERVICE.parents[1] / "demo_unity_gateway"))
import proxy
import backend
import booking_mcp
import check_booking_mcp
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

SECRET = "local-test-secret-not-a-real-credential-1234"
ENV = {"MCP_PROVIDER_BEARER": SECRET, "MCP_PUBLIC_HOST": "booking.example.test"}


class ByteStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'{"ok":true}'


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def request(self, method="POST", path="/mcp", *, headers=None, content=b"{}", handler=None):
        self.requests = []
        async def upstream(request):
            self.requests.append(request)
            if handler:
                return handler(request)
            return httpx.Response(200, stream=ByteStream(), headers={"content-type": "application/json"})
        with patch.dict(os.environ, ENV, clear=True):
            app = proxy.create_app(transport=httpx.MockTransport(upstream))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="https://booking.example.test") as client:
                return await client.request(method, path, headers=headers, content=content)

    async def test_no_or_wrong_bearer_never_reaches_backend(self):
        for headers in ({}, {"Authorization": "Bearer incorrect"}):
            result = await self.request(headers=headers)
            self.assertEqual(result.status_code, 401)
            self.assertEqual(self.requests, [])

    async def test_duplicate_authorization_is_rejected(self):
        result = await self.request(headers=[("Authorization", "Bearer " + SECRET)] * 2)
        self.assertEqual(result.status_code, 401)
        self.assertEqual(self.requests, [])

    async def test_host_is_checked_before_rewriting(self):
        result = await self.request(headers={"Authorization": "Bearer " + SECRET, "Host": "evil.example.test"})
        self.assertEqual(result.status_code, 421)
        self.assertEqual(self.requests, [])

    async def test_forwarding_strips_credentials_and_preserves_mcp_origin(self):
        result = await self.request(headers={"Authorization": "Bearer " + SECRET,
            "Origin": "https://booking.example.test", "MCP-Protocol-Version": "2025-03-26",
            "Connection": "x-remove", "x-remove": "secret", "X-Forwarded-Host": "evil.test"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json(), {"ok": True})
        forwarded = self.requests[0]
        self.assertEqual(str(forwarded.url), proxy.UPSTREAM)
        self.assertEqual(forwarded.headers["host"], "127.0.0.1:8000")
        self.assertEqual(forwarded.headers["origin"], "https://booking.example.test")
        self.assertEqual(forwarded.headers["mcp-protocol-version"], "2025-03-26")
        for name in ("authorization", "x-remove", "x-forwarded-host"):
            self.assertNotIn(name, forwarded.headers)

    async def test_large_body_rejected_before_backend(self):
        result = await self.request(headers={"Authorization": "Bearer " + SECRET}, content=b"x" * (proxy.MAX_BODY_BYTES + 1))
        self.assertEqual(result.status_code, 413)
        self.assertEqual(self.requests, [])

    async def test_only_mcp_path_is_forwarded(self):
        result = await self.request(path="/admin", headers={"Authorization": "Bearer " + SECRET})
        self.assertEqual(result.status_code, 404)
        self.assertEqual(self.requests, [])

    async def test_health_does_not_call_backend(self):
        result = await self.request("GET", "/healthz")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.requests, [])

    async def test_network_error_is_redacted(self):
        def fail(request):
            raise httpx.ConnectError("internal error including sensitive configuration", request=request)
        result = await self.request(headers={"Authorization": "Bearer " + SECRET}, handler=fail)
        self.assertEqual(result.status_code, 502)
        self.assertEqual(result.text, "Backend unavailable")

    async def test_real_mcp_initialize_list_call_through_authenticated_proxy(self):
        settings = booking_mcp.BackendSettings("https://workspace.example.test", "test-principal", "TEST-SECRET",
            "/sql/1.0/warehouses/abc123", "mallorca_hospitality", ENV["MCP_PUBLIC_HOST"])
        with patch("databricks.sdk.core.Config"):
            server = booking_mcp.create_server(settings)
        payload = check_booking_mcp.synthetic_conditions()
        with patch.dict(os.environ, ENV, clear=True):
            app = proxy.create_app(transport=httpx.ASGITransport(server.streamable_http_app()))
        with patch.object(booking_mcp, "query_booking", Mock(return_value=payload)) as query:
            async with server.session_manager.run(), app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app),
                        headers={"Authorization": "Bearer " + SECRET, "Origin": "https://" + ENV["MCP_PUBLIC_HOST"]}) as http:
                    async with streamable_http_client("https://booking.example.test/mcp", http_client=http) as (read, write, _):
                        async with ClientSession(read, write) as session:
                            await session.initialize()
                            listed = await session.list_tools()
                            self.assertEqual(len(listed.tools), 1)
                            check_booking_mcp.validate_tool(listed.tools[0])
                            result = await session.call_tool("get_booking_conditions", {"booking_id": "SYNTHETIC-001"})
                            self.assertEqual(check_booking_mcp.decode_tool_result(result, "SYNTHETIC-001", "mallorca_hospitality"), payload)
        query.assert_called_once()


class StartupTests(unittest.TestCase):
    def test_empty_short_whitespace_or_non_ascii_secret_fails_closed(self):
        for value in ("", "short", " " * 40, "á" * 40):
            with patch.dict(os.environ, {**ENV, "MCP_PROVIDER_BEARER": value}, clear=True):
                with self.assertRaises(ValueError):
                    proxy.create_app()

    def test_invalid_public_hostname_is_rejected(self):
        for host in ("", "https://booking.example.test", "*.example.test", "booking.example.test:443"):
            with patch.dict(os.environ, {**ENV, "MCP_PUBLIC_HOST": host}, clear=True):
                with self.assertRaises(ValueError):
                    proxy.create_app()

    def test_backend_rejects_user_auth_and_non_loopback(self):
        for overrides in ({"MALLORCA_AUTH_MODE": "azure-cli-user"}, {"MCP_BIND_HOST": "0.0.0.0"}):
            with patch.dict(os.environ, overrides, clear=True):
                with self.assertRaises(RuntimeError):
                    backend.main()


if __name__ == "__main__":
    unittest.main()
