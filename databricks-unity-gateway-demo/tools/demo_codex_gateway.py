"""Two reproducible Codex demos: bounded generation and native router readiness.

No credentials are saved. The fixed demo runs the real installed Codex CLI;
its loopback transport permits exactly one text-only Responses request.
"""
from __future__ import annotations

import argparse
import ast
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import threading
import uuid

from generate_gateway_load import (
    Api, TENANT, HOST, ROOT, STATE, Ledger, exclusive_state, load_settings,
    save_json, now, StopLoad, DBU_CEILING, HARD_LIMIT,
)

MODEL = 'system.ai.gemma-3-12b'
CANDIDATES = ['system.ai.qwen35-122b-a10b', MODEL, 'system.ai.gpt-oss-20b', 'system.ai.gpt-oss-120b']
RATE_IN, RATE_OUT = Decimal('2.143'), Decimal('7.143')
MAX_BYTES = 20000
MAX_RAW_BYTES = 100000
MAX_OUTPUT = 1024
PROMPT = '''Return only Python code, no markdown or explanation. Do not use any tools.
Implement occupancy_percent(occupied, available). Assume both inputs are lists of integers.
Check equal lengths, non-negative counts and occupied <= available for each pair.
Raise ValueError if any check fails or total availability is zero.
Return 100 * sum(occupied) / sum(available). Example: [60,10], [80,20] -> 70.0.
Use only def, if, raise, return, len, sum, any, zip and ValueError. No imports.
'''


def reserve_for(size):
    # ASCII serialized byte count + framing, twice model estimate at DBU ceiling.
    # Gateway allowance is an estimate, not a published tariff or invoice.
    return 2 * (Decimal(size + 2048) * RATE_IN +
                Decimal(MAX_OUTPUT) * RATE_OUT) * DBU_CEILING / 1000000 + Decimal('.01')


def bounded_request(body):
    if not isinstance(body, dict) or body.get('model') != MODEL:
        raise StopLoad('Only the reviewed demo model is allowed')
    # This demonstration intentionally disables tools and further agent turns.
    request = {k: body[k] for k in ('model', 'input', 'instructions') if k in body}
    if not isinstance(request.get('input'), list):
        raise StopLoad('Expected Responses input items')
    for item in request['input']:
        if item.get('type', 'message') != 'message':
            raise StopLoad('Only text messages are allowed')
        content = item.get('content', [])
        if not isinstance(content, list) or any(c.get('type') not in ('input_text', 'output_text') for c in content):
            raise StopLoad('Images, files and tool results are not allowed')
        if item.get('role') not in ('user', 'assistant', 'developer', 'system'):
            raise StopLoad('Unsupported message role')
    # Hosted chat templates can reject the Responses developer role. Preserve its
    # instructions at system level, as in providers without a developer role.
    instruction_parts = [request.get('instructions', '')]
    messages = []
    for item in request['input']:
        if item['role'] in ('developer', 'system'):
            instruction_parts.extend(c['text'] for c in item['content'])
        else:
            # Codex sends environment context and prompt as consecutive user
            # messages; Gemma requires alternating user/assistant turns.
            if messages and messages[-1]['role'] == item['role']:
                messages[-1]['content'].extend(item['content'])
            else:
                messages.append({'role': item['role'], 'content': list(item['content'])})
    request['input'] = messages
    request['instructions'] = '\n\n'.join(part for part in instruction_parts if part)
    # Omit tool fields entirely: Gemma rejects parallel_tool_calls even false.
    request.update(stream=True, store=False, max_output_tokens=MAX_OUTPUT)
    encoded = json.dumps(request, ensure_ascii=True).encode('ascii')
    if len(encoded) > MAX_BYTES:
        raise StopLoad('Input exceeds the reviewed byte envelope')
    return encoded


def validate_routes(api, candidates=None):
    return api.call('POST', '/ai-gateway/routing/v1/routes:validate', {
        'route_options': [{'model': m, 'harness': 'codex'} for m in (candidates or CANDIDATES)],
        'route_selector': {'router_name': 'stable'},
    })


def smart_demo(api, out):
    """The validation endpoint does not select a route or run an LLM."""
    from prepare_codex_routing_demo import prepare
    exercises = prepare(out / 'exercises')
    result = validate_routes(api)
    save_json(out / 'route-validation.json', result)
    ready = result.get('is_supported') is True
    summary = {'demo': 'smart', 'checked_at_utc': now(), 'harness': 'codex',
               'status': 'routing_eligible' if ready else 'blocked_by_router',
               'native_routing_executed': False, 'inference_requests': 0,
               'exercises': str(exercises),
               'launch_when_eligible': ['omni', 'codex', '--smart-routing', '--server', HOST],
               'launch_guard': 'Requires eligible Codex routes and a separate bounded native-agent reservation; not launched here',
               'reason': result.get('metadata', {}).get('routing_unsupported_reason'),
               'evidence': str(out / 'route-validation.json')}
    save_json(out / 'summary.json', summary)
    print(json.dumps(summary, indent=2))
    return 0 if ready else 2


def codex_command():
    # Use Node directly on Windows: no cmd.exe interpolation or .ps1 policy change.
    if os.name == 'nt':
        launcher = Path(os.environ['APPDATA']) / 'npm/node_modules/@openai/codex/bin/codex.js'
        node = shutil.which('node')
        if node and launcher.is_file():
            return [node, str(launcher)]
    command = shutil.which('codex')
    if command:
        return [command]
    raise StopLoad('Install Codex CLI before running this demo')


def check_answer(text):
    """Accept only the small pure arithmetic function; never execute arbitrary code."""
    text = text.strip()
    if text.startswith('```python') and text.endswith('```'):
        text = text[9:-3].strip()
    tree = ast.parse(text)
    allowed = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.If, ast.Raise,
               ast.Return, ast.Assign, ast.Expr, ast.Constant, ast.Name, ast.Load, ast.Store,
               ast.Call, ast.Compare, ast.Eq, ast.NotEq, ast.Lt, ast.LtE, ast.Gt, ast.GtE,
               ast.BinOp, ast.Add, ast.Sub, ast.Mult, ast.Div, ast.BoolOp, ast.Or, ast.And,
               ast.UnaryOp, ast.Not, ast.USub, ast.GeneratorExp, ast.comprehension,
               ast.Tuple, ast.List)
    functions = {'len': len, 'sum': sum, 'any': any, 'zip': zip, 'ValueError': ValueError}
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef) or tree.body[0].name != 'occupancy_percent':
        raise StopLoad('Expected only occupancy_percent')
    for node in ast.walk(tree):
        if not isinstance(node, allowed):
            raise StopLoad('Generated code uses unsupported syntax')
        if isinstance(node, ast.Call) and (not isinstance(node.func, ast.Name) or node.func.id not in functions):
            raise StopLoad('Generated code calls an unapproved function')
        if isinstance(node, ast.FunctionDef) and (node.decorator_list or node.args.defaults or node.args.kw_defaults):
            raise StopLoad('Function decorators and defaults are not allowed')
        if isinstance(node, ast.Name) and node.id.startswith('__'):
            raise StopLoad('Dunder access is not allowed')
        if isinstance(node, ast.Constant) and (isinstance(node.value, (int, float)) and abs(node.value) > 1000 or
                                               isinstance(node.value, str) and len(node.value) > 200):
            raise StopLoad('Generated constants exceed the arithmetic demo envelope')
    namespace = {'__builtins__': functions}
    exec(compile(tree, '<reviewed occupancy function>', 'exec'), namespace)
    function = namespace['occupancy_percent']
    cases = [([60, 10], [80, 20], 70), ([0], [10], 0), ([10], [10], 100),
             ([1], [3], 100 / 3)]
    for occupied, available, expected in cases:
        if abs(function(occupied, available) - expected) > 1e-8:
            raise StopLoad('Incorrect weighted occupancy')
    invalid = [([], []), ([1], []), ([-1], [10]), ([0], [-1]), ([11], [10]), ([0], [0])]
    for occupied, available in invalid:
        try:
            function(occupied, available)
        except ValueError:
            continue
        raise StopLoad('Missing input validation')
    return {'checks_passed': len(cases) + len(invalid), 'occupancy_example_percent': 70.0}


def review_fixed(out, dbu_price):
    summary = json.loads((out / 'summary.json').read_text(encoding='utf-8'))
    stream = out / 'response.sse'
    if stream.is_file():
        for line in stream.read_text(encoding='utf-8').splitlines():
            if line.startswith('data: {'):
                event = json.loads(line[6:])
                if event.get('type') in ('response.completed', 'response.incomplete', 'response.failed'):
                    response = event['response']
                    summary['response_status'] = response.get('status')
                    usage = response.get('usage') or {}
                    summary['usage'] = usage
                    inputs, outputs = usage.get('input_tokens'), usage.get('output_tokens')
                    if type(inputs) is int and type(outputs) is int:
                        rates = ((RATE_IN, RATE_OUT) if summary['model'] == MODEL else
                                 (Decimal('3.143'), Decimal('31.429')) if summary['model'] == 'system.ai.qwen35-122b-a10b' else None)
                        if rates:
                            summary['model_cost_estimate_usd'] = str((Decimal(inputs) * rates[0] +
                                Decimal(outputs) * rates[1]) * Decimal(dbu_price) / 1000000)
                        summary['usage_within_envelope'] = (0 <= inputs <= summary['input_bytes'] + 2048
                            and 0 <= outputs <= summary.get('max_output_tokens', MAX_OUTPUT))
    if summary.get('status') == 'completed' and (not summary.get('usage_within_envelope') or
                                                summary.get('response_status') != 'completed'):
        summary['status'] = 'usage_verification_failed'
    if summary.get('status') == 'completed':
        try:
            summary['verification'] = check_answer((out / 'answer.txt').read_text(encoding='utf-8'))
        except (ValueError, SyntaxError, TypeError, NameError, ZeroDivisionError, KeyError) as exc:
            summary['verification'] = {'checks_passed': False, 'error_type': type(exc).__name__}
            summary['status'] = 'code_verification_failed'
    save_json(out / 'summary.json', summary)
    return summary


def fixed_demo(api, out):
    from run_prepared_codex_session import preflight
    preflight(api, strategy='fixed', model=MODEL)
    settings = load_settings()
    budget = api.budget(settings['account_id'], settings['budget_id'])
    resource = api.call('GET', '/api/2.1/unity-catalog/model-services/' + MODEL)
    expected = {'routing': {'destinations': [{
        'destination_type': 'DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL',
        'pay_per_token_config': {'model': 'models/system.ai.gemma-3-12b-it'},
        'traffic_percentage': 100}]}}
    # Compare relevant values, fail on added policies or routing destinations.
    config = resource.get('config', {})
    destinations = config.get('routing', {}).get('destinations', [])
    if (set(config) != {'routing'} or set(config['routing']) != {'destinations'} or len(destinations) != 1
            or any(destinations[0].get(k) != v for k, v in expected['routing']['destinations'][0].items())
            or destinations[0].get('is_deleted')):
        raise StopLoad('Unreviewed demo route; no inference sent')
    cmd = codex_command()
    secret = secrets.token_urlsafe(32)
    summary = {'demo': 'fixed', 'model': MODEL, 'run_id': out.name,
               'started_at_utc': now(), 'status': 'prepared', 'upstream_requests': 0,
               'budget_before': budget, 'reserved_usd': '0', 'max_output_tokens': MAX_OUTPUT,
               'dbu_price_usd': settings['dbu_price_usd']}
    workspace = out / 'workspace'
    workspace.mkdir()
    home = out / 'codex-home'
    home.mkdir()
    (out / 'prompt.txt').write_text(PROMPT, encoding='utf-8')

    with exclusive_state(STATE):
        ledger = Ledger(STATE, settings['account_id'])

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass  # Never log headers, bearer tokens or prompt content.

            def reject(self, code, message):
                payload = json.dumps({'error': {'message': message}}).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_POST(self):
                if self.path != '/v1/responses' or self.headers.get('Authorization') != 'Bearer ' + secret:
                    return self.reject(403, 'Only the authenticated demo transport is allowed')
                if summary['upstream_requests']:
                    return self.reject(429, 'One-request demonstration completed; retries are blocked')
                try:
                    length = int(self.headers.get('Content-Length', 0))
                    if not 0 < length <= MAX_RAW_BYTES or self.headers.get('Content-Encoding'):
                        raise StopLoad('Oversized or compressed input is not allowed')
                    encoded = bounded_request(json.loads(self.rfile.read(length)))
                    amount = reserve_for(len(encoded))
                    ledger.reserve(amount, out.name)  # Durable BEFORE any upstream request.
                    summary.update(upstream_requests=1, reserved_usd=str(amount),
                                   campaign_reserved_usd=str(ledger.total), input_bytes=len(encoded),
                                   status='attempted')
                    headers = api.headers()
                    for key, value in self.headers.items():
                        if key.lower() in ('user-agent', 'session-id', 'thread-id', 'originator', 'traceparent') or key.lower().startswith('x-codex-'):
                            headers[key] = value  # Real CLI attribution, never invented session metadata.
                    summary['client_session_id'] = self.headers.get('session-id') or self.headers.get('thread-id')
                    summary['client_header_names'] = sorted(k for k in headers if k.lower() != 'authorization')
                    headers['Content-Type'] = 'application/json'
                    headers['Databricks-Ai-Gateway-Request-Tags'] = json.dumps({
                        'event': 'codex_demo', 'strategy': 'fixed', 'run_id': out.name})
                    save_json(out / 'summary.json', summary)
                    with api.http.stream('POST', HOST + '/ai-gateway/codex/v1/responses',
                                         headers=headers, content=encoded, timeout=60) as response:
                        summary['http_status'] = response.status_code
                        self.send_response(response.status_code)
                        self.send_header('Content-Type', response.headers.get('content-type', 'text/event-stream'))
                        self.end_headers()
                        # Save only server response, never the request/credentials.
                        with (out / 'response.sse').open('wb') as evidence:
                            for chunk in response.iter_bytes():
                                evidence.write(chunk)
                                self.wfile.write(chunk)
                                self.wfile.flush()
                    summary['status'] = 'response_received'
                except Exception as exc:
                    summary.update(status='failed', error_type=type(exc).__name__)
                    if isinstance(exc, StopLoad):
                        summary['stop_reason'] = str(exc)
                    try:
                        self.reject(502, 'Demo stopped; inspect summary.json')
                    except (OSError, ValueError):
                        pass
                finally:
                    save_json(out / 'summary.json', summary)

        server = HTTPServer(('127.0.0.1', 0), Handler)
        server.timeout = 2
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        instructions = home / 'demo-instructions.txt'
        instructions.write_text('You are Codex, performing a single synthetic coding demonstration. '
                                'Return the requested Python function concisely. Do not use tools, '
                                'network, filesystem or other agents. Respect the read-only sandbox.', encoding='utf-8')
        config = f'''model = "{MODEL}"
model_provider = "unity_demo"
model_instructions_file = {json.dumps(instructions.as_posix())}
approval_policy = "never"
sandbox_mode = "read-only"
web_search = "disabled"
[skills]
include_instructions = false
[features]
shell_tool = false
[model_providers.unity_demo]
name = "Unity Gateway bounded demo"
base_url = "http://127.0.0.1:{server.server_port}/v1"
env_key = "ALTIA_DEMO_TRANSPORT_KEY"
wire_api = "responses"
request_max_retries = 0
stream_max_retries = 0
supports_websockets = false
'''
        (home / 'config.toml').write_text(config, encoding='utf-8')
        env = dict(os.environ, CODEX_HOME=str(home), ALTIA_DEMO_TRANSPORT_KEY=secret)
        for key in list(env):
            if key.startswith(('OPENAI_', 'AZURE_OPENAI_', 'DATABRICKS_')):
                env.pop(key)
        server_thread.start()
        try:
            with (out / 'codex-events.jsonl').open('w', encoding='utf-8') as stdout, (out / 'codex-stderr.txt').open('w', encoding='utf-8') as stderr:
                result = subprocess.run(cmd + ['exec', '--skip-git-repo-check', '--ephemeral',
                    '-C', str(workspace), '--json', '-o', str(out / 'answer.txt'), '-'],
                    input=PROMPT, text=True, encoding='utf-8', env=env,
                    stdout=stdout, stderr=stderr, timeout=95)
            summary['codex_exit_code'] = result.returncode
        except subprocess.TimeoutExpired:
            summary['status'] = 'watchdog_stopped'
        finally:
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=3)
        answer = out / 'answer.txt'
        summary['answer_present'] = answer.is_file() and bool(answer.read_text(encoding='utf-8').strip())
        summary['status'] = ('completed' if summary.get('http_status') == 200 and
                             summary.get('codex_exit_code') == 0 and summary['answer_present'] else 'failed')
        summary['ended_at_utc'] = now()
        summary['campaign_reserved_usd'] = str(ledger.total)
        save_json(out / 'summary.json', summary)
        summary = review_fixed(out, settings['dbu_price_usd'])
    print(json.dumps(summary, indent=2))
    return 0 if summary['status'] == 'completed' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('demo', choices=['plan', 'fixed', 'smart', 'review'])
    parser.add_argument('--run-dir', type=Path, help='Existing fixed demo evidence (review only, no network)')
    args = parser.parse_args()
    if args.demo == 'review':
        if args.run_dir is None or not args.run_dir.resolve().is_relative_to((ROOT / 'runs').resolve()):
            parser.error('review requires --run-dir inside runs/')
        summary = json.loads((args.run_dir / 'summary.json').read_text(encoding='utf-8'))
        price = summary.get('dbu_price_usd')
        if not price:
            price = json.loads((STATE / 'settings.json').read_text())['dbu_price_usd']
        print(json.dumps(review_fixed(args.run_dir.resolve(), price), indent=2))
        return 0
    if args.demo == 'plan':
        print(json.dumps({'fixed': {'client': 'Codex CLI', 'model': MODEL, 'max_requests': 1,
              'max_output_tokens': MAX_OUTPUT, 'max_reservation_usd': str(reserve_for(MAX_BYTES))},
              'smart': {'harness': 'codex', 'router': 'stable', 'action': 'validate without inference'},
              'campaign_cap_usd': str(HARD_LIMIT)}, indent=2))
        return 0
    out = ROOT / 'runs' / ('demo_codex_' + args.demo + '_' + uuid.uuid4().hex[:12])
    out.mkdir(parents=True)
    api = Api(TENANT)
    try:
        return fixed_demo(api, out) if args.demo == 'fixed' else smart_demo(api, out)
    finally:
        api.close()


if __name__ == '__main__':
    raise SystemExit(main())
