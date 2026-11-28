"""Bounded direct-runtime acceptance. Gateway acceptance is run separately."""
import json
import os
from pathlib import Path
import sys
import uuid

import httpx
from databricks.sdk.core import Config, oauth_service_principal

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from test_foundry_remote import CASES, sanitized, validate_body

HOST = 'https://adb-7405608238709314.14.azuredatabricks.net'
APP = 'https://mcp-mallorca-revenue-7405608238709314.14.azure.databricksapps.com'
OUT = ROOT / '.local/hybrid/revenue'


def headers(identity):
    config = Config(host=HOST, client_id=identity['client_id'], client_secret=identity['client_secret'],
        auth_type='oauth-m2m', credentials_strategy=oauth_service_principal, scopes=['all-apis'],
        config_file=os.devnull, profile='', token='', disable_async_token_refresh=True)
    return config.authenticate()


def main():
    secrets = json.loads((ROOT / '.local/databricks-secrets/hybrid.json').read_text())
    results = []
    with httpx.Client(timeout=220, trust_env=False, follow_redirects=False) as client:
        response = client.get(APP + '/api/healthz', timeout=30)
        results.append({'case': 'anonymous-denied', 'http': response.status_code, 'passed': response.status_code in (401, 403)})
        response = client.get(APP + '/api/healthz', headers=headers(secrets['portal']), timeout=30)
        results.append({'case': 'portal-direct-denied', 'http': response.status_code, 'passed': response.status_code in (401, 403)})
        client.headers.update(headers(secrets['revenue_connection']))
        client.headers.update({'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json'})
        response = client.get(APP + '/api/healthz', timeout=30)
        results.append({'case': 'gateway-connection-health', 'http': response.status_code,
                        'passed': response.status_code == 200 and response.json()['runtime'] == 'databricks_apps'})
        response = client.post(APP + '/api/mcp', json={'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
            'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'acceptance', 'version': '1'}}}, timeout=30)
        results.append({'case': 'initialize', 'http': response.status_code, 'passed': response.status_code == 200})
        response = client.post(APP + '/api/mcp', json={'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list', 'params': {}}, timeout=30)
        payload = response.json()
        results.append({'case': 'tools-list', 'http': response.status_code,
            'passed': response.status_code == 200 and [t['name'] for t in payload.get('result', {}).get('tools', [])] == ['ejecutar_revenue']})
        request_id = str(uuid.uuid4())
        response = client.post(APP + '/api/mcp', json={'jsonrpc': '2.0', 'id': 3, 'method': 'tools/call',
            'params': {'name': 'ejecutar_revenue', 'arguments': {'request_id': request_id}}})
        tool = response.json().get('result', {})
        result = tool.get('structuredContent') or json.loads(tool.get('content', [{}])[0].get('text', '{}'))
        failures = validate_body(CASES[0], result.get('status'), result.get('body'))
        if result.get('request_id') != request_id or result.get('runtime') != 'databricks_apps':
            failures.append('Unexpected correlation/runtime')
        results.append({'case': 'real-revenue', 'http': response.status_code, 'passed': not failures, 'failures': failures})
        (OUT / 'revenue-response.json').write_text(json.dumps(sanitized(result), ensure_ascii=False, indent=2), encoding='utf-8')
    summary = {'passed': sum(r['passed'] for r in results), 'total': len(results), 'results': results}
    (OUT / 'smoke.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary))
    return int(summary['passed'] != summary['total'])


if __name__ == '__main__':
    sys.exit(main())
