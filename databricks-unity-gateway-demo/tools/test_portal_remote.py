"""Exercise the deployed portal using the current Azure CLI identity; never store tokens."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import httpx
from azure.identity import AzureCliCredential
from test_foundry_remote import CASES, validate_body, sanitized

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = 'https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io'
TENANT = '6d20de0d-7ad9-4987-a70d-4f3e06b8194a'
CLIENT = '25eb0767-4539-4d2d-94bb-6ddf4b7ce071'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', default=ORIGIN, choices=[ORIGIN])
    args = parser.parse_args()
    directory = ROOT / 'runs' / ('portal-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    directory.mkdir(parents=True, exist_ok=False)
    records = []

    def record(name, response, expected, extra=(), save_body=True):
        failures = list(extra)
        if response.status_code != expected:
            failures.append(f'HTTP expected={expected} observed={response.status_code}')
        data = response.json() if 'application/json' in response.headers.get('content-type', '') else None
        item = {'name': name, 'http_status': response.status_code, 'passed': not failures, 'failures': failures}
        if save_body:
            item['body'] = data
        records.append(item)
        (directory / (name + '.json')).write_text(json.dumps(sanitized(item), ensure_ascii=False, indent=2), encoding='utf-8')
        print(name, 'PASS' if item['passed'] else 'FAIL', response.status_code, flush=True)

    with httpx.Client(base_url=args.origin, timeout=250, follow_redirects=False, trust_env=False) as client:
        response = client.get('/', timeout=30)
        record('public-ui', response, 200, [] if 'Content-Security-Policy' in response.headers and 'ALTIA' in response.text else ['Missing UI/security headers'], False)
        record('health', client.get('/healthz'), 200)
        response = client.get('/api/config')
        record('public-config', response, 200, [] if response.json().get('client_id') == CLIENT else ['Wrong public config'])
        record('anonymous-denied', client.post('/api/invoke/revenue', json={}), 401)
        record('invalid-token-denied', client.get('/api/me', headers={'Authorization': 'Bearer invalid'}), 401)
        credential = AzureCliCredential(tenant_id=TENANT)
        token = credential.get_token('api://' + CLIENT + '/.default').token
        client.headers['Authorization'] = 'Bearer ' + token
        record('authorized-identity', client.get('/api/me'), 200)
        record('cross-origin-denied', client.post('/api/invoke/revenue', json={}, headers={'Origin': 'https://invalid.example'}), 403)
        record('session-override-denied', client.post('/api/invoke/revenue', json={'session_id': 'other'}), 400)
        record('unknown-agent-denied', client.post('/api/invoke/other', json={}), 404)
        record('invalid-attention-denied', client.post('/api/invoke/atencion', json={'booking_id': 'SELECT 1', 'request': 'Cambiar'}), 400)
        sessions = set()
        for case in CASES[:4]:
            response = client.post('/api/invoke/' + case.agent, json=case.payload, headers={'Origin': args.origin})
            result = response.json()
            failures = validate_body(case, response.status_code, result.get('body'))
            expected_runtime='databricks_apps' if case.agent=='revenue' else 'microsoft_foundry'
            if result.get('runtime')!=expected_runtime:failures.append('Incorrect agent runtime')
            gateway=result.get('gateway',{})
            if (gateway.get('route')!='unity_gateway_mcp' or
                    gateway.get('service')!='mallorca_hospitality.ai.'+case.agent+'_agent_mcp'
                    or not gateway.get('requests')):
                failures.append('Missing observed Unity Gateway route')
            if case.agent=='atencion':
                session = result.get('session_id')
                if not session or session in sessions:failures.append('Missing or reused Foundry session')
                sessions.add(session)
                if result.get('session_cleanup') != 'stopped':failures.append('Foundry session stop not confirmed')
            elif result.get('session_id') is not None or result.get('session_cleanup')!='not_applicable':
                failures.append('Revenue must execute in Databricks Apps without a Foundry session')
            if not result.get('invocation_id') or not result.get('request_id'):
                failures.append('Missing correlation identifiers')
            record(case.name, response, case.expected_status, failures)
    summary = {'origin': args.origin, 'tested_at_utc': datetime.now(timezone.utc).isoformat(),
               'passed': sum(r['passed'] for r in records), 'total': len(records),
               'results': [{k: v for k, v in r.items() if k != 'body'} for r in records]}
    (directory / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'directory': str(directory), 'passed': summary['passed'], 'total': summary['total']}))
    return 0 if summary['passed'] == summary['total'] else 1


if __name__ == '__main__':
    sys.exit(main())
