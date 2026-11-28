"""Offline fixtures, scenario validation and online flow using MockTransport."""

from __future__ import annotations

import copy
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gateway_client import DemoError, GatewayClient  # noqa: E402
from revenue_demo import (build_report, deterministic_summary, local_fixtures, main,
                         qualitative_recommendations, queries, validate_scenario)  # noqa: E402


ENV = {
    "REVENUE_DB_HOST": "https://demo.cloud.databricks.com",
    "REVENUE_DB_CLIENT_ID": "client-revenue",
    "REVENUE_DB_CLIENT_SECRET": "secret-revenue",
    "REVENUE_SQL_WAREHOUSE_ID": "0123456789abcdef",
}


def sql_response(result, statement_id):
    return {
        "statement_id": statement_id,
        "status": {"state": "SUCCEEDED"},
        "manifest": {
            "format": "JSON_ARRAY", "truncated": False, "total_chunk_count": 1,
            "total_row_count": len(result.rows),
            "schema": {"columns": result.columns, "column_count": len(result.columns)},
            "chunks": [{"chunk_index": 0, "row_offset": 0, "row_count": len(result.rows)}],
        },
        "result": {"chunk_index": 0, "row_offset": 0, "row_count": len(result.rows), "data_array": [[row[c["name"]] for c in result.columns] for row in result.rows]},
    }


class RevenueTests(unittest.TestCase):
    def test_offline_needs_no_credentials_and_never_instantiates_client(self):
        def forbidden(*args, **kwargs):
            self.fail("Offline must never initialize network/auth clients")

        report = build_report(offline=True, env={}, run_id="offline-test", client_factory=forbidden)
        self.assertEqual(report["network_calls"], 0)
        self.assertNotIn("model_result", report)
        self.assertEqual(report["mode"], "OFFLINE_SYNTHETIC_REQUEST_ONLY")
        request = report["request_to_send_online"]
        context = json.loads(request["messages"][1]["content"])["data"]
        self.assertIn("FIXTURES LOCALES", context["data_origin"])
        self.assertEqual(len(context["booking_weekly"]), 12)
        self.assertEqual(len(context["performance_weekly"]), 6)

    def test_fixtures_match_published_scenario(self):
        bookings, performance = local_fixtures()
        result = validate_scenario(bookings, performance)
        bahia = [r for r in result["performance_weekly"] if r["hotel"] == "Hotel Bahía"]
        self.assertEqual([r["ingresos_eur"] for r in bahia], ["112000", "98000"])
        self.assertEqual([r["ocupacion_pct"] for r in bahia], ["80", "70"])

    def test_validated_comparisons_cover_all_hotels_channels_and_totals(self):
        comparison = validate_scenario(*local_fixtures())["validated_comparison"]
        totals = {row["hotel"]: row for row in comparison["booking_by_hotel"]}
        expected_totals = {"Hotel Bahía": ("100", "95", "-5", "60000", "57000", "-3000"),
                           "Hotel Tramuntana": ("70", "73", "3", "42000", "43800", "1800"),
                           "Hotel Llevant": ("50", "56", "6", "30000", "33600", "3600")}
        for hotel, (before, after, delta, value_before, value_after, value_delta) in expected_totals.items():
            row = totals[hotel]
            self.assertEqual([row["reservas"][k] for k in ("before", "after", "delta")], [before, after, delta])
            self.assertEqual([row["valor_reservado_eur"][k] for k in ("before", "after", "delta")],
                             [value_before, value_after, value_delta])
        expected_channels = {("Hotel Bahía", "Directo"): ("40", "50", "10", "25"),
                             ("Hotel Bahía", "OTA"): ("60", "45", "-15", "-25"),
                             ("Hotel Tramuntana", "Directo"): ("30", "33", "3", "10"),
                             ("Hotel Tramuntana", "OTA"): ("40", "40", "0", "0"),
                             ("Hotel Llevant", "Directo"): ("20", "20", "0", "0"),
                             ("Hotel Llevant", "OTA"): ("30", "36", "6", "20")}
        for row in comparison["booking_by_hotel_channel"]:
            expected = expected_channels[(row["hotel"], row["canal"])]
            self.assertEqual(tuple(row["reservas"][k] for k in ("before", "after", "delta", "delta_pct")), expected)
            self.assertEqual(row["valor_reservado_eur"]["delta"], str(int(expected[2]) * 600))
        self.assertEqual(comparison["booking_total"]["reservas"],
                         {"before": "220", "after": "224", "delta": "4", "delta_pct": "1.82"})
        self.assertEqual(comparison["booking_total"]["valor_reservado_eur"],
                         {"before": "132000", "after": "134400", "delta": "2400", "delta_pct": "1.82"})

    def test_performance_comparison_distinguishes_percentage_points(self):
        rows = validate_scenario(*local_fixtures())["validated_comparison"]["performance_by_hotel"]
        bahia = next(row for row in rows if row["hotel"] == "Hotel Bahía")
        self.assertEqual(bahia["ingresos_eur"],
                         {"before": "112000", "after": "98000", "delta": "-14000", "delta_pct": "-12.5"})
        self.assertEqual(bahia["ocupacion_pct"], {"before": "80", "after": "70", "delta": "-10",
                         "delta_pct": "-12.5", "delta_unit": "percentage_points"})
        self.assertEqual(bahia["revpar_eur"]["delta"], "-20")
        for row in rows:
            self.assertEqual(row["adr_eur"]["delta"], "0")
            if row["hotel"] != "Hotel Bahía":
                self.assertTrue(all(row[field]["delta"] == "0"
                    for field in ("ingresos_eur", "revpar_eur", "ocupacion_pct")))

    def test_quantitative_output_is_rendered_from_validated_data(self):
        rendered = deterministic_summary(validate_scenario(*local_fixtures())["validated_comparison"])
        self.assertIn("| Hotel Bahía / total | 100 → 95; -5 (-5 %) | 60000 → 57000; -3000 (-5 %) |", rendered)
        self.assertIn("| Hotel Bahía / OTA | 60 → 45; -15 (-25 %) | 36000 → 27000; -9000 (-25 %) |", rendered)
        self.assertIn("112000 → 98000; -14000 (-12.5 %)", rendered)
        self.assertIn("80 % → 70 %; -10 puntos porcentuales", rendered)
        self.assertIn("160 → 140; -20 (-12.5 %)", rendered)
        self.assertIn("132000 → 134400; +2400 (+1.82 %)", rendered)

    def test_qualitative_narrative_rejects_quantities_and_unrequested_statements(self):
        good = "- Comprobar las condiciones del canal OTA del Hotel Bahía.\n- Revisar los criterios de registro."
        self.assertEqual(qualitative_recommendations(good), good)
        for text in ("- Comprobar 25 reservas.", "- Revisar dos reservas.", "- Analizar un aumento del cinco por ciento.",
                     "- Comprobar １２ reservas.", "El Hotel Bahía mejora.", "- Revisar el doble de reservas.",
                     "- Comprobar el % de ocupación.", "", "- Revisar cifras.\n" * 5):
            with self.subTest(text=text):
                self.assertIsNone(qualitative_recommendations(text))

    def test_invalid_narrative_is_discarded_without_losing_verified_report(self):
        bookings, performance = local_fixtures()
        class Client:
            client_id = "client-revenue"
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def execute_sql(self, query, *_args, **_kwargs):
                return bookings if "booking_weekly" in query else performance
            def chat(self, *_args, **_kwargs):
                return {"text": "- Comprobar el aumento de 999999 EUR.", "finish_reason": "stop", "usage_reported_by_response": {"total_tokens": 20}}
        report = build_report(offline=False, env=ENV, run_id="test", client_factory=lambda *_a, **_k: Client())
        result = report["model_result"]
        self.assertEqual(result["narrative_status"], "discarded")
        self.assertTrue(result["model_completed"])
        self.assertIn(report["deterministic_summary"], result["text"])
        self.assertNotIn("999999", json.dumps(report))
        self.assertEqual(result["usage_reported_by_response"]["total_tokens"], 20)

    def test_unavailable_model_retains_quantitative_output_with_explicit_status(self):
        bookings, performance = local_fixtures()
        class Client:
            client_id = "client-revenue"
            def __enter__(self): return self
            def __exit__(self, *_): pass
            def execute_sql(self, query, *_args, **_kwargs):
                return bookings if "booking_weekly" in query else performance
            def chat(self, *_args, **_kwargs):
                raise DemoError("Respuesta incompleta", evidence={"http_status": 200, "finish_reason": "length"})
        report = build_report(offline=False, env=ENV, run_id="test", client_factory=lambda *_a, **_k: Client())
        result = report["model_result"]
        self.assertFalse(result["model_completed"])
        self.assertEqual(result["narrative_status"], "discarded")
        self.assertIn("112000 → 98000", result["text"])
        self.assertNotIn("usage_reported_by_response", result)

    def test_bad_schema_values_duplicates_and_partial_days_fail_closed(self):
        mutations = [
            lambda b, p: b.rows[0].update(reservas=None),
            lambda b, p: b.rows[0].update(reservas="1.5"),
            lambda b, p: b.rows[0].update(valor_reservado_eur="NaN"),
            lambda b, p: b.rows[0].update(valor_reservado_eur="1"),
            lambda b, p: b.rows[0].update(semana="2026-12-01"),
            lambda b, p: b.rows.__setitem__(1, b.rows[0]),
            lambda b, p: p.rows[0].update(dias_con_vendidas="6"),
            lambda b, p: p.rows[0].update(fechas_distintas="6"),
            lambda b, p: p.rows[0].update(ocupacion_pct="81"),
            lambda b, p: b.columns[0].update(type_name="STRING"),
            lambda b, p: b.columns[0].update(name="unexpected"),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                bookings, performance = local_fixtures()
                mutate(bookings, performance)
                with self.assertRaises(DemoError):
                    validate_scenario(bookings, performance)

    def test_catalog_is_validated_before_interpolating_fixed_sql(self):
        with self.assertRaises(DemoError):
            queries("catalog; DROP TABLE x")
        with self.assertRaises(DemoError):
            build_report(offline=True, env={"REVENUE_MODEL_SERVICE": "other.ai.revenue_llm"}, run_id="offline")
        q1, q2 = queries("mallorca_hospitality")
        self.assertIn("booking_weekly", q1)
        self.assertIn("COUNT(DISTINCT performance_date)", q2)
        self.assertNotIn("current_date", q1 + q2)

    def test_online_runs_two_queries_then_one_model(self):
        requests = []
        bookings, performance = local_fixtures()

        def handler(request):
            requests.append(request)
            if request.url.path == "/api/2.0/sql/statements":
                query = json.loads(request.content)["statement"]
                return httpx.Response(200, json=sql_response(bookings if "booking_weekly" in query else performance, f"statement-{len(requests)}"))
            return httpx.Response(200, json={"id": "model-r1", "choices": [{"message": {"content": "Resumen observado de prueba"}, "finish_reason": "stop"}], "usage": {"total_tokens": 40}})

        def factory(*args, **kwargs):
            return GatewayClient(*args, **kwargs, transport=httpx.MockTransport(handler), config_factory=lambda **kw: SimpleNamespace(authenticate=lambda: {"Authorization": "Bearer mock-token"}))

        report = build_report(offline=False, env=ENV, run_id="online-test", client_factory=factory)
        self.assertEqual(len(requests), 3)
        self.assertEqual([r["rows"] for r in report["sql_evidence"]], [12, 6])
        self.assertEqual(report["model_result"]["model_response_id"], "model-r1")
        self.assertNotIn("secret-revenue", json.dumps(report))
        self.assertEqual(report["auth_mode"], "oauth-m2m")
        self.assertEqual(report["identity_kind"], "service_principal")
        self.assertEqual(report["requester_application_id"], "client-revenue")
        self.assertEqual(json.loads(requests[-1].content)["model"], "mallorca_hospitality.ai.revenue_llm")

    def test_user_mode_needs_host_and_warehouse_and_reports_shared_user_identity(self):
        env = {
            "MALLORCA_AUTH_MODE": "azure-cli-user",
            "REVENUE_DB_HOST": "https://adb-123.4.azuredatabricks.net",
            "REVENUE_SQL_WAREHOUSE_ID": "0123456789abcdef",
            "MALLORCA_AZURE_TENANT_ID": "test-tenant",
        }
        bookings, performance = local_fixtures()
        requests, client_calls = [], []

        def handler(request):
            requests.append(request)
            if request.url.path == "/api/2.0/sql/statements":
                query = json.loads(request.content)["statement"]
                return httpx.Response(200, json=sql_response(bookings if "booking_weekly" in query else performance, f"statement-{len(requests)}"))
            return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "Resultado de prueba"}}]})

        def factory(*args, **kwargs):
            client_calls.append((args, kwargs))
            return GatewayClient(
                *args, **kwargs, transport=httpx.MockTransport(handler),
                user_config_factory=lambda **config: SimpleNamespace(authenticate=lambda: {"Authorization": "Bearer user-token"}),
                config_factory=lambda **config: self.fail("M2M must not be configured in explicit user mode"),
            )

        report = build_report(offline=False, env=env, run_id="user-test", client_factory=factory)
        self.assertEqual(len(requests), 3)
        self.assertEqual(client_calls, [((env["REVENUE_DB_HOST"],), {
            "scopes": ("sql", "ai-gateway"), "auth_mode": "azure-cli-user", "tenant_id": "test-tenant",
        })])
        self.assertEqual(report["auth_mode"], "azure-cli-user")
        self.assertEqual(report["identity_kind"], "user")
        self.assertIn("comparten la identidad", report["identity_note"])
        self.assertIn("no está acotado", report["identity_note"])
        self.assertNotIn("requester_application_id", report)
        self.assertNotIn("user-token", json.dumps(report))

    def test_user_missing_environment_requires_no_application_credentials(self):
        with self.assertRaises(DemoError) as caught:
            build_report(offline=False, env={"MALLORCA_AUTH_MODE": "azure-cli-user"}, run_id="test")
        self.assertIn("REVENUE_DB_HOST", str(caught.exception))
        self.assertIn("REVENUE_SQL_WAREHOUSE_ID", str(caught.exception))
        self.assertNotIn("CLIENT_ID", str(caught.exception))
        self.assertNotIn("SECRET", str(caught.exception))

    def test_invalid_remote_data_prevents_model_call(self):
        bookings, performance = local_fixtures()
        bookings.rows[0]["reservas"] = "999"
        paths = []

        def handler(request):
            paths.append(request.url.path)
            self.assertEqual(request.url.path, "/api/2.0/sql/statements")
            query = json.loads(request.content)["statement"]
            return httpx.Response(200, json=sql_response(bookings if "booking_weekly" in query else performance, f"statement-{len(paths)}"))

        def factory(*args, **kwargs):
            return GatewayClient(*args, **kwargs, transport=httpx.MockTransport(handler), config_factory=lambda **kw: SimpleNamespace(authenticate=lambda: {"Authorization": "Bearer mock-token"}))

        with self.assertRaisesRegex(DemoError, "Reservas/importes"):
            build_report(offline=False, env=ENV, run_id="online-test", client_factory=factory)
        self.assertEqual(len(paths), 2)

    def test_help_exits_before_environment_or_credentials(self):
        with patch("revenue_demo.load_demo_environment", side_effect=AssertionError("help must not load credentials")), redirect_stdout(io.StringIO()) as output:
            with self.assertRaises(SystemExit) as caught:
                main(["--help"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("--offline", output.getvalue())

    def test_invalid_configuration_errors_do_not_expose_values(self):
        private_value = "PRIVATE-CONFIG-VALUE"
        with self.assertRaises(DemoError) as caught:
            build_report(offline=True, env={"MALLORCA_AUTH_MODE": private_value}, run_id="test")
        self.assertNotIn(private_value, str(caught.exception))
        with patch("revenue_demo.load_demo_environment", side_effect=ValueError(private_value)), redirect_stdout(io.StringIO()) as output:
            result = main(["--offline"])
        self.assertEqual(result, 1)
        report = json.loads(output.getvalue())
        self.assertEqual(report["status"], "FAILED")
        self.assertNotIn(private_value, output.getvalue())

    def test_missing_environment_names_are_reported_without_secrets(self):
        with self.assertRaisesRegex(DemoError, "REVENUE_DB_HOST"):
            build_report(offline=False, env={}, run_id="test")


if __name__ == "__main__":
    unittest.main()
