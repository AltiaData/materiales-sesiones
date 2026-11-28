import asyncio
import json
import sys
import unittest
import uuid
from pathlib import Path
from starlette.testclient import TestClient
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import RevenueRuntime, create_app, runtime_values


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    async def test_valid_request_uses_fixed_runner_and_native_identity(self):
        seen = {}
        def runner(**kw):
            seen.update(kw)
            return {'run_id': kw['run_id'], 'deterministic_summary': 'checked'}
        runtime = RevenueRuntime(runner=runner, configuration=lambda: {'native': 'identity'})
        request_id = str(uuid.uuid4())
        result = await runtime.invoke(request_id)
        self.assertEqual(result['status'], 200)
        self.assertFalse(seen['offline'])
        self.assertEqual(seen['env'], {'native': 'identity'})
        self.assertEqual(result['request_id'], request_id)
        self.assertEqual(result['runtime'], 'databricks_apps')
        self.assertIsNone(result['session_id'])
        self.assertEqual(result['body']['run_id'], result['invocation_id'])

    async def test_invalid_correlation_never_runs(self):
        runtime = RevenueRuntime(runner=lambda **kw: self.fail('must not run'))
        for value in ['not-uuid', None, 123, {'sql': 'SELECT 1'}]:
            self.assertEqual((await runtime.invoke(value))['status'], 400)

    async def test_error_does_not_disclose_credentials(self):
        def fail(**kw):
            raise RuntimeError('secret-value')
        result = await RevenueRuntime(runner=fail, configuration=lambda: {}).invoke(str(uuid.uuid4()))
        self.assertEqual(result['status'], 502)
        self.assertNotIn('secret-value', str(result))


class ConfigTests(unittest.TestCase):
    def test_native_credentials_mapped_only_from_environment(self):
        values = runtime_values({'DATABRICKS_HOST': 'https://example.azuredatabricks.net',
            'DATABRICKS_CLIENT_ID': 'app-identity', 'DATABRICKS_CLIENT_SECRET': 'native-secret',
            'REVENUE_SQL_WAREHOUSE_ID': 'warehouse', 'MALLORCA_AUTH_MODE': 'azure-cli-user'})
        self.assertEqual(values['REVENUE_DB_CLIENT_ID'], 'app-identity')
        self.assertEqual(values['MALLORCA_AUTH_MODE'], 'oauth-m2m')

    def test_native_hostname_without_scheme_is_normalized(self):
        values = runtime_values({'DATABRICKS_HOST': 'adb-123.14.azuredatabricks.net',
            'DATABRICKS_CLIENT_ID': 'app-identity', 'DATABRICKS_CLIENT_SECRET': 'native-secret',
            'REVENUE_SQL_WAREHOUSE_ID': 'warehouse'})
        self.assertEqual(values['REVENUE_DB_HOST'], 'https://adb-123.14.azuredatabricks.net')

    def test_health_does_not_acquire_credentials(self):
        with TestClient(create_app()) as client:
            self.assertEqual(client.get('/api/healthz').json()['runtime'], 'databricks_apps')

    def test_mcp_protocol_exposes_only_fixed_revenue_tool(self):
        runtime = RevenueRuntime(runner=lambda **kw: {'run_id': kw['run_id']}, configuration=lambda: {})
        with TestClient(create_app(runtime=runtime), base_url='http://localhost:8000') as client:
            headers = {'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json'}
            response = client.post('/api/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 1,
                'method': 'initialize', 'params': {'protocolVersion': '2025-03-26', 'capabilities': {},
                    'clientInfo': {'name': 'test', 'version': '1'}}})
            self.assertEqual(response.status_code, 200)
            response = client.post('/api/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 2,
                'method': 'tools/list', 'params': {}})
            self.assertEqual([t['name'] for t in response.json()['result']['tools']], ['ejecutar_revenue'])
            request_id = str(uuid.uuid4())
            response = client.post('/api/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 3,
                'method': 'tools/call', 'params': {'name': 'ejecutar_revenue', 'arguments': {'request_id': request_id}}})
            tool_result = response.json()['result']
            result = tool_result.get('structuredContent') or json.loads(tool_result['content'][0]['text'])
            self.assertEqual(result['status'], 200)
            self.assertEqual(result['request_id'], request_id)

    def test_mcp_rejects_unexpected_host(self):
        with TestClient(create_app()) as client:
            response = client.post('/api/mcp', headers={'Accept': 'application/json, text/event-stream'},
                json={'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list'})
            self.assertEqual(response.status_code, 421)


if __name__ == '__main__':
    unittest.main()
