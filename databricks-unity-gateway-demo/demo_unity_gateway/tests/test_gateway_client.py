"""Network-free contract tests: python -m unittest discover -s tests -v."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gateway_client import DemoError, GatewayClient, validate_host  # noqa: E402


HOST = "https://demo.cloud.databricks.com"
WAREHOUSE = "0123456789abcdef"
SERVICE = "mallorca_hospitality.ai.revenue_llm"


def sql_success() -> dict:
    return {
        "statement_id": "statement-demo-1", "status": {"state": "SUCCEEDED"},
        "manifest": {
            "format": "JSON_ARRAY", "truncated": False, "total_chunk_count": 1,
            "total_row_count": 1,
            "schema": {"column_count": 1, "columns": [{"name": "answer", "position": 0, "type_name": "LONG"}]},
            "chunks": [{"chunk_index": 0, "row_offset": 0, "row_count": 1}],
        },
        "result": {"chunk_index": 0, "row_offset": 0, "row_count": 1, "data_array": [["42"]]},
    }


class Clock:
    now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class GatewayTests(unittest.TestCase):
    def make_client(self, handler, **kwargs):
        self.config_kwargs = None
        self.auth_calls = 0

        def config_factory(**config):
            self.config_kwargs = config

            def authenticate():
                self.auth_calls += 1
                return {"Authorization": f"Bearer token-{self.auth_calls}"}

            return SimpleNamespace(authenticate=authenticate)

        client = GatewayClient(HOST, "client-id", "test-client-secret", transport=httpx.MockTransport(handler), config_factory=config_factory, **kwargs)
        self.addCleanup(client.close)
        return client

    def test_explicit_oauth_scopes_and_immediate_sql(self):
        received = []

        def handler(request):
            received.append(request)
            return httpx.Response(200, json=sql_success())

        client = self.make_client(handler)
        result = client.execute_sql("SELECT 42 AS answer", WAREHOUSE, expected_rows=1)
        self.assertEqual(result.rows, [{"answer": "42"}])
        self.assertEqual(self.config_kwargs["auth_type"], "oauth-m2m")
        self.assertEqual(self.config_kwargs["scopes"], ["ai-gateway", "sql"])
        self.assertEqual(self.config_kwargs["host"], HOST)
        self.assertEqual(self.config_kwargs["client_id"], "client-id")
        self.assertEqual(self.config_kwargs["token"], "")
        self.assertEqual(client.auth_mode, "oauth-m2m")
        self.assertEqual(client.identity_kind, "service_principal")
        self.assertEqual(self.auth_calls, 1)
        payload = json.loads(received[0].content)
        self.assertEqual((payload["disposition"], payload["format"]), ("INLINE", "JSON_ARRAY"))
        self.assertEqual(payload["wait_timeout"], "0s")
        self.assertEqual(payload["row_limit"], 100)
        self.assertNotIn("token-1", json.dumps(result.evidence))

    def test_poll_refreshes_auth_and_succeeds(self):
        requests = []

        def handler(request):
            requests.append(request)
            if request.method == "POST":
                return httpx.Response(200, json={"statement_id": "statement-demo-1", "status": {"state": "PENDING"}})
            return httpx.Response(200, json=sql_success())

        clock = Clock()
        client = self.make_client(handler, clock=clock.monotonic, sleep=clock.sleep)
        result = client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1)
        self.assertEqual(len(result.evidence), 2)
        self.assertEqual(self.auth_calls, 2)
        self.assertNotEqual(requests[0].headers["authorization"], requests[1].headers["authorization"])

    def test_failed_canceled_closed_are_not_success(self):
        for state in ("FAILED", "CANCELED", "CLOSED"):
            with self.subTest(state=state):
                client = self.make_client(lambda request: httpx.Response(200, json={"statement_id": "s-1", "status": {"state": state}}))
                with self.assertRaisesRegex(DemoError, state):
                    client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1)

    def test_timeout_cancels_only_its_statement(self):
        requests = []

        def handler(request):
            requests.append(request)
            if request.url.path.endswith("/cancel"):
                return httpx.Response(204)
            return httpx.Response(200, json={"statement_id": "own-statement", "status": {"state": "RUNNING"}})

        clock = Clock()
        client = self.make_client(handler, clock=clock.monotonic, sleep=clock.sleep)
        with self.assertRaises(DemoError) as caught:
            client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1, timeout_seconds=1, poll_interval=0.5)
        self.assertTrue(caught.exception.evidence["cancel_requested"])
        self.assertEqual(requests[-1].url.path, "/api/2.0/sql/statements/own-statement/cancel")
        self.assertEqual(len(requests), 3)

    def test_poll_http_timeout_also_cancels(self):
        paths = []

        def handler(request):
            paths.append(request.url.path)
            if request.url.path.endswith("/cancel"):
                return httpx.Response(200, json={})
            if request.method == "GET":
                raise httpx.ReadTimeout("temporary network failure", request=request)
            return httpx.Response(200, json={"statement_id": "own-statement", "status": {"state": "PENDING"}})

        clock = Clock()
        client = self.make_client(handler, clock=clock.monotonic, sleep=clock.sleep)
        with self.assertRaises(DemoError) as caught:
            client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1)
        self.assertTrue(caught.exception.evidence["cancel_requested"])
        self.assertEqual(len(paths), 3)

    def test_max_poll_count_is_bounded_and_cancellation_failure_preserved(self):
        requests = []

        def handler(request):
            requests.append(request)
            if request.url.path.endswith("/cancel"):
                return httpx.Response(503, json={"message": "cannot cancel"})
            return httpx.Response(200, json={"statement_id": "own-statement", "status": {"state": "RUNNING"}})

        clock = Clock()
        client = self.make_client(handler, clock=clock.monotonic, sleep=clock.sleep)
        with self.assertRaises(DemoError) as caught:
            client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1, max_polls=2)
        self.assertEqual(len(requests), 4)
        self.assertFalse(caught.exception.evidence["cancel_requested"])
        self.assertEqual(caught.exception.evidence["cancel_error"]["http_status"], 503)

    def test_rejects_truncation_external_pages_and_wrong_rows(self):
        variants = []
        for key, value in (("truncated", True), ("truncated", None), ("total_chunk_count", 2), ("total_row_count", 2), ("format", "CSV"), ("disposition", "EXTERNAL_LINKS")):
            body = sql_success()
            body["manifest"][key] = value
            variants.append(body)
        for key, value in (("next_chunk_index", 1), ("next_chunk_internal_link", "/other"), ("external_links", [{"external_link": "https://example.invalid/secret"}]), ("row_count", 2)):
            body = sql_success()
            body["result"][key] = value
            variants.append(body)
        body = sql_success()
        body["manifest"]["chunks"] = None
        variants.append(body)
        for body in variants:
            with self.subTest(body=body):
                requests = []

                def handler(request):
                    requests.append(request)
                    return httpx.Response(200, json=body)

                client = self.make_client(handler)
                with self.assertRaises(DemoError):
                    client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1)
                self.assertEqual(len(requests), 1)

    def test_rejects_changed_statement_id(self):
        count = 0

        def handler(request):
            nonlocal count
            count += 1
            if request.url.path.endswith("/cancel"):
                self.assertIn("/own-statement/", request.url.path)
                return httpx.Response(200, json={})
            if count == 1:
                return httpx.Response(200, json={"statement_id": "own-statement", "status": {"state": "PENDING"}})
            return httpx.Response(200, json=sql_success())

        clock = Clock()
        client = self.make_client(handler, clock=clock.monotonic, sleep=clock.sleep)
        with self.assertRaisesRegex(DemoError, "otro statement_id"):
            client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1)
        self.assertEqual(count, 3)

    def test_model_http_error_has_safe_evidence_no_retry(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(429, headers={"retry-after": "60", "x-request-id": "r-429", "set-cookie": "unsafe"}, json={"error": "test-client-secret Bearer token-1", "access_token": "unsafe"})

        client = self.make_client(handler)
        with self.assertRaises(DemoError) as caught:
            client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="run-test", agent="revenue", max_tokens=32)
        self.assertEqual(len(requests), 1)
        self.assertEqual(caught.exception.evidence["http_status"], 429)
        serialized = json.dumps(caught.exception.evidence)
        for secret in ("test-client-secret", "token-1", "unsafe"):
            self.assertNotIn(secret, serialized)
        self.assertIn("[REDACTED]", serialized)

    def test_model_success_and_tags(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json={"id": "response-1", "choices": [{"message": {"content": "Análisis sintético"}, "finish_reason": "stop"}], "usage": {"total_tokens": 12}})

        client = self.make_client(handler, scopes=("ai-gateway",))
        result = client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="run-test", agent="revenue", timeout_seconds=6.0)
        self.assertEqual(result["model_response_id"], "response-1")
        self.assertEqual(requests[0].url.path, "/ai-gateway/mlflow/v1/chat/completions")
        self.assertEqual(json.loads(requests[0].headers["Databricks-Ai-Gateway-Request-Tags"])["run_id"], "run-test")
        self.assertEqual(self.config_kwargs["scopes"], ["ai-gateway"])
        self.assertEqual(requests[0].extensions["timeout"]["read"], 6.0)
        with self.assertRaisesRegex(DemoError, "operación sql"):
            client.execute_sql("SELECT 1", WAREHOUSE, expected_rows=1)

    def test_partial_filtered_or_unconfirmed_model_result_is_rejected(self):
        for reason in ("length", "content_filter", "tool_calls", None):
            with self.subTest(reason=reason):
                client = self.make_client(lambda request: httpx.Response(200, json={
                    "choices": [{"finish_reason": reason, "message": {"content": "Texto parcial"}}]
                }), scopes=("ai-gateway",))
                with self.assertRaisesRegex(DemoError, "respuesta completa"):
                    client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="truncated", agent="revenue")
                client.close()

    def test_explicit_user_auth_uses_its_factory_without_application_credentials(self):
        requests, config_calls = [], []
        auth_calls = 0

        def user_factory(**kwargs):
            config_calls.append(kwargs)

            def authenticate():
                nonlocal auth_calls
                auth_calls += 1
                return {"Authorization": f"Bearer user-token-{auth_calls}"}

            return SimpleNamespace(authenticate=authenticate)

        def handler(request):
            requests.append(request)
            if request.url.path.startswith("/api/2.0/sql/"):
                return httpx.Response(200, json=sql_success())
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "Resultado"}}]})

        with GatewayClient(
            HOST, auth_mode="azure-cli-user", tenant_id="test-tenant",
            config_factory=lambda **kwargs: self.fail("User mode must not invoke M2M"),
            user_config_factory=user_factory, transport=httpx.MockTransport(handler),
        ) as client:
            client.execute_sql("SELECT 42", WAREHOUSE, expected_rows=1)
            result = client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="user-run", agent="revenue")
            self.assertEqual(client.auth_mode, "azure-cli-user")
            self.assertEqual(client.identity_kind, "user")
            self.assertIsNone(client.client_id)
        self.assertEqual(config_calls, [{"host": HOST, "tenant_id": "test-tenant"}])
        self.assertEqual(auth_calls, 2)
        self.assertNotEqual(requests[0].headers["authorization"], requests[1].headers["authorization"])
        self.assertNotIn("user-token", json.dumps(result))

    def test_m2m_never_falls_back_to_user_when_credentials_missing(self):
        for credentials in ({}, {"client_id": "id"}, {"client_secret": "secret"}):
            with self.subTest(credentials=tuple(credentials)), self.assertRaisesRegex(DemoError, "client ID"):
                GatewayClient(
                    HOST, **credentials,
                    user_config_factory=lambda **kwargs: self.fail("No automatic user fallback"),
                )

    def test_user_operations_remain_locally_restricted(self):
        with GatewayClient(
            HOST, auth_mode="azure-cli-user", scopes=("ai-gateway",),
            user_config_factory=lambda **kwargs: SimpleNamespace(authenticate=lambda: {"Authorization": "Bearer user-token"}),
            transport=httpx.MockTransport(lambda request: self.fail("SQL is disabled locally")),
        ) as client:
            with self.assertRaisesRegex(DemoError, "operación sql"):
                client.execute_sql("SELECT 1", WAREHOUSE, expected_rows=1)

    def test_bad_auth_configuration_and_provider_errors_do_not_leak_values(self):
        private_value = "PRIVATE-CONFIG-VALUE"
        with self.assertRaises(DemoError) as caught:
            GatewayClient(HOST, auth_mode=private_value)
        self.assertNotIn(private_value, str(caught.exception))

        def broken_factory(**kwargs):
            raise ValueError(private_value)

        with self.assertRaises(DemoError) as caught:
            GatewayClient(HOST, auth_mode="azure-cli-user", user_config_factory=broken_factory)
        self.assertNotIn(private_value, str(caught.exception))

        def broken_auth():
            raise ValueError(private_value)

        with GatewayClient(
            HOST, auth_mode="azure-cli-user",
            user_config_factory=lambda **kwargs: SimpleNamespace(authenticate=broken_auth),
            transport=httpx.MockTransport(lambda request: self.fail("Authentication failed before HTTP")),
        ) as client:
            with self.assertRaises(DemoError) as caught:
                client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="run", agent="revenue")
        self.assertNotIn(private_value, str(caught.exception) + json.dumps(caught.exception.evidence))

    def test_model_timeout_is_validated_before_call(self):
        client = self.make_client(lambda request: self.fail("Invalid timeout must not send a request"))
        for timeout in (0, -1, 121, float("nan")):
            with self.subTest(timeout=timeout), self.assertRaises(DemoError):
                client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="run", agent="revenue", timeout_seconds=timeout)

    def test_no_redirect_following(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(307, headers={"location": "https://attacker.invalid/receive"})

        client = self.make_client(handler)
        with self.assertRaisesRegex(DemoError, "HTTP 307"):
            client.chat(SERVICE, [{"role": "user", "content": "OK"}], run_id="run", agent="revenue")
        self.assertEqual(len(requests), 1)

    def test_host_rejected_before_authentication(self):
        for host in ("http://demo.cloud.databricks.com", "https://localhost", "https://demo.cloud.databricks.com.attacker.invalid", "https://user@demo.cloud.databricks.com", "https://demo.cloud.databricks.com/a", "https://demo.cloud.databricks.com?x=1", "https://accounts.cloud.databricks.com", "https://127.0.0.1", "https://demo.cloud.databricks.com:8443"):
            with self.subTest(host=host), self.assertRaises(DemoError):
                validate_host(host)
        self.assertEqual(validate_host("https://adb-123.4.azuredatabricks.net/"), "https://adb-123.4.azuredatabricks.net")


if __name__ == "__main__":
    unittest.main()
