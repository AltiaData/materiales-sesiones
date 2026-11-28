"""Temporarily test principal QPM limits, then restore the previous rate limits.

Only run after other acceptance/inference tests finish. At most 12 inference
requests in 55 seconds; no retries or attempt to exhaust a spending budget.
REST reference: https://docs.databricks.com/api/ai-gateway/v1/update-model-service
"""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'demo_unity_gateway'))
from gateway_client import GatewayClient, validate_host
from prueba_limites import run_probe, SEQUENCE

SERVICES = {'revenue': 'mallorca_hospitality.ai.revenue_llm',
            'atencion': 'mallorca_hospitality.ai.atencion_llm'}
PREFIXES = {'revenue': 'REVENUE', 'atencion': 'AGENT'}
SP_KEY = 'RATE_LIMIT_KEY_SERVICE_PRINCIPAL'
MINUTE = 'RATE_LIMIT_RENEWAL_PERIOD_MINUTE'


def rate_limits(resource):
    return deepcopy(resource.get('config', {}).get('rate_limits') or [])


def equal_rules(left, right):
    # Protobuf REST serializes int64 quotas as strings. Normalize only known
    # numeric quota fields; preserve every other field for conflict detection.
    def normalized(rule):
        result = deepcopy(rule)
        for key in ('requests', 'tokens'):
            value = result.get(key)
            if isinstance(value, str) and re.fullmatch(r'[0-9]+', value):
                result[key] = int(value)
        return json.dumps(result, sort_keys=True)
    return sorted(normalized(x) for x in left) == sorted(normalized(x) for x in right)


def with_qpm(previous, principal, qpm):
    result = deepcopy(previous)
    matches = [r for r in result if r.get('key') == SP_KEY
               and r.get('principal') == principal and r.get('renewal_period') == MINUTE]
    if len(matches) > 1:
        raise ValueError('Duplicate principal/minute rules require manual review')
    if matches:
        matches[0]['requests'] = qpm  # Preserve an existing token cap.
    else:
        result.append({'key': SP_KEY, 'principal': principal, 'renewal_period': MINUTE,
                       'requests': qpm})
    if len(result) > 20:
        raise ValueError('Service rate limit count would exceed 20')
    return result


class GatewayAdmin:
    def __init__(self, workspace):
        self.api = workspace.api_client

    def get(self, service):
        return self.api.do('GET', '/api/2.1/unity-catalog/model-services/' + service)

    def patch(self, service, rules, etag):
        if not etag:
            raise ValueError('Missing etag; refusing an unconditional mutation')
        # Explicit [] clears the field during restoration. SDK as_dict omits [];
        # raw REST through the authenticated SDK preserves the exact payload.
        return self.api.do('PATCH', '/api/2.1/unity-catalog/model-services/' + service,
                           query={'update_mask': 'config.rate_limits', 'etag': etag},
                           body={'config': {'rate_limits': rules}})


def temporary_limits(admin, principals, probe, emit):
    """Restore even after partial PATCH, failed verification or failed inference.

    Avoid overwriting a concurrent rate-limit edit: require current rules still
    match our applied list before restoring, and use its latest etag in PATCH.
    Such a conflict is a failed restoration, requiring operator reconciliation.
    """
    previous = {agent: admin.get(service) for agent, service in SERVICES.items()}
    desired = {agent: with_qpm(rate_limits(previous[agent]), principals[agent], qpm)
               for agent, qpm in (('revenue', 3), ('atencion', 30))}
    for agent, resource in previous.items():
        if not resource.get('etag'):
            raise ValueError('Missing etag in service snapshot')
        emit(agent + '-before', resource)
        emit(agent + '-planned', {'config': {'rate_limits': desired[agent]}})
    touched = []
    result = {'probe': None, 'error_type': None, 'restoration': {}, 'cause_verified': False}
    try:
        for agent, service in SERVICES.items():
            # Record before PATCH: a timeout may hide a successful mutation.
            touched.append(agent)
            admin.patch(service, desired[agent], previous[agent]['etag'])
            effective = admin.get(service)
            emit(agent + '-effective', effective)
            if not equal_rules(rate_limits(effective), desired[agent]):
                raise RuntimeError('Effective limits differ from requested configuration')
        result['probe'] = probe()
        emit('probe', result['probe'])
    except Exception as exc:
        result['error_type'] = type(exc).__name__  # Never persist raw SDK errors.
    finally:
        for agent in reversed(touched):
            try:
                service = SERVICES[agent]
                current = admin.get(service)
                old = rate_limits(previous[agent])
                if not equal_rules(rate_limits(current), old):
                    if not equal_rules(rate_limits(current), desired[agent]):
                        raise RuntimeError('Concurrent rate-limit modification; do not overwrite')
                    admin.patch(service, old, current.get('etag'))
                restored = admin.get(service)
                emit(agent + '-restored', restored)
                result['restoration'][agent] = {'verified': equal_rules(rate_limits(restored), old)}
            except Exception as exc:
                result['restoration'][agent] = {'verified': False, 'error_type': type(exc).__name__}
        emit('transaction', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT / '.local/databricks-secrets/runtime.json')
    parser.add_argument('--tenant-id', help='Azure tenant for the existing administrative CLI session; alternatively set MALLORCA_AZURE_TENANT_ID')
    parser.add_argument('--plan', action='store_true', help='Show plan without credentials or network calls')
    args = parser.parse_args(argv)
    if args.plan:
        print(json.dumps({'services': SERVICES, 'qpm': {'revenue': 3, 'atencion': 30},
                          'maximum_requests': len(SEQUENCE), 'maximum_probe_seconds': 55,
                          'restore_previous_limits': True, 'network_calls': 0}))
        return 0
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = ROOT / 'runs' / ('gateway-limits-' + stamp)
    output.mkdir(parents=True)
    secrets = []

    def emit(name, value):
        encoded = json.dumps(value, ensure_ascii=False, indent=2)
        for secret in secrets:
            encoded = encoded.replace(secret, '[REDACTED]')
        encoded = re.sub(r'(?i)Bearer\s+[^\s"<>]+', 'Bearer [REDACTED]', encoded)
        with (output / (name + '.json')).open('x', encoding='utf-8') as handle:
            handle.write(encoded + '\n')

    try:
        config = json.loads(args.config.read_text(encoding='utf-8'))
        principals = {agent: str(uuid.UUID(config[prefix + '_DB_CLIENT_ID']))
                      for agent, prefix in PREFIXES.items()}
        if len(set(principals.values())) != 2:
            raise ValueError('Two distinct principals are required')
        hosts = {validate_host(config[prefix + '_DB_HOST']) for prefix in PREFIXES.values()}
        if len(hosts) != 1:
            raise ValueError('Both principals must use the same workspace')
        for prefix in PREFIXES.values():
            secret = config[prefix + '_DB_CLIENT_SECRET']
            if not isinstance(secret, str) or not secret:
                raise ValueError('Missing M2M credential')
            secrets.append(secret)
        # Administrative SDK operations use the existing local Azure CLI user.
        # Probe clients below use explicit separate M2M credentials only.
        from auth_runtime import create_user_config
        from databricks.sdk import WorkspaceClient
        admin_config = create_user_config(next(iter(hosts)), tenant_id=args.tenant_id)
        admin_config.http_timeout_seconds = 30
        admin_config.retry_timeout_seconds = 30
        admin = GatewayAdmin(WorkspaceClient(config=admin_config))
        with ExitStack() as stack:
            clients = {agent: stack.enter_context(GatewayClient(
                config[prefix + '_DB_HOST'], config[prefix + '_DB_CLIENT_ID'],
                config[prefix + '_DB_CLIENT_SECRET'], scopes=('ai-gateway',)))
                for agent, prefix in PREFIXES.items()}
            result = temporary_limits(admin, principals, lambda: run_probe(
                clients, SERVICES, 'limits_' + uuid.uuid4().hex), emit)
        observed = bool(result['probe'] and result['probe']['attention_succeeded_after_rejection'])
        restored = all(item['verified'] for item in result['restoration'].values())
        summary = {'continuity_observed': observed, 'restoration_verified': restored,
                   'execution_error': result['error_type'], 'cause_verified': False,
                   'evidence': str(output), 'note': '429 alone does not establish Gateway attribution; '
                   'correlate request IDs with Gateway/provider logs. Short bursts are allowed.'}
        code = 0 if observed and restored and not result['error_type'] else 2
    except Exception as exc:
        summary = {'passed': False, 'error_type': type(exc).__name__, 'evidence': str(output)}
        code = 2
    emit('summary', summary)
    print(json.dumps(summary))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
