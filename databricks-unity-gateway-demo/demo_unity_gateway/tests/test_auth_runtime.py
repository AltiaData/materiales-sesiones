"""Pruebas de autenticación sin red ni acceso a archivos .env reales."""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch
import os
import sys
import traceback
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import auth_runtime as auth

HOSTNAME = "adb-1234567890123456.7.azuredatabricks.net"
HOST = "https://" + HOSTNAME
WAREHOUSE = "0123456789abcdef"
HTTP_PATH = "/sql/1.0/warehouses/" + WAREHOUSE
TENANT = "12345678-1234-1234-1234-123456789abc"
SENTINEL = "FAKE_SECRET_FOR_OFFLINE_TEST_ONLY"


def infrastructure(**overrides):
    values = {"DATABRICKS_SERVER_HOSTNAME": HOSTNAME, "DATABRICKS_HTTP_PATH": HTTP_PATH}
    values.update(overrides)
    return values


class FakeAzureCredential:
    def __init__(self, *effects):
        self.effects, self.calls = list(effects), []

    def get_token(self, *scopes, **kwargs):
        self.calls.append((scopes, kwargs))
        if not self.effects:
            raise AssertionError("Solicitud de token no esperada por la prueba.")
        value = self.effects.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value


class RuntimeAuthTests(unittest.TestCase):
    def setUp(self):
        # No heredar rutas ni credenciales de la máquina del usuario.
        env_patch = patch.dict(os.environ, {}, clear=True)
        env_patch.start()
        self.addCleanup(env_patch.stop)
        network_patch = patch(
            "socket.create_connection",
            side_effect=AssertionError("Estas pruebas no permiten red."),
        )
        network_patch.start()
        self.addCleanup(network_patch.stop)

    def assert_safe_error(self, call):
        with self.assertRaises(auth.RuntimeAuthError) as raised:
            call()
        error = raised.exception
        self.assertNotIn(SENTINEL, str(error))
        self.assertNotIn(SENTINEL, repr(error))
        formatted = "".join(traceback.format_exception(type(error), error, error.__traceback__))
        self.assertNotIn(SENTINEL, formatted)
        return error

    def test_source_mapping_is_an_exact_infrastructure_whitelist(self):
        result = auth.source_mapping(infrastructure(
            DATABRICKS_TOKEN=SENTINEL, DATABRICKS_CLIENT_SECRET=SENTINEL,
            DATABRICKS_CLIENT_ID="source-application", DATABRICKS_CATALOG="catalogo_ajeno",
            DATABRICKS_SCHEMA="esquema_ajeno", MALLORCA_CATALOG="catalogo_ajeno",
            MALLORCA_AUTH_MODE="invalid-source-mode", REVENUE_DB_CLIENT_SECRET=SENTINEL,
            BACKEND_DB_CLIENT_SECRET=SENTINEL, AGENT_DB_CLIENT_SECRET=SENTINEL,
        ))
        self.assertEqual(result, {
            "REVENUE_DB_HOST": HOST, "AGENT_DB_HOST": HOST, "BACKEND_DB_HOST": HOST,
            "REVENUE_SQL_WAREHOUSE_ID": WAREHOUSE, "BACKEND_SQL_HTTP_PATH": HTTP_PATH,
        })
        for value in (SENTINEL, "catalogo_ajeno", "source-application"):
            self.assertNotIn(value, repr(result))

    def test_valid_hosts_are_normalized(self):
        for value in (HOST, HOST + "/", HOST + ":443", HOST + ":443/"):
            with self.subTest(value=value):
                self.assertEqual(auth.azure_workspace_host(value), HOST)
        self.assertEqual(auth.source_mapping(infrastructure(
            DATABRICKS_SERVER_HOSTNAME=HOST
        ))["REVENUE_DB_HOST"], HOST)

    def test_invalid_host_origins_are_rejected_without_echo(self):
        values = (
            "http://" + HOSTNAME, "https://example.com", HOST + ".evil.example",
            "https://accounts.azuredatabricks.net", "https://" + SENTINEL + "@" + HOSTNAME,
            "https://user:" + SENTINEL + "@" + HOSTNAME, HOST + "/workspace",
            HOST + "?token=" + SENTINEL, HOST + "#" + SENTINEL, HOST + ":8443",
            HOST + ":invalid", " " + HOST, HOST + "\n", "", None,
        )
        for index, value in enumerate(values):
            with self.subTest(index=index):
                self.assert_safe_error(lambda value=value: auth.azure_workspace_host(value))

    def test_invalid_dns_labels_are_rejected(self):
        for value in (
            "https://bad..azuredatabricks.net", "https://.azuredatabricks.net",
            "https://-bad.azuredatabricks.net", "https://bad-.azuredatabricks.net",
        ):
            with self.subTest(value=value):
                self.assert_safe_error(lambda value=value: auth.azure_workspace_host(value))

    def test_invalid_warehouse_paths_are_rejected(self):
        paths = (
            "", None, WAREHOUSE, "/sql/1.0/warehouses/short",
            "/sql/1.0/warehouses/0123456789abcdeg",
            "/sql/1.0/warehouses/0123456789abcdef0", HTTP_PATH + "/",
            HTTP_PATH + "?token=" + SENTINEL, "/sql/protocolv1/o/123/" + WAREHOUSE,
            "/sql/1.0/warehouses/" + SENTINEL,
        )
        for index, path in enumerate(paths):
            with self.subTest(index=index):
                self.assert_safe_error(lambda path=path: auth.source_mapping(
                    infrastructure(DATABRICKS_HTTP_PATH=path)
                ))

    def test_uppercase_warehouse_id_is_valid(self):
        path = "/sql/1.0/warehouses/0123456789ABCDEF"
        mapped = auth.source_mapping(infrastructure(DATABRICKS_HTTP_PATH=path))
        self.assertEqual(mapped["REVENUE_SQL_WAREHOUSE_ID"], "0123456789ABCDEF")
        self.assertEqual(mapped["BACKEND_SQL_HTTP_PATH"], path)

    def test_auth_mode_defaults_and_explicit_modes(self):
        self.assertEqual(auth.get_auth_mode({}), auth.M2M_MODE)
        for value in (auth.M2M_MODE, auth.USER_MODE):
            self.assertEqual(auth.get_auth_mode({"MALLORCA_AUTH_MODE": value}), value)

    def test_invalid_auth_modes_are_rejected_without_echo(self):
        for index, value in enumerate(("", "azure-cli", "all-apis", SENTINEL, None)):
            with self.subTest(index=index):
                self.assert_safe_error(lambda value=value: auth.get_auth_mode(
                    {"MALLORCA_AUTH_MODE": value}
                ))

    def test_environment_then_local_then_source_precedence(self):
        with TemporaryDirectory(prefix="mallorca-auth-fixture-") as directory:
            folder = Path(directory)
            source, local = folder / "source.env", folder / "local.env"
            source.write_text(
                f"DATABRICKS_SERVER_HOSTNAME={HOSTNAME}\nDATABRICKS_HTTP_PATH={HTTP_PATH}\n"
                f"DATABRICKS_TOKEN={SENTINEL}\nDATABRICKS_CLIENT_SECRET={SENTINEL}\n"
                "DATABRICKS_CATALOG=catalogo_ajeno\nMALLORCA_CATALOG=catalogo_ajeno\n"
                "DATABRICKS_CLIENT_ID=source-application\n", encoding="utf-8-sig",
            )
            local.write_text(
                f'MALLORCA_SOURCE_ENV="{source.as_posix()}"\n'
                f"MALLORCA_AUTH_MODE={auth.USER_MODE}\n"
                "REVENUE_DB_HOST=https://local.azuredatabricks.net\n"
                "AGENT_DB_HOST=https://local-agent.azuredatabricks.net\n"
                "MALLORCA_CATALOG=mallorca_hospitality\n", encoding="utf-8",
            )
            os.environ["REVENUE_DB_HOST"] = "https://process.azuredatabricks.net"
            os.environ["REVENUE_SQL_WAREHOUSE_ID"] = "fedcba9876543210"
            auth.load_demo_environment(local)
            self.assertEqual(os.environ["REVENUE_DB_HOST"], "https://process.azuredatabricks.net")
            self.assertEqual(os.environ["AGENT_DB_HOST"], "https://local-agent.azuredatabricks.net")
            self.assertEqual(os.environ["BACKEND_DB_HOST"], HOST)
            self.assertEqual(os.environ["REVENUE_SQL_WAREHOUSE_ID"], "fedcba9876543210")
            self.assertEqual(os.environ["BACKEND_SQL_HTTP_PATH"], HTTP_PATH)
            self.assertEqual(os.environ["MALLORCA_AUTH_MODE"], auth.USER_MODE)
            self.assertEqual(os.environ["MALLORCA_CATALOG"], "mallorca_hospitality")
            for name in ("DATABRICKS_TOKEN", "DATABRICKS_CLIENT_SECRET",
                         "DATABRICKS_CATALOG", "DATABRICKS_CLIENT_ID"):
                self.assertNotIn(name, os.environ)
            self.assertNotIn(SENTINEL, repr(dict(os.environ)))

    def test_source_path_from_process_wins_over_local_path(self):
        with TemporaryDirectory(prefix="mallorca-auth-fixture-") as directory:
            folder = Path(directory)
            source, local = folder / "source.env", folder / "local.env"
            source.write_text(
                f"DATABRICKS_SERVER_HOSTNAME={HOSTNAME}\nDATABRICKS_HTTP_PATH={HTTP_PATH}\n",
                encoding="utf-8",
            )
            local.write_text('MALLORCA_SOURCE_ENV="must-not-be-read.env"\n', encoding="utf-8")
            os.environ["MALLORCA_SOURCE_ENV"] = str(source)
            auth.load_demo_environment(local)
            self.assertEqual(os.environ["BACKEND_DB_HOST"], HOST)
            self.assertEqual(os.environ["MALLORCA_SOURCE_ENV"], str(source))

    def test_no_source_does_not_attempt_to_read_one(self):
        with patch.object(auth, "load_dotenv", return_value=False) as load_local:
            with patch.object(auth, "dotenv_values") as read_source:
                local = Path("offline-placeholder.env")
                auth.load_demo_environment(local)
                load_local.assert_called_once_with(local, override=False)
                read_source.assert_not_called()

    def test_invalid_mode_stops_before_source_read(self):
        os.environ["MALLORCA_AUTH_MODE"] = SENTINEL
        os.environ["MALLORCA_SOURCE_ENV"] = "must-not-be-read.env"
        with patch.object(auth, "load_dotenv", return_value=False):
            with patch.object(auth, "dotenv_values") as read_source:
                self.assert_safe_error(lambda: auth.load_demo_environment(Path("offline.env")))
                read_source.assert_not_called()

    def test_source_interpolation_is_disabled(self):
        with TemporaryDirectory(prefix="mallorca-auth-fixture-") as directory:
            folder = Path(directory)
            source, local = folder / "source.env", folder / "local.env"
            source.write_text(
                f"DATABRICKS_SERVER_HOSTNAME={HOSTNAME}\n"
                + "DATABRICKS_HTTP_PATH=" + chr(36) + "{WAREHOUSE_PATH_FIXTURE}\n",
                encoding="utf-8",
            )
            local.write_text(f'MALLORCA_SOURCE_ENV="{source.as_posix()}"\n', encoding="utf-8")
            os.environ["WAREHOUSE_PATH_FIXTURE"] = HTTP_PATH
            self.assert_safe_error(lambda: auth.load_demo_environment(local))
            self.assertNotIn("BACKEND_SQL_HTTP_PATH", os.environ)

    def test_missing_source_error_does_not_disclose_path(self):
        with TemporaryDirectory(prefix="mallorca-auth-fixture-") as directory:
            local = Path(directory) / "local.env"
            missing = Path(directory) / (SENTINEL + ".env")
            local.write_text(f'MALLORCA_SOURCE_ENV="{missing.as_posix()}"\n', encoding="utf-8")
            self.assert_safe_error(lambda: auth.load_demo_environment(local))

    def test_source_read_exception_is_sanitized(self):
        os.environ["MALLORCA_SOURCE_ENV"] = "offline-fixture.env"
        with patch.object(auth, "load_dotenv", return_value=False):
            with patch.object(auth.Path, "is_file", return_value=True):
                with patch.object(auth, "dotenv_values", side_effect=OSError(SENTINEL)):
                    self.assert_safe_error(lambda: auth.load_demo_environment(Path("offline.env")))

    def test_token_is_reused_and_refreshed_at_five_minute_boundary(self):
        now = [100.0]
        credential = FakeAzureCredential(
            SimpleNamespace(token="first-fixture-token", expires_on=1000),
            SimpleNamespace(token="second-fixture-token", expires_on=2000),
        )
        headers = auth.InMemoryAzureHeaders(TENANT, credential=credential, clock=lambda: now[0])
        self.assertEqual(credential.calls, [])
        with patch("builtins.open", side_effect=AssertionError("No se permite persistir tokens.")):
            self.assertEqual(headers(), {"Authorization": "Bearer first-fixture-token"})
            now[0] = 699
            self.assertEqual(headers(), {"Authorization": "Bearer first-fixture-token"})
            self.assertEqual(len(credential.calls), 1)
            now[0] = 700
            self.assertEqual(headers(), {"Authorization": "Bearer second-fixture-token"})
            self.assertEqual(len(credential.calls), 2)
        self.assertTrue(all(call == ((auth.DATABRICKS_AAD_SCOPE,), {}) for call in credential.calls))
        self.assertNotIn("first-fixture-token", repr(headers))
        self.assertNotIn("second-fixture-token", repr(headers))

    def test_concurrent_requests_share_one_in_memory_token(self):
        credential = FakeAzureCredential(SimpleNamespace(token="thread-fixture-token", expires_on=1000))
        headers = auth.InMemoryAzureHeaders(TENANT, credential=credential, clock=lambda: 100)
        with ThreadPoolExecutor(max_workers=8) as executor:
            results = list(executor.map(lambda _: headers(), range(16)))
        self.assertEqual(len(credential.calls), 1)
        self.assertTrue(all(value == {"Authorization": "Bearer thread-fixture-token"} for value in results))

    def test_failed_refresh_never_returns_cached_token(self):
        now = [100.0]
        credential = FakeAzureCredential(
            SimpleNamespace(token="old-fixture-token", expires_on=1000),
            RuntimeError(SENTINEL),
            SimpleNamespace(token="new-fixture-token", expires_on=2000),
        )
        headers = auth.InMemoryAzureHeaders(TENANT, credential=credential, clock=lambda: now[0])
        self.assertEqual(headers()["Authorization"], "Bearer old-fixture-token")
        now[0] = 800
        self.assert_safe_error(headers)
        self.assertEqual(headers()["Authorization"], "Bearer new-fixture-token")
        self.assertEqual(len(credential.calls), 3)

    def test_invalid_token_response_is_sanitized(self):
        for token in (
            SimpleNamespace(token="", expires_on=1000),
            SimpleNamespace(token=SENTINEL, expires_on=130),
            SimpleNamespace(token=SENTINEL, expires_on=99),
            SimpleNamespace(token=SENTINEL),
        ):
            headers = auth.InMemoryAzureHeaders(
                TENANT, credential=FakeAzureCredential(token), clock=lambda: 100
            )
            self.assert_safe_error(headers)

    def test_credential_failure_and_repr_do_not_disclose_tokens(self):
        headers = auth.InMemoryAzureHeaders(
            TENANT, credential=FakeAzureCredential(RuntimeError(SENTINEL)), clock=lambda: 100
        )
        self.assert_safe_error(headers)
        self.assertNotIn(SENTINEL, repr(headers))

    def test_invalid_tenant_is_rejected(self):
        for index, value in enumerate(("", SENTINEL, "------------------------------------")):
            with self.subTest(index=index):
                self.assert_safe_error(lambda value=value: auth.InMemoryAzureHeaders(
                    value, credential=FakeAzureCredential(), clock=lambda: 100
                ))

    def test_user_config_uses_fake_provider_and_empty_secret_fields(self):
        fake_provider, fake_config = Mock(name="fake-provider"), object()
        with patch.object(auth, "InMemoryAzureHeaders", return_value=fake_provider) as provider:
            with patch.object(auth, "Config", return_value=fake_config) as constructor:
                self.assertIs(auth.create_user_config(HOST + "/", TENANT), fake_config)
                provider.assert_called_once_with(TENANT)
                values = constructor.call_args.kwargs
                self.assertEqual(values["host"], HOST)
                self.assertEqual(values["auth_type"], "azure-cli-identity")
                self.assertEqual(values["config_file"], os.devnull)
                self.assertTrue(values["disable_async_token_refresh"])
                for name in ("token", "client_id", "client_secret", "profile", "group_id"):
                    self.assertEqual(values[name], "")

    def test_config_constructor_exception_is_sanitized(self):
        with patch.object(auth, "InMemoryAzureHeaders", return_value=Mock()):
            with patch.object(auth, "Config", side_effect=RuntimeError(SENTINEL)):
                self.assert_safe_error(lambda: auth.create_user_config(HOST, TENANT))


if __name__ == "__main__":
    unittest.main()
