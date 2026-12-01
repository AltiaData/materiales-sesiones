"""Bounded, paired Unity Gateway load. Default is an offline plan, never inference.

The routing rule here is explicit client-side selection, NOT native Smart Routing.
Reservations are conservative estimates, not a guarantee of the final invoice.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import csv
import json
import os
from pathlib import Path
import re
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.local/gateway-load'
HOST = 'https://adb-7405608238709314.14.azuredatabricks.net'
TENANT = '6d20de0d-7ad9-4987-a70d-4f3e06b8194a'
WORKSPACE = '7405608238709314'
HARD_LIMIT = Decimal('4.10')  # 0.90 USD headroom below the user's five USD; includes Codex retest.
DBU_CEILING = Decimal('0.10')
GATEWAY_RESERVE = Decimal('0.01')  # Per call, not a published Gateway tariff.
MILLION = Decimal(1000000)
PRICING_REVIEWED = '2026-11-29'
PRICE_SKU = 'PREMIUM_SERVERLESS_REAL_TIME_INFERENCE_EU_WEST'
# Published DBU / million tokens. Reject different models; never guess rates.
MODELS = {
    'system.ai.llama-4-maverick': ('models/system.ai.llama-4-maverick', Decimal('7.143'), Decimal('21.429')),
    'system.ai.gemma-3-12b': ('models/system.ai.gemma-3-12b-it', Decimal('2.143'), Decimal('7.143')),
}
STRONG, CHEAP = MODELS
TASKS = [
    ('easy', 'A hotel sells 18 rooms at 120 USD each. Calculate total room revenue.', '2160'),
    ('easy', 'A hotel has 80 rooms, of which 60 are occupied. Calculate occupancy as a percentage.', '75'),
    ('easy', 'A booking costs 400 USD and has a 15 percent discount. Calculate the final price.', '340'),
    ('complex', 'A 100-room hotel sells 40 rooms at 120 USD, 35 at 150 USD and 10 at 200 USD. '
     'A commission of 12 percent applies only to the first two groups. Calculate net room revenue.', '10844'),
]


class StopLoad(ValueError):
    """Safe diagnostic: no response bodies, tokens or configuration secrets."""


def now():
    return datetime.now(timezone.utc).isoformat()


def money(value):
    try:
        result = Decimal(str(value))
        if not result.is_finite() or result < 0:
            raise ValueError()
        return result
    except (ValueError, InvalidOperation):
        raise StopLoad('Invalid non-negative monetary value') from None


def save_json(path, data):
    """Replace atomically; flush the reservation before an HTTP request can start."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    with temporary.open('w', encoding='utf-8') as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False)
        handle.flush()
        os.fsync(handle.fileno())
    # Windows scanners can briefly hold a recently written file. Retry only the
    # atomic local rename, never an inference. Persistent failure stops the run.
    for attempt in range(6):
        try:
            os.replace(temporary, path)
            break
        except PermissionError:
            if attempt == 5:
                raise
            time.sleep(0.05)


@contextmanager
def exclusive_state(directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'load.lock'
    try:
        handle = path.open('x', encoding='utf-8')
    except FileExistsError:
        raise StopLoad('Another run or an interrupted run holds .local/gateway-load/load.lock. '
                       'Check that no load is running before removing only that lock.') from None
    try:
        with handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        path.unlink()


class Ledger:
    def __init__(self, directory, account_id):
        self.path = directory / 'ledger.json'
        self.data = json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {
            'version': 1, 'account_id': account_id, 'reserved_usd': '0', 'attempts': 0}
        if self.data.get('version') != 1 or self.data.get('account_id') != account_id:
            raise StopLoad('Ledger belongs to a different account or version; do not reset it automatically')
        self.total = money(self.data['reserved_usd'])
        if self.total > HARD_LIMIT:
            raise StopLoad('Ledger has exhausted its campaign limit')

    def reserve(self, amount, run_id):
        amount = money(amount)
        if self.total + amount > HARD_LIMIT:
            raise StopLoad('Campaign reservation cap reached; no further request sent')
        self.total += amount
        self.data.update(reserved_usd=str(self.total), attempts=self.data['attempts'] + 1,
                         last_run_id=run_id, updated_at_utc=now())
        save_json(self.path, self.data)


def task_pair(index, max_tokens):
    level, question, answer = TASKS[index % len(TASKS)]
    messages = [{'role': 'user', 'content':
        f'Synthetic hospitality demo, case {index + 1}. {question} '
        'Reply in JSON with a numeric "answer" and an "explanation" of about 80 words. '
        'Use only the supplied figures. No tools or external data.'}]
    selected = CHEAP if level == 'easy' else STRONG
    pair = [dict(pair_id=index + 1, complexity=level, strategy=strategy, service=service,
                 expected_answer=answer, messages=messages, max_tokens=max_tokens)
            for strategy, service in [('fixed', STRONG), ('rule_routed', selected)]]
    # Alternate order to reduce warm-up/time bias. Always use the same prompt.
    return pair if index % 2 == 0 else list(reversed(pair))


def input_bound(item):
    # Byte count overestimates tokenization for these short ASCII prompts, with
    # 1,024 extra tokens for chat framing. Not an assertion for arbitrary prompts.
    text = json.dumps(item['messages'], ensure_ascii=True)
    if not text.isascii() or len(text.encode('ascii')) > 1600:
        raise StopLoad('Prompt outside the reviewed size envelope')
    return len(text.encode('ascii')) + 1024


def model_cost(service, inputs, outputs, dbu_price):
    _, rate_in, rate_out = MODELS[service]
    return (Decimal(inputs) * rate_in + Decimal(outputs) * rate_out) * money(dbu_price) / MILLION


def reservation(item):
    # Twice the bounded model estimate at a DBU ceiling + a separate Gateway
    # allowance. Never reclaim an unused reservation, including failed calls.
    return 2 * model_cost(item['service'], input_bound(item), item['max_tokens'], DBU_CEILING) + GATEWAY_RESERVE


def check_service(service, resource):
    config = resource.get('config') or {}
    # Reject guardrails/policies/logging/fallbacks we have not priced or reviewed.
    if set(config) != {'routing'} or set(config['routing']) != {'destinations'}:
        raise StopLoad('Unreviewed model configuration: ' + service)
    destinations = config['routing']['destinations']
    if len(destinations) != 1:
        raise StopLoad('Multiple routes or fallback destinations are not allowed')
    destination = destinations[0]
    if (destination.get('destination_type') != 'DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL'
            or destination.get('traffic_percentage') != 100 or destination.get('is_deleted', False)
            or destination.get('pay_per_token_config') != {'model': MODELS[service][0]}):
        raise StopLoad('Route is not the reviewed pay-per-token model: ' + service)


def budget_summary(budget, status):
    """Only a workspace-wide shared monthly blocking budget is supported here."""
    if budget.get('resource_type') != 'BUDGET_RESOURCE_TYPE_UNITY_AI_GATEWAY':
        raise StopLoad('Selected budget is not for Unity Gateway')
    filt = budget.get('filter') or {}
    if set(filt) - {'workspace_id'}:
        raise StopLoad('Budget has tag or other filters; matching has not been established')
    workspace = filt.get('workspace_id')
    if workspace and (workspace.get('operator') != 'IN' or WORKSPACE not in map(str, workspace.get('values', []))):
        raise StopLoad('Budget does not cover this workspace')
    thresholds = [a for a in budget.get('alert_configurations', [])
                  if a.get('scope_type') == 'ALERT_CONFIGURATION_SCOPE_TYPE_SHARED'
                  and a.get('time_period') == 'MONTH'
                  and a.get('quantity_type') == 'LIST_PRICE_DOLLARS_USD'
                  and any(x.get('action_type') == 'BLOCK_USAGE' for x in a.get('action_configurations', []))]
    alerts = status.get('alert_spend_statuses', [])
    if any(money(a.get('percent_consumed', '0')) >= 100 for a in alerts):
        raise StopLoad('A budget threshold is exhausted')
    shared = [a for a in alerts if a.get('scope_type') == 'ALERT_CONFIGURATION_SCOPE_TYPE_SHARED'
              and a.get('time_period') == 'MONTH']
    if len(thresholds) != 1 or len(shared) != 1:
        raise StopLoad('Expected exactly one shared monthly blocking threshold and spend status')
    limit = money(thresholds[0]['quantity_threshold'])
    percent = money(shared[0]['percent_consumed'])
    # API rounds down to one decimal. This is an interval, NOT exact spend.
    low = limit * percent / 100
    high = limit * (percent + Decimal('0.1')) / 100
    return {'name': budget.get('display_name'), 'budget_id': budget['budget_configuration_id'],
            'monthly_limit_usd': str(limit), 'percent_consumed': str(percent),
            'reported_spend_interval_usd': [str(low), str(high)],
            'remaining_lower_estimate_usd': str(max(Decimal(0), limit - high))}


class Api:
    def __init__(self, tenant_id):
        import httpx
        from azure.identity import AzureCliCredential
        sys.path.insert(0, str(ROOT / 'demo_unity_gateway'))
        from auth_runtime import InMemoryAzureHeaders
        self.headers = InMemoryAzureHeaders(tenant_id, credential=AzureCliCredential(
            tenant_id=tenant_id, process_timeout=60))
        self.http = httpx.Client(timeout=30, follow_redirects=False, trust_env=False)

    def close(self):
        self.http.close()

    def call(self, method, path, body=None, *, account=False, params=None):
        host = 'https://accounts.azuredatabricks.net' if account else HOST
        # httpx has no retries, no automatic redirect and no SDK inference wrapper.
        response = self.http.request(method, host + path, headers=self.headers(), json=body, params=params)
        if response.status_code != 200:
            raise StopLoad(f'HTTP {response.status_code}; no retry, body not logged')
        data = response.json()
        if not isinstance(data, dict):
            raise StopLoad('Expected JSON object')
        return data

    def budget(self, account_id, budget_id):
        prefix = f'/api/2.1/accounts/{account_id}'
        data = self.call('GET', prefix + '/budgets/' + budget_id, account=True)
        budget = data.get('budget', data)
        status = self.call('GET', prefix + '/budget-spend-statuses/' + budget_id, account=True)
        return budget_summary(budget, status)

    def routes(self):
        for service in MODELS:
            check_service(service, self.call('GET', '/api/2.1/unity-catalog/model-services/' + service))

    def chat(self, item, run_id):
        tags = dict(event='gateway_cost_demo', run_id=run_id, strategy=item['strategy'],
                    complexity=item['complexity'], pair_id=str(item['pair_id']))
        body = dict(model=item['service'], messages=item['messages'], max_tokens=item['max_tokens'],
                    stream=False, temperature=0)
        headers = self.headers()
        headers['Databricks-Ai-Gateway-Request-Tags'] = json.dumps(tags, separators=(',', ':'))
        started = time.monotonic()
        response = self.http.post(HOST + '/ai-gateway/mlflow/v1/chat/completions',
                                  headers=headers, json=body, timeout=60)
        evidence = {'http_status': response.status_code,
                    'latency_ms': round((time.monotonic() - started) * 1000)}
        if response.status_code != 200:
            raise StopLoad(f'HTTP {response.status_code}; reservation retained, no retry')
        if len(response.content) > 128000:
            raise StopLoad('Oversized response; reservation retained')
        data = response.json()
        if not isinstance(data, dict):
            raise StopLoad('Invalid inference response; reservation retained')
        return data, evidence


def observe_response(item, data, dbu_price):
    usage = data.get('usage')
    if not isinstance(usage, dict):
        raise StopLoad('Missing usage; stop rather than assuming zero cost')
    inputs, outputs = usage.get('prompt_tokens'), usage.get('completion_tokens')
    if any(type(n) is not int or n < 0 for n in (inputs, outputs)):
        raise StopLoad('Invalid token counts; reservation retained')
    if inputs > input_bound(item) or outputs > item['max_tokens']:
        raise StopLoad('Observed token usage exceeds the reviewed envelope; stop')
    choices = data.get('choices')
    if not isinstance(choices, list) or len(choices) != 1:
        raise StopLoad('Unexpected number of completions')
    choice = choices[0]
    correct = False
    try:
        text = choice['message']['content'].strip()
        if text.startswith('```'):
            text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
        answer = json.loads(text)['answer']
        correct = money(answer) == money(item['expected_answer'])
    except (KeyError, TypeError, ValueError, AttributeError):
        pass
    return {'input_tokens': inputs, 'output_tokens': outputs,
            'model_cost_estimate_usd': str(model_cost(item['service'], inputs, outputs, dbu_price)),
            'finish_reason': choice.get('finish_reason'),
            'answer_correct': correct and choice.get('finish_reason') == 'stop'}


def report(directory, events, summary):
    save_json(directory / 'summary.json', summary)
    complete = defaultdict(dict)
    for e in events:
        if e.get('state') == 'completed':
            complete[e['pair_id']][e['strategy']] = e
    pairs = [v for v in complete.values() if set(v) == {'fixed', 'rule_routed'}]
    totals = {}
    for strategy in ('fixed', 'rule_routed'):
        rows = [p[strategy] for p in pairs]
        totals[strategy] = {'completed_pairs': len(rows),
            'correct_answers': sum(r['answer_correct'] for r in rows),
            'input_tokens': sum(r['input_tokens'] for r in rows),
            'output_tokens': sum(r['output_tokens'] for r in rows),
            'model_cost_estimate_usd': str(sum((money(r['model_cost_estimate_usd']) for r in rows), Decimal(0)))}
    save_json(directory / 'comparison.json', {'paired_only': True, 'strategies': totals,
        'native_smart_routing': False, 'cost_excludes_gateway_fees_and_sql': True})
    lines = ['# Comparativa de carga Unity Gateway', '',
             'Selección por reglas del cliente; no es Smart Routing nativo.', '',
             '| Estrategia | Pares completos | Respuestas correctas | Tokens entrada | Tokens salida | Modelo estimado USD |',
             '|---|---:|---:|---:|---:|---:|']
    for strategy, values in totals.items():
        lines.append('| ' + strategy + ' | ' + ' | '.join(str(v) for v in values.values()) + ' |')
    lines += ['', 'Solo se comparan tareas con respuesta en ambas estrategias. La corrección comprueba '
              'el resultado numérico, no la calidad completa de la explicación.', '',
              f"Reserva conservadora de esta ejecución: {summary['reserved_usd']} USD. No es gasto facturado.",
              f"Estado: {summary['status']}.", '',
              'El coste del modelo usa tokens reportados y tarifa de lista; excluye recargos Gateway y SQL. '
              'La reserva incluye un margen separado para Gateway. Consulta la factura/tablas para el total.', '']
    for name in ('budget_before', 'budget_after'):
        b = summary.get(name, {})
        lines.append(f"- {name}: {b.get('percent_consumed', 'no disponible')} %; límite mensual "
                     f"{b.get('monthly_limit_usd', 'no disponible')} USD. Porcentaje redondeado, no gasto exacto.")
    (directory / 'report.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    fields = ['pair_id', 'strategy', 'complexity', 'service', 'state', 'reserved_usd',
              'input_tokens', 'output_tokens', 'model_cost_estimate_usd', 'latency_ms', 'answer_correct', 'finish_reason']
    with (directory / 'requests.csv').open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fields, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(events)
    run_id = summary['run_id']  # Generated UUID, never user-provided SQL.
    sql = f"""-- Run after system tables have caught up. A read incurs SQL compute cost.
SELECT request_tags['strategy'] AS strategy, destination_name,
       count(*) AS requests, sum(input_tokens) AS input_tokens,
       sum(output_tokens) AS output_tokens, avg(latency_ms) AS avg_latency_ms
FROM system.ai_gateway.usage
WHERE workspace_id = '{WORKSPACE}'
  AND request_tags['run_id'] = '{run_id}'
GROUP BY request_tags['strategy'], destination_name;
"""
    (directory / 'verify_usage.sql').write_text(sql, encoding='utf-8')


def run_load(api, args, settings, *, directory=None, state=STATE, sleep=time.sleep):
    run_id = 'cost_' + uuid.uuid4().hex
    directory = directory or ROOT / 'runs' / run_id
    directory.mkdir(parents=True, exist_ok=False)
    events = []
    summary = {'run_id': run_id, 'started_at_utc': now(), 'native_smart_routing': False,
               'run_reservation_limit_usd': str(args.max_usd), 'reserved_usd': '0',
               'status': 'preflight', 'inference_attempts': 0}
    reserved = Decimal(0)
    api.routes()
    before = api.budget(settings['account_id'], settings['budget_id'])
    summary['budget_before'] = before
    if money(before['remaining_lower_estimate_usd']) < args.max_usd:
        raise StopLoad('Insufficient remaining budget for this run reservation')
    ledger = Ledger(state, settings['account_id'])
    if ledger.total + args.max_usd > HARD_LIMIT:
        raise StopLoad('Requested run limit exceeds the remaining campaign reservation')
    save_json(directory / 'summary.json', summary)
    try:
        for index in range(args.pairs):
            pair = task_pair(index, args.max_tokens)
            pair_reserve = sum((reservation(x) for x in pair), Decimal(0))
            if reserved + pair_reserve > args.max_usd:
                summary['status'] = 'run_limit_reached'
                break
            api.routes()  # Fail closed on routing changes before each pair.
            current = api.budget(settings['account_id'], settings['budget_id'])
            # Leave room for all of this run, even if the budget API lags.
            if money(current['remaining_lower_estimate_usd']) < args.max_usd:
                raise StopLoad('Budget headroom decreased; stop')
            for item in pair:
                amount = reservation(item)
                ledger.reserve(amount, run_id)  # Persist BEFORE network/inference.
                reserved += amount
                event = {k: v for k, v in item.items() if k not in ('messages', 'expected_answer', 'max_tokens')}
                event.update(state='reserved', reserved_usd=str(amount), started_at_utc=now())
                events.append(event)
                save_json(directory / 'events.json', events)
                summary['inference_attempts'] += 1
                response, evidence = api.chat(item, run_id)
                event.update(observe_response(item, response, settings['dbu_price_usd']), **evidence, state='completed')
                save_json(directory / 'events.json', events)
                print(json.dumps({'pair': index + 1, 'strategy': item['strategy'], 'service': item['service'],
                                  'reserved_usd': str(reserved), 'answer_correct': event['answer_correct']}), flush=True)
                sleep(args.interval)
        else:
            summary['status'] = 'completed'
    except (Exception, KeyboardInterrupt) as exc:
        summary.update(status='stopped', error_type=type(exc).__name__)
        if isinstance(exc, StopLoad):
            summary['reason'] = str(exc)
    finally:
        summary.update(reserved_usd=str(reserved), campaign_reserved_usd=str(ledger.total), finished_at_utc=now())
        try:
            summary['budget_after'] = api.budget(settings['account_id'], settings['budget_id'])
        except Exception:
            summary['budget_after'] = {'status': 'unavailable'}
        report(directory, events, summary)
    print(json.dumps({'output': str(directory), **summary}, ensure_ascii=False), flush=True)
    return 0 if summary['status'] in ('completed', 'run_limit_reached') else 2


def load_settings():
    path = STATE / 'settings.json'
    if not path.is_file():
        raise StopLoad('Missing .local/gateway-load/settings.json; follow docs/Carga_controlada_Unity_Gateway.md')
    settings = json.loads(path.read_text(encoding='utf-8'))
    for key in ('account_id', 'budget_id'):
        settings[key] = str(uuid.UUID(settings[key]))
    if not 0 < money(settings['dbu_price_usd']) <= DBU_CEILING or settings.get('price_sku') != PRICE_SKU:
        raise StopLoad('DBU price exceeds the reviewed ceiling')
    reviewed = datetime.fromisoformat(settings['verified_at_utc'])
    age = (datetime.now(timezone.utc) - reviewed).total_seconds()
    if not 0 <= age <= 86400:
        raise StopLoad('Price/budget snapshot is older than 24 hours; run inspect to refresh')
    if not 0 <= (datetime.now(timezone.utc).date() - datetime.fromisoformat(PRICING_REVIEWED).date()).days <= 30:
        raise StopLoad('Review published model DBU rates before extending this demo beyond 30 days')
    return settings


def inspect_live(api, settings):
    """Read metadata and price only. Never runs inference or starts a warehouse."""
    api.routes()
    budget = api.budget(settings['account_id'], settings['budget_id'])
    warehouse = '201bbfe6ad473483'
    if api.call('GET', '/api/2.0/sql/warehouses/' + warehouse).get('state') != 'RUNNING':
        raise StopLoad('SQL warehouse is stopped. Start it explicitly to refresh the price snapshot.')
    sql = """SELECT sku_name, usage_unit, currency_code, pricing.effective_list.default AS usd_per_dbu
FROM system.billing.list_prices
WHERE cloud = 'AZURE' AND sku_name = 'PREMIUM_SERVERLESS_REAL_TIME_INFERENCE_EU_WEST'
AND price_start_time <= current_timestamp() AND (price_end_time IS NULL OR price_end_time > current_timestamp())"""
    result = api.call('POST', '/api/2.0/sql/statements', dict(warehouse_id=warehouse, statement=sql,
        wait_timeout='10s', on_wait_timeout='CANCEL', row_limit=2))
    if result.get('status', {}).get('state') != 'SUCCEEDED' or result.get('manifest', {}).get('truncated'):
        raise StopLoad('Price query not completed in its bounded wait')
    rows = result.get('result', {}).get('data_array', [])
    if len(rows) != 1 or rows[0][1:3] != ['DBU', 'USD']:
        raise StopLoad('Expected one USD/DBU serving price for the observed EU West SKU')
    price = money(rows[0][3])
    if price <= 0 or price > DBU_CEILING:
        raise StopLoad('Price outside the reviewed envelope')
    settings.update(dbu_price_usd=str(price), price_sku=PRICE_SKU, verified_at_utc=now(), budget_observed=budget,
                    pricing_reference='https://www.databricks.com/product/pricing/foundation-model-serving',
                    model_rates_reviewed=PRICING_REVIEWED)
    save_json(STATE / 'settings.json', settings)
    print(json.dumps(settings, ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', nargs='?', choices=['plan', 'inspect', 'run'], default='plan')
    parser.add_argument('--pairs', type=int, default=60)
    parser.add_argument('--max-tokens', type=int, default=384)
    parser.add_argument('--max-usd', type=money, default=Decimal('2'))
    parser.add_argument('--interval', type=float, default=2)
    parser.add_argument('--account-id')
    parser.add_argument('--budget-id')
    parser.add_argument('--tenant-id', default=TENANT)
    try:
        args = parser.parse_args(argv)
    except StopLoad as exc:
        parser.error(str(exc))
    if not 1 <= args.pairs <= 250 or not 1 <= args.max_tokens <= 512:
        parser.error('pairs must be 1..250 and max-tokens 1..512')
    if not Decimal('0') < args.max_usd <= HARD_LIMIT or not 1 <= args.interval <= 60:
        parser.error('max-usd must be >0 and <=4; interval must be 1..60 seconds')
    if args.mode == 'plan':
        total = Decimal(0)
        count = 0
        for i in range(args.pairs):
            amount = sum((reservation(x) for x in task_pair(i, args.max_tokens)), Decimal(0))
            if total + amount > args.max_usd:
                break
            total += amount
            count += 2
        print(json.dumps({'mode': 'plan', 'network_calls': 0, 'native_smart_routing': False,
            'models': list(MODELS), 'maximum_requests': count, 'reserved_upper_estimate_usd': str(total),
            'campaign_reservation_cap_usd': str(HARD_LIMIT), 'max_output_tokens_per_request': args.max_tokens,
            'concurrency': 1, 'retries': 0, 'bill_guaranteed': False}, indent=2))
        return 0
    api = None
    try:
        if args.mode == 'inspect':
            settings = json.loads((STATE / 'settings.json').read_text(encoding='utf-8')) if (STATE / 'settings.json').exists() else {}
            for key in ('account_id', 'budget_id'):
                value = getattr(args, key) or settings.get(key)
                if not value:
                    raise StopLoad('First inspect requires --account-id and --budget-id')
                settings[key] = str(uuid.UUID(value))
        else:
            settings = load_settings()
        api = Api(args.tenant_id)
        with exclusive_state(STATE):
            if args.mode == 'inspect':
                inspect_live(api, settings)
                return 0
            return run_load(api, args, settings)
    except (Exception, KeyboardInterrupt) as exc:
        print(json.dumps({'status': 'stopped', 'error_type': type(exc).__name__,
                          'reason': str(exc) if isinstance(exc, StopLoad) else 'No retries; no raw error or credentials logged'}))
        return 2
    finally:
        if api:
            api.close()


if __name__ == '__main__':
    raise SystemExit(main())
