"""Run bounded remote Foundry acceptance checks; save sanitized evidence locally.

This executes real deployed agents and may incur inference/SQL charges. It never
deploys resources, changes permissions, or fabricates results for failed calls.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'demo_unity_gateway'))
from check_booking_mcp import validate_conditions
from gateway_client import SqlResult
from revenue_demo import deterministic_summary, local_fixtures, validate_scenario

SAFE_HEADERS = {'x-request-id', 'x-agent-session-id', 'x-agent-invocation-id', 'date',
                'x-ms-request-id', 'x-ms-agent-version', 'x-ms-agent-session-id', 'content-type'}
SECRET_KEYS = re.compile(r'authorization|access[_-]?token|refresh[_-]?token|client[_-]?secret|password|api[_-]?key|cookie', re.I)


def sanitized(value):
    if isinstance(value, dict):
        return {str(k): '[REDACTED]' if SECRET_KEYS.search(str(k)) else sanitized(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitized(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r'(?i)Bearer\s+[^\s"\'<>]+', 'Bearer [REDACTED]', value)
        return re.sub(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[REDACTED_JWT]', value)
    return value


def write_json(path: Path, value):
    with path.open('x', encoding='utf-8') as handle:
        json.dump(sanitized(value), handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write('\n')


def parse_raw_response(stdout: str) -> tuple[int | None, dict, object]:
    """Parse azd raw HTTP output without persisting cookies or arbitrary stderr."""
    text = stdout.replace('\r\n', '\n')
    statuses = list(re.finditer(r'(?m)^HTTP/\S+\s+(\d{3})[^\n]*\n', text))
    if not statuses:
        return None, {}, None
    status_line = statuses[-1]
    status = int(status_line.group(1))
    remaining = text[status_line.end():]
    headers_text, separator, body_text = remaining.partition('\n\n')
    if not separator:
        return status, {}, None
    headers = {}
    for line in headers_text.splitlines():
        name, colon, value = line.partition(':')
        if colon and name.lower() in SAFE_HEADERS:
            headers[name.lower()] = value.strip()
    try:
        body, _ = json.JSONDecoder().raw_decode(body_text.lstrip())
    except (ValueError, TypeError):
        body = {'unparsed_body': body_text[:8192]}
    return status, headers, body


def valid_endpoint(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != 'https' or not (parsed.hostname or '').endswith('.services.ai.azure.com')
            or parsed.username or parsed.password or parsed.port not in (None, 443)
            or not parsed.path.endswith('/protocols/invocations') or parsed.fragment):
        raise ValueError('Expected a deployed Foundry Invocations endpoint')
    return value


def command_env():
    env = dict(os.environ)
    env.update(AZURE_DEV_USER_AGENT='microsoft_foundry_skill', PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    return env


def resolve_endpoint(azd: str, project: Path, agent: str) -> str:
    result = subprocess.run(
        [azd, 'env', 'get-value', f'AGENT_{agent.upper()}_INVOCATIONS_ENDPOINT'],
        cwd=project, env=command_env(), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=45,
    )
    if result.returncode:
        raise RuntimeError('Missing deployed endpoint; supply the endpoint returned by azd ai agent show')
    return valid_endpoint(result.stdout.strip())


@dataclass(frozen=True)
class Case:
    name: str
    agent: str
    payload: dict
    expected_status: int
    expected_error: str | None = None


CASES = (
    Case('revenue', 'revenue', {}, 200),
    Case('atencion-flexible', 'atencion', {'booking_id': '900020001', 'request': 'Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?'}, 200),
    Case('atencion-restrictiva', 'atencion', {'booking_id': '900020002', 'request': 'Quiero cambiar las fechas de mi estancia. ¿Puedo hacerlo?'}, 200),
    Case('atencion-inexistente', 'atencion', {'booking_id': '999999999', 'request': 'Quiero cambiar fechas.'}, 502, 'MCP_TOOL_ERROR'),
    Case('revenue-input-invalido', 'revenue', {'sql': 'SELECT 1'}, 400, 'INVALID_REQUEST'),
    Case('atencion-input-invalido', 'atencion', {'booking_id': '900020001', 'request': 'Cambiar fechas', 'service': 'otra.ai.herramienta'}, 400, 'INVALID_REQUEST'),
)


def validate_body(case: Case, status: int | None, body) -> list[str]:
    failures = []
    if status != case.expected_status:
        failures.append(f'HTTP expected={case.expected_status} observed={status}')
    if not isinstance(body, dict):
        return failures + ['Response is not a JSON object']
    if case.expected_error:
        if body.get('error') != case.expected_error:
            failures.append('Unexpected error code')
        if 'draft' in body or 'report' in body:
            failures.append('Failure unexpectedly contains a draft/report')
        return failures
    if status != 200:
        return failures
    try:
        if body.get('agent') != case.agent or not re.fullmatch(r'[0-9a-f-]{36}', body.get('run_id', '')):
            raise ValueError
        if case.agent == 'revenue':
            report = body['report']
            if (report['mode'] != 'ONLINE_SYNTHETIC_SCENARIO' or report['auth_mode'] != 'oauth-m2m'
                    or report['identity_kind'] != 'service_principal' or report['run_id'] != body['run_id']):
                raise ValueError
            schemas = local_fixtures()  # Schema only; all tested rows come from the remote response.
            data = report['validated_data']
            checked = validate_scenario(
                SqlResult('remote-validation', schemas[0].columns, data['booking_weekly'], []),
                SqlResult('remote-validation', schemas[1].columns, data['performance_weekly'], []),
            )
            if data['validated_comparison'] != checked['validated_comparison']:
                raise ValueError
            if report['deterministic_summary'] != deterministic_summary(checked['validated_comparison']):
                raise ValueError
            if len(report['sql_evidence']) != 2 or any(not e.get('statement_id') for e in report['sql_evidence']):
                raise ValueError
            if not isinstance(report['model_result']['text'], str) or not report['model_result']['text'].strip():
                raise ValueError
            if (report['model_result'].get('model_completed') is not True
                    or report['model_result'].get('finish_reason') != 'stop'
                    or not report['model_result']['text'].startswith(report['deterministic_summary'])):
                raise ValueError
        else:
            validate_conditions(body['conditions'], case.payload['booking_id'])
            if body.get('human_review_required') is not True or not isinstance(body.get('draft'), str) or not body['draft'].strip():
                raise ValueError
            expected_confirmation = 'MBM-ATT-0001' if case.payload['booking_id'] == '900020001' else 'MBM-ATT-0002'
            if body['conditions']['booking']['confirmation_number'] != expected_confirmation:
                raise ValueError
    except Exception:
        failures.append('Application response does not satisfy the demo contract')
    return failures


def invoke_case(azd: str, project: Path, directory: Path, case: Case, timeout: int) -> dict:
    payload_file = directory / f'{case.name}.request.json'
    write_json(payload_file, case.payload)
    started = time.monotonic()
    try:
        result = subprocess.run(
            [azd, 'ai', 'agent', 'invoke', case.agent, '--protocol', 'invocations', '--input-file', str(payload_file),
             '--timeout', str(timeout), '--output', 'raw', '--no-prompt']
            + (['--new-session'] if case.name in ('revenue', 'atencion-flexible') else []),
            cwd=project, env=command_env(), capture_output=True, text=True, encoding='utf-8', errors='replace',
            timeout=timeout + 30,
        )
        status, headers, body = parse_raw_response(result.stdout)
        failures = validate_body(case, status, body)
        record = {'name': case.name, 'agent': case.agent, 'http_status': status,
                  'cli_exit_code': result.returncode, 'headers': headers, 'body': body,
                  'stderr_present': bool(result.stderr), 'failures': failures, 'passed': not failures}
    except subprocess.TimeoutExpired:
        record = {'name': case.name, 'agent': case.agent, 'passed': False, 'failures': ['Invocation timeout']}
    record['elapsed_seconds'] = round(time.monotonic() - started, 3)
    write_json(directory / f'{case.name}.response.json', record)
    return record


def unauthenticated_case(agent: str, endpoint: str) -> dict:
    try:
        with httpx.Client(timeout=30, follow_redirects=False, trust_env=False) as client:
            response = client.post(endpoint, json={})
        return {'name': agent + '-sin-bearer', 'http_status': response.status_code,
                'passed': response.status_code == 401,
                'failures': [] if response.status_code == 401 else ['Expected HTTP 401 without bearer'],
                'headers': {k: v for k, v in response.headers.items() if k in SAFE_HEADERS}}
    except Exception:
        return {'name': agent + '-sin-bearer', 'passed': False, 'failures': ['Endpoint could not be reached']}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=ROOT / 'deployment/foundry/revenue')
    parser.add_argument('--output-directory', type=Path)
    parser.add_argument('--timeout', type=int, default=180)
    parser.add_argument('--revenue-endpoint')
    parser.add_argument('--atencion-endpoint')
    parser.add_argument('--cases', nargs='+', choices=[case.name for case in CASES], help='Run only selected invocation cases; both authentication checks still run.')
    args = parser.parse_args(argv)
    if not 30 <= args.timeout <= 300:
        parser.error('--timeout must be between 30 and 300 seconds')
    azd = shutil.which('azd')
    if not azd:
        parser.error('azd is not on PATH')
    project = args.project.resolve()
    if not (project / 'azure.yaml').is_file():
        parser.error('Project azure.yaml was not found')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    directory = (args.output_directory or ROOT / 'runs' / ('foundry-' + stamp)).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    results = []
    endpoints = {}
    for agent in ('revenue', 'atencion'):
        try:
            supplied = getattr(args, agent + '_endpoint')
            endpoints[agent] = valid_endpoint(supplied) if supplied else resolve_endpoint(azd, project, agent)
            record = unauthenticated_case(agent, endpoints[agent])
        except Exception:
            record = {'name': agent + '-sin-bearer', 'passed': False, 'failures': ['Could not resolve a valid deployed endpoint']}
        write_json(directory / f'{agent}-sin-bearer.response.json', record)
        results.append(record)
        print(json.dumps({'name': record['name'], 'passed': record['passed']}, ensure_ascii=False), flush=True)
    for case in CASES:
        if args.cases and case.name not in args.cases:
            continue
        result = invoke_case(azd, project, directory, case, args.timeout)
        results.append(result)
        print(json.dumps({'name': case.name, 'passed': result['passed'], 'http_status': result.get('http_status')}, ensure_ascii=False), flush=True)
    passed = all(item['passed'] for item in results)
    report = {'checked_at_utc': datetime.now(timezone.utc).isoformat(), 'passed': passed,
              'test_count': len(results), 'endpoints': endpoints,
              'note': 'Functional and authentication checks. Does not verify RBAC denial by other principals, limit attribution, trace persistence, or semantic correctness of model prose.',
              'results': results}
    write_json(directory / 'summary.json', report)
    print(json.dumps({'passed': passed, 'test_count': len(results), 'evidence_directory': str(directory)}, ensure_ascii=False))
    return 0 if passed else 2


if __name__ == '__main__':
    raise SystemExit(main())
