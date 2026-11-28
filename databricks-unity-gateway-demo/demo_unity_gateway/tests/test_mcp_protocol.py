"""Protocolo MCP 1.x real sobre ASGI en memoria; no abre sockets ni consulta SQL."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

import booking_mcp as backend
import check_booking_mcp as client


def server_for_test():
    settings = backend.BackendSettings("https://workspace.example.test", "test-principal", "TEST-SECRET",
        "/sql/1.0/warehouses/abc123", "mallorca_hospitality", "mcp.example.test")
    with patch("databricks.sdk.core.Config"):
        return backend.create_server(settings)


class MCPProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_full_client_preserves_tool_error_after_mcp_task_groups_close(self):
        server = server_for_test()
        app = server.streamable_http_app()
        original_http_client = httpx.AsyncClient

        async def gateway_path(scope, receive, send):
            scope = {**scope, "path": "/mcp", "raw_path": b"/mcp"}
            await app(scope, receive, send)

        def in_memory_http(**kwargs):
            kwargs["headers"] = {**kwargs.get("headers", {}), "Host": "127.0.0.1:8000"}
            return original_http_client(transport=httpx.ASGITransport(gateway_path), **kwargs)

        config = SimpleNamespace(host="https://workspace.example.test", authenticate=lambda: {})
        with patch.object(backend, "query_booking", Mock(side_effect=client.DemoError("BOOKING_NOT_FOUND"))):
            async with server.session_manager.run():
                with patch.object(client.httpx, "AsyncClient", side_effect=in_memory_http):
                    with self.assertRaises(client.DemoError) as ctx:
                        await client.fetch_booking_conditions(config, "MISSING")
        self.assertEqual(ctx.exception.code, "MCP_TOOL_ERROR")

    async def test_initialize_list_and_call_over_real_mcp_protocol(self):
        server = server_for_test()
        app = server.streamable_http_app()
        payload = client.synthetic_conditions()
        with patch.object(backend, "query_booking", Mock(return_value=payload)) as query:
            async with server.session_manager.run():
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app), timeout=10.0) as http:
                    async with streamable_http_client("http://127.0.0.1:8000/mcp", http_client=http) as (read, write, _):
                        async with ClientSession(read, write) as session:
                            initialized = await session.initialize()
                            self.assertTrue(initialized.protocolVersion)
                            listed = await session.list_tools()
                            self.assertEqual(len(listed.tools), 1)
                            client.validate_tool(listed.tools[0])
                            result = await session.call_tool(client.TOOL_NAME, arguments={"booking_id": "SYNTHETIC-001"})
                            self.assertFalse(result.isError)
                            self.assertEqual(client.decode_tool_result(result, "SYNTHETIC-001", "mallorca_hospitality"), payload)
        query.assert_called_once()
        self.assertEqual(query.call_args.args[1], "SYNTHETIC-001")

    async def test_tool_failure_is_error_over_real_mcp_protocol(self):
        server = server_for_test()
        app = server.streamable_http_app()
        with patch.object(backend, "query_booking", Mock(side_effect=client.DemoError("BOOKING_NOT_FOUND"))):
            async with server.session_manager.run():
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app), timeout=10.0) as http:
                    async with streamable_http_client("http://127.0.0.1:8000/mcp", http_client=http) as (read, write, _):
                        async with ClientSession(read, write) as session:
                            await session.initialize()
                            result = await session.call_tool(client.TOOL_NAME, arguments={"booking_id": "MISSING"})
                            self.assertTrue(result.isError)
                            with self.assertRaises(client.DemoError) as ctx:
                                client.decode_tool_result(result, "MISSING", "mallorca_hospitality")
                            self.assertEqual(ctx.exception.code, "MCP_TOOL_ERROR")

    async def test_host_and_origin_validation_remains_enabled(self):
        server = server_for_test()
        app = server.streamable_http_app()
        body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}
        async with server.session_manager.run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), timeout=10.0) as http:
                headers = {"Accept": "application/json, text/event-stream"}
                wrong_host = await http.post("http://evil.example.test/mcp", json=body, headers=headers)
                self.assertEqual(wrong_host.status_code, 421)
                wrong_origin = await http.post("http://127.0.0.1:8000/mcp", json=body,
                    headers={**headers, "Origin": "https://evil.example.test"})
                self.assertEqual(wrong_origin.status_code, 403)


if __name__ == "__main__":
    unittest.main()
