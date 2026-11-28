"""Pruebas locales: dobles de SQL/MCP y HTTPX MockTransport; ninguna llamada remota."""
from __future__ import annotations

import asyncio
import copy
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx

import atencion_demo as attention
import booking_mcp as backend
import check_booking_mcp as client


def fake_config():
    return SimpleNamespace(host="https://workspace.example.test", authenticate=Mock(return_value={"Authorization": "Bearer SECRET-DO-NOT-LOG"}))


def settings():
    return backend.BackendSettings("https://workspace.example.test", "backend-principal", "SECRET",
        "/sql/1.0/warehouses/abc123", "mallorca_hospitality", "mcp.example.test")


def sql_double(rows):
    cursor = Mock()
    cursor.description = [(field,) for field in client.BOOKING_FIELDS]
    cursor.fetchall.return_value = rows
    cursor_context = Mock()
    cursor_context.__enter__ = Mock(return_value=cursor)
    cursor_context.__exit__ = Mock(return_value=False)
    connection = Mock()
    connection.cursor.return_value = cursor_context
    connection_context = Mock()
    connection_context.__enter__ = Mock(return_value=connection)
    connection_context.__exit__ = Mock(return_value=False)
    return Mock(return_value=connection_context), cursor


class ContractTests(unittest.TestCase):
    def test_load_environment_delegates_to_shared_runtime(self):
        with patch("auth_runtime.load_demo_environment") as load:
            client.load_local_env()
        load.assert_called_once_with()

    def test_user_attention_needs_host_only(self):
        env = {"MALLORCA_AUTH_MODE": "azure-cli-user", "AGENT_DB_HOST": "https://workspace.example.test",
               "MALLORCA_AZURE_TENANT_ID": "tenant-example"}
        sentinel_config = object()
        with patch.dict(os.environ, env, clear=True), patch("auth_runtime.create_user_config", return_value=sentinel_config) as user_config, patch("databricks.sdk.core.Config") as m2m:
            self.assertIs(client.attention_config(), sentinel_config)
        user_config.assert_called_once_with("https://workspace.example.test", tenant_id="tenant-example")
        m2m.assert_not_called()

    def test_default_m2m_requires_credentials_and_never_falls_back(self):
        with patch.dict(os.environ, {"AGENT_DB_HOST": "https://workspace.example.test"}, clear=True), patch("auth_runtime.create_user_config") as user_config:
            with self.assertRaises(client.DemoError) as ctx:
                client.attention_config()
        self.assertEqual(ctx.exception.code, "CONFIG")
        user_config.assert_not_called()

    def test_user_backend_needs_no_service_principal_credentials(self):
        env = {"MALLORCA_AUTH_MODE": "azure-cli-user", "BOOKING_CATALOG": "mallorca_hospitality",
               "MCP_PUBLIC_HOST": "mcp.example.test", "BACKEND_DB_HOST": "https://workspace.example.test",
               "BACKEND_SQL_HTTP_PATH": "/sql/1.0/warehouses/abc123"}
        with patch.dict(os.environ, env, clear=True):
            configured = backend.BackendSettings.from_env()
        self.assertEqual(configured.auth_mode, "azure-cli-user")
        self.assertEqual(configured.client_id, "")
        self.assertEqual(configured.client_secret, "")

    def test_unknown_auth_mode_is_rejected(self):
        with patch.dict(os.environ, {"MALLORCA_AUTH_MODE": "automatic-fallback"}, clear=True), self.assertRaises(client.DemoError):
            client.selected_auth_mode()

    def test_user_console_discloses_shared_identity(self):
        output = io.StringIO()
        with redirect_stdout(output):
            client.console_auth_mode("azure-cli-user")
        self.assertIn("usuario Azure CLI compartido", output.getvalue())
        self.assertIn("No hay aislamiento", output.getvalue())

    def test_valid_structured_and_text_result(self):
        data = client.synthetic_conditions()
        for structured, content in ((data, []), ({"result": data}, []), (None, [SimpleNamespace(type="text", text=json.dumps(data))])):
            result = SimpleNamespace(isError=False, structuredContent=structured, content=content)
            self.assertEqual(client.decode_tool_result(result, "SYNTHETIC-001", "mallorca_hospitality"), data)

    def test_tool_error_body_is_not_exposed(self):
        result = SimpleNamespace(isError=True, structuredContent={"secret": "SECRET-DO-NOT-LOG"}, content=[])
        with self.assertRaises(client.DemoError) as ctx:
            client.decode_tool_result(result, "SYNTHETIC-001", "mallorca_hospitality")
        self.assertEqual(ctx.exception.code, "MCP_TOOL_ERROR")
        self.assertNotIn("SECRET", str(ctx.exception))

    def test_contract_mismatch_and_unknown_fields_rejected(self):
        good = client.synthetic_conditions()
        cases = []
        bad = copy.deepcopy(good); bad["booking"]["reservation_booking_id"] = "OTHER"; cases.append(bad)
        bad = copy.deepcopy(good); bad["reservation_modified"] = True; cases.append(bad)
        bad = copy.deepcopy(good); bad["booking"]["guest_email"] = "private@example.test"; cases.append(bad)
        bad = copy.deepcopy(good); bad["booking"]["allows_modification"] = "false"; cases.append(bad)
        bad = copy.deepcopy(good); bad["booking"]["modification_fee"] = "NaN"; cases.append(bad)
        bad = copy.deepcopy(good); bad["source_view"] = "other.secret.table"; cases.append(bad)
        for payload in cases:
            with self.subTest(payload=payload), self.assertRaises(client.DemoError):
                client.validate_conditions(payload, "SYNTHETIC-001")

    def test_tool_schema_is_checked(self):
        tool = SimpleNamespace(name=client.TOOL_NAME, inputSchema={"type": "object", "properties": {"booking_id": {"type": "string"}}, "required": ["booking_id"]})
        client.validate_tool(tool)
        tool.inputSchema["properties"]["sql"] = {"type": "string"}
        with self.assertRaises(client.DemoError):
            client.validate_tool(tool)

    def test_sql_uses_native_parameter_even_for_sql_like_id(self):
        booking_id = "x' OR 1=1 --"
        data = client.synthetic_conditions(booking_id)["booking"]
        connect, cursor = sql_double([tuple(data[field] for field in client.BOOKING_FIELDS)])
        result = backend.query_booking(settings(), booking_id, connect=connect, credentials_provider=Mock())
        query, parameters = cursor.execute.call_args.args
        self.assertEqual(parameters, [booking_id])
        self.assertNotIn(booking_id, query)
        self.assertIn("= ? LIMIT 2", query)
        self.assertTrue(query.startswith("SELECT "))
        self.assertFalse(result["reservation_modified"])

    def test_not_found_and_duplicate_are_distinct_errors(self):
        row = tuple(client.synthetic_conditions()["booking"][field] for field in client.BOOKING_FIELDS)
        for rows, code in (([], "BOOKING_NOT_FOUND"), ([row, row], "BOOKING_AMBIGUOUS")):
            connect, _ = sql_double(rows)
            with self.assertRaises(client.DemoError) as ctx:
                backend.query_booking(settings(), "SYNTHETIC-001", connect=connect, credentials_provider=Mock())
            self.assertEqual(ctx.exception.code, code)

    def test_sql_exception_is_redacted(self):
        with self.assertRaises(client.DemoError) as ctx:
            backend.query_booking(settings(), "SYNTHETIC-001", connect=Mock(side_effect=RuntimeError("Bearer SECRET")), credentials_provider=Mock())
        self.assertEqual(ctx.exception.code, "SQL_READ")
        self.assertNotIn("SECRET", str(ctx.exception))

    def test_backend_rejects_public_or_wildcard_bind(self):
        env = {"BOOKING_CATALOG": "mallorca_hospitality", "MCP_PUBLIC_HOST": "mcp.example.test", "BACKEND_DB_HOST": "https://workspace.example.test",
               "BACKEND_DB_CLIENT_ID": "id", "BACKEND_DB_CLIENT_SECRET": "SECRET", "BACKEND_SQL_HTTP_PATH": "/sql/1.0/warehouses/abc123"}
        for host in ("0.0.0.0", "8.8.8.8", "localhost", "127.0.0.1:8000"):
            with patch.dict(os.environ, {**env, "MCP_BIND_HOST": host}, clear=True), self.assertRaises(client.DemoError):
                backend.BackendSettings.from_env()
        for host in ("127.0.0.1", "10.0.0.2"):
            with patch.dict(os.environ, {**env, "MCP_BIND_HOST": host}, clear=True):
                self.assertEqual(backend.BackendSettings.from_env().bind_host, host)

    def test_offline_cli_never_builds_credentials(self):
        for module, args in ((client, ["--offline"]), (backend, ["--offline"]), (attention, ["--offline", "--request", "Cambiar las fechas"])):
            out = io.StringIO()
            with patch.object(module, "load_local_env"), patch.dict(os.environ, {}, clear=True), redirect_stdout(out):
                self.assertEqual(module.main(args), 0)
            self.assertIn("SINTÉTICOS", out.getvalue())
            self.assertIn("offline_synthetic", out.getvalue())

    def test_cli_error_has_no_traceback_or_secret(self):
        err = io.StringIO()
        with patch.object(attention, "load_local_env"), patch.dict(os.environ, {}, clear=True), redirect_stderr(err):
            self.assertEqual(attention.main(["--request", "Cambiar fechas"]), 2)
        self.assertIn("CONFIG:", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())

    def test_explicit_oauth_ignores_ambient_pat_and_profile(self):
        env = {"AGENT_DB_HOST": "https://workspace.example.test", "AGENT_DB_CLIENT_ID": "test-principal",
               "AGENT_DB_CLIENT_SECRET": "TEST-SECRET", "DATABRICKS_TOKEN": "AMBIENT-PAT",
               "DATABRICKS_CONFIG_PROFILE": "nonexistent", "DATABRICKS_CONFIG_FILE": "does-not-exist"}
        with patch.dict(os.environ, env, clear=True), patch("databricks.sdk.core.Config") as config_class:
            client.attention_config()
        supplied = config_class.call_args.kwargs
        self.assertEqual(supplied["auth_type"], "oauth-m2m")
        self.assertEqual(supplied["scopes"], ["ai-gateway"])
        self.assertEqual(supplied["token"], "")
        self.assertEqual(supplied["config_file"], os.devnull)
        from databricks.sdk.core import oauth_service_principal
        self.assertIs(supplied["credentials_strategy"], oauth_service_principal)


class AsyncAttentionTests(unittest.IsolatedAsyncioTestCase):
    async def test_user_backend_sql_provider_returns_auth_callable(self):
        configured = backend.BackendSettings("https://workspace.example.test", "", "",
            "/sql/1.0/warehouses/abc123", "mallorca_hospitality", "mcp.example.test",
            auth_mode="azure-cli-user", tenant_id="tenant-example")
        config = fake_config()
        with patch("auth_runtime.create_user_config", return_value=config) as create_user, patch("databricks.sdk.core.Config") as m2m:
            server = backend.create_server(configured)
        create_user.assert_called_once_with(configured.db_host, tenant_id="tenant-example")
        m2m.assert_not_called()
        with patch.object(backend, "query_booking", return_value=client.synthetic_conditions()) as query:
            await server.call_tool(client.TOOL_NAME, {"booking_id": "SYNTHETIC-001"})
        provider = query.call_args.kwargs["credentials_provider"]
        self.assertIs(provider(), config.authenticate)
        config.authenticate.assert_not_called()

    async def test_wrong_origin_never_gets_token(self):
        config = fake_config()
        auth = client.DatabricksOAuth(config)
        async with httpx.AsyncClient(auth=auth, transport=httpx.MockTransport(lambda request: httpx.Response(200))) as http:
            with self.assertRaises(client.DemoError) as ctx:
                await http.get("https://other.example.test/steal")
        self.assertEqual(ctx.exception.code, "ORIGIN")
        config.authenticate.assert_not_called()

    async def test_dynamic_oauth_called_per_request(self):
        config = fake_config()
        seen = []
        def handler(request):
            seen.append(request.headers["Authorization"])
            return httpx.Response(200)
        async with httpx.AsyncClient(auth=client.DatabricksOAuth(config), transport=httpx.MockTransport(handler)) as http:
            await http.get(config.host + "/one")
            await http.get(config.host + "/two")
        self.assertEqual(config.authenticate.call_count, 2)
        self.assertEqual(len(seen), 2)

    async def test_mcp_failure_prevents_model(self):
        for code in ("BOOKING_NOT_FOUND", "MCP_TOOL_ERROR", "MCP_TRANSPORT"):
            with patch.object(attention, "fetch_booking_conditions", AsyncMock(side_effect=client.DemoError(code))), patch.object(attention, "generate_draft", AsyncMock()) as model:
                with self.assertRaises(client.DemoError):
                    await attention.run_attention(fake_config(), "SYNTHETIC-001", "Cambiar fechas", client.request_tags())
                model.assert_not_awaited()

    async def test_invalid_mcp_payload_prevents_model(self):
        bad = client.synthetic_conditions(); bad["availability_checked"] = True
        with patch.object(attention, "fetch_booking_conditions", AsyncMock(return_value=bad)), patch.object(attention, "generate_draft", AsyncMock()) as model:
            with self.assertRaises(client.DemoError):
                await attention.run_attention(fake_config(), "SYNTHETIC-001", "Cambiar fechas", client.request_tags())
            model.assert_not_awaited()

    async def test_valid_result_builds_draft_and_preserves_tags(self):
        conditions = client.synthetic_conditions()
        tags = client.request_tags("unit-run")
        with patch.object(attention, "fetch_booking_conditions", AsyncMock(return_value=conditions)) as fetch, patch.object(attention, "generate_draft", AsyncMock(return_value="Borrador")) as model:
            data, draft = await attention.run_attention(fake_config(), "SYNTHETIC-001", "Cambiar fechas", tags)
        self.assertEqual(draft, "Borrador")
        self.assertEqual(data, conditions)
        self.assertIs(fetch.call_args.kwargs["tags"], tags)
        self.assertIs(model.call_args.args[2], tags)
        sent = model.call_args.args[1]
        self.assertEqual(sent["model"], client.DEFAULT_MODEL)
        self.assertEqual(json.loads(sent["messages"][1]["content"])["condiciones_recuperadas"], conditions)

    async def test_model_http_and_body_are_validated_and_redacted(self):
        body = attention.build_model_request("Cambiar fechas", client.synthetic_conditions(), "SYNTHETIC-001")
        for status, response, error in ((403, {"token": "SECRET-DO-NOT-LOG"}, "MODEL_HTTP"), (200, {"choices": []}, "MODEL_RESPONSE")):
            transport = httpx.MockTransport(lambda request, status=status, response=response: httpx.Response(status, json=response))
            with self.assertRaises(client.DemoError) as ctx:
                await attention.generate_draft(fake_config(), body, client.request_tags(), transport=transport)
            self.assertEqual(ctx.exception.code, error)
            self.assertNotIn("SECRET", str(ctx.exception))

    async def test_model_request_uses_chat_endpoint_and_tags(self):
        body = attention.build_model_request("Cambiar fechas", client.synthetic_conditions(), "SYNTHETIC-001")
        tags = client.request_tags("unit-run")
        def handler(request):
            self.assertEqual(request.url.path, "/ai-gateway/mlflow/v1/chat/completions")
            self.assertEqual(json.loads(request.headers[client.TAG_HEADER]), tags)
            self.assertEqual(json.loads(request.content)["model"], client.DEFAULT_MODEL)
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "Borrador de prueba"}}]})
        draft = await attention.generate_draft(fake_config(), body, tags, transport=httpx.MockTransport(handler))
        self.assertEqual(draft, "Borrador de prueba")

    async def test_incomplete_draft_is_not_delivered(self):
        body = attention.build_model_request("Cambiar fechas", client.synthetic_conditions(), "SYNTHETIC-001")
        for reason in ("length", "content_filter", "tool_calls", None):
            with self.subTest(reason=reason):
                transport = httpx.MockTransport(lambda request: httpx.Response(200, json={
                    "choices": [{"finish_reason": reason, "message": {"content": "Borrador parcial"}}]
                }))
                with self.assertRaises(client.DemoError) as ctx:
                    await attention.generate_draft(fake_config(), body, client.request_tags(), transport=transport)
                self.assertEqual(ctx.exception.code, "MODEL_RESPONSE")

    async def test_response_observation_never_logs_body_or_authorization(self):
        observations = []
        response = httpx.Response(403, json={"secret": "SECRET"}, headers={"x-request-id": "abc-123", "Authorization": "Bearer SECRET"})
        await client.response_hook("mcp", observations.append)(response)
        self.assertEqual(observations, [{"service": "mcp", "status_code": 403, "x-request-id": "abc-123"}])

    async def test_real_fastmcp_tool_contract_without_network(self):
        with patch("databricks.sdk.core.Config"):
            server = backend.create_server(settings())
        tools = await server.list_tools()
        self.assertEqual(len(tools), 1)
        client.validate_tool(tools[0])


if __name__ == "__main__":
    unittest.main()
