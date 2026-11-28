import asyncio
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime import ConfigurationError, Runtime, Settings
import check_booking_mcp


def environment(role='revenue'):
    return {
        'MALLORCA_AGENT_ROLE': role, 'KEY_VAULT_URL': 'https://mallorca-test.vault.azure.net',
        'DB_CLIENT_SECRET_NAME': role + '-db-secret',
        'REVENUE_DB_HOST': 'https://adb-123.1.azuredatabricks.net',
        'REVENUE_DB_CLIENT_ID': 'revenue-client', 'REVENUE_SQL_WAREHOUSE_ID': '0123456789abcdef',
        'ATENCION_DB_HOST': 'https://adb-123.1.azuredatabricks.net', 'ATENCION_DB_CLIENT_ID': 'attention-client',
    }


class SettingsTests(unittest.TestCase):
    def test_user_identity_is_rejected(self):
        env = environment()
        env['MALLORCA_AUTH_MODE'] = 'azure-cli-user'
        with self.assertRaises(ConfigurationError):
            Settings.from_env(env)

    def test_ambient_secrets_and_unrelated_settings_are_not_copied(self):
        env = environment()
        env['REVENUE_DB_CLIENT_SECRET'] = 'DO-NOT-COPY'
        env['DATABRICKS_TOKEN'] = 'DO-NOT-COPY'
        settings = Settings.from_env(env)
        self.assertNotIn('DO-NOT-COPY', repr(settings))
        self.assertNotIn('REVENUE_DB_CLIENT_SECRET', settings.values)
        self.assertNotIn('DATABRICKS_TOKEN', settings.values)
        env['REVENUE_DB_HOST'] = 'changed'
        self.assertNotEqual(settings.values['REVENUE_DB_HOST'], 'changed')

    def test_invalid_vault_origins_are_rejected(self):
        for vault in ['http://test.vault.azure.net', 'https://evil.example',
                      'https://test.vault.azure.net/secrets/x', 'https://user@test.vault.azure.net',
                      'https://test.vault.azure.net?x=y']:
            with self.subTest(vault=vault):
                env = environment()
                env['KEY_VAULT_URL'] = vault
                with self.assertRaises(ConfigurationError):
                    Settings.from_env(env)

    def test_service_cannot_cross_catalog(self):
        env = environment('atencion')
        env['MCP_SERVICE_NAME'] = 'other.ai.private'
        with self.assertRaises(ConfigurationError):
            Settings.from_env(env)


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_revenue_rejects_request_overrides_before_loading_secret(self):
        secret = Mock()
        runner = Mock()
        runtime = Runtime(Settings.from_env(environment()), secret_loader=secret, revenue_runner=runner)
        for payload in [{'sql': 'DROP TABLE x'}, {'model': 'other.ai.service'}, {'offline': True}, [], None]:
            status, body = await runtime.invoke(payload)
            self.assertEqual(status, 400)
            self.assertEqual(body['error'], 'INVALID_REQUEST')
        secret.assert_not_called()
        runner.assert_not_called()

    async def test_revenue_runs_online_with_cached_secret_and_isolated_ids(self):
        before = dict(os.environ)
        secret = Mock(return_value='PRIVATE-OAUTH')
        runner = Mock(return_value={'validation': 'real flow'})
        runtime = Runtime(Settings.from_env(environment()), secret_loader=secret, revenue_runner=runner)
        outputs = await asyncio.gather(*(runtime.invoke({}) for _ in range(3)))
        self.assertTrue(all(status == 200 for status, _ in outputs))
        self.assertEqual(len({body['run_id'] for _, body in outputs}), 3)
        secret.assert_called_once()
        self.assertEqual(runner.call_count, 3)
        self.assertFalse(runner.call_args.kwargs['offline'])
        self.assertEqual(runner.call_args.kwargs['env']['REVENUE_DB_CLIENT_SECRET'], 'PRIVATE-OAUTH')
        self.assertEqual(dict(os.environ), before)
        self.assertNotIn('PRIVATE-OAUTH', repr(runtime))

    async def test_credential_failure_is_redacted_and_does_not_run_model(self):
        runner = Mock()
        runtime = Runtime(Settings.from_env(environment()),
                          secret_loader=Mock(side_effect=RuntimeError('secret=PRIVATE-OAUTH')),
                          revenue_runner=runner)
        status, body = await runtime.invoke({})
        self.assertEqual(status, 502)
        self.assertNotIn('PRIVATE-OAUTH', str(body))
        runner.assert_not_called()

    async def test_attention_requires_closed_valid_input(self):
        secret = Mock()
        runtime = Runtime(Settings.from_env(environment('atencion')), secret_loader=secret)
        for payload in [{}, {'booking_id': '1', 'request': 42},
                        {'booking_id': '1', 'request': 'a', 'url': 'https://evil.example'},
                        {'booking_id': '\n', 'request': 'a'}, {'booking_id': '1', 'request': ' '}]:
            status, _ = await runtime.invoke(payload)
            self.assertEqual(status, 400)
        secret.assert_not_called()

    async def test_attention_preserves_gateway_services_and_returns_review_required(self):
        factory = Mock(return_value=object())
        runner = AsyncMock(return_value=(check_booking_mcp.synthetic_conditions('900020001'), 'Borrador'))
        runtime = Runtime(Settings.from_env(environment('atencion')), secret_loader=lambda _: 'PRIVATE-OAUTH',
                          attention_runner=runner, attention_factory=factory)
        status, body = await runtime.invoke({'booking_id': '900020001', 'request': 'Cambiar fechas'})
        self.assertEqual(status, 200)
        self.assertTrue(body['human_review_required'])
        self.assertEqual(runner.call_args.kwargs['service'], 'mallorca_hospitality.ai.condiciones_mcp')
        self.assertEqual(runner.call_args.kwargs['model'], 'mallorca_hospitality.ai.atencion_llm')
        self.assertEqual(factory.call_args.args[0]['AGENT_DB_CLIENT_SECRET'], 'PRIVATE-OAUTH')

    async def test_mcp_failure_returns_failure_not_a_draft(self):
        runner = AsyncMock(side_effect=check_booking_mcp.DemoError('MCP_CONTRACT'))
        runtime = Runtime(Settings.from_env(environment('atencion')), secret_loader=lambda _: 'PRIVATE-OAUTH',
                          attention_runner=runner, attention_factory=Mock())
        status, body = await runtime.invoke({'booking_id': '1', 'request': 'Cambiar fechas'})
        self.assertEqual(status, 502)
        self.assertEqual(body['error'], 'MCP_CONTRACT')
        self.assertNotIn('draft', body)


if __name__ == '__main__':
    unittest.main()
