"""Authenticate, inspect and manage this demo's Omnigent host. No inference.

Run with .local/codex-routing/venv/Scripts/python.exe. Azure CLI credentials
stay in memory; Omnigent state/config are separate from the user's installation.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from generate_gateway_load import Api, HOST, TENANT, ROOT, load_settings, now, save_json

RUNTIME = ROOT / '.local/codex-routing'
SERVER = HOST + '/api/2.0/omnigent'


def child_environment(token):
    env = os.environ.copy()
    # Prevent ambient provider/auth settings from selecting another destination.
    for key in list(env):
        if key.startswith(('DATABRICKS_', 'OPENAI_', 'ANTHROPIC_', 'OMNIGENT_')):
            del env[key]
    env.update(DATABRICKS_HOST=HOST, DATABRICKS_TOKEN=token,
               OMNIGENT_DATA_DIR=str(RUNTIME / 'state'),
               OMNIGENT_CONFIG_HOME=str(RUNTIME / 'config'),
               PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    env['PATH'] = os.pathsep.join((str(RUNTIME / 'bin'), str(RUNTIME / 'venv/Scripts'), env.get('PATH', '')))
    return env


def inspect(api):
    settings = load_settings()
    user = api.call('GET', '/api/2.0/preview/scim/v2/Me')
    response = api.http.get(SERVER + '/v1/info', headers=api.headers(), timeout=25)
    try:
        info = response.json()
    except ValueError:
        info = {}
    if not isinstance(info, dict):
        info = {}
    result = dict(checked_at_utc=now(), workspace=HOST, user=user.get('userName'),
                  budget=api.budget(settings['account_id'], settings['budget_id']),
                  omnigent_http_status=response.status_code,
                  omnigent={key: info[key] for key in (
                      'version', 'server_version', 'smart_routing_enabled', 'single_user',
                      'accounts_enabled', 'detail') if key in info},
                  inference_calls=0)
    save_json(RUNTIME / 'inspection.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('inspect', 'start', 'status', 'stop'))
    args = parser.parse_args()
    api = Api(TENANT)
    if args.mode in ('inspect', 'start'):
        result = inspect(api)
        print(json.dumps(result, indent=2, ensure_ascii=False), flush=True)
        if args.mode == 'inspect':
            return 0 if result['omnigent_http_status'] == 200 else 2
        if result['omnigent_http_status'] != 200:
            print('El backend de Omnigent no está disponible: no se arranca un host que no pueda registrarse.')
            return 2
    executable = RUNTIME / 'venv/Scripts/omni.exe'
    if not executable.is_file():
        print('Ejecuta primero tools/setup_codex_routing.ps1', file=sys.stderr)
        return 2
    for folder in ('state', 'config'):
        (RUNTIME / folder).mkdir(parents=True, exist_ok=True)
    token = api.headers()['Authorization'].removeprefix('Bearer ')
    env = child_environment(token)
    commands = {
        'start': ['host', '--server', HOST, '--background', '--no-open', '--non-interactive'],
        'status': ['host', 'status', '--server', HOST, '--sessions', '--json'],
        'stop': ['host', 'stop', '--server', HOST],
    }
    # CLI output stays local; sanitize bearer in case an upstream diagnostic echoes it.
    try:
        result = subprocess.run([str(executable), *commands[args.mode]], env=env,
                                cwd=RUNTIME, capture_output=True, text=True, encoding='utf-8',
                                errors='replace', timeout=55)
    except subprocess.TimeoutExpired:
        print('El cliente superó 55 s. Consulta status antes de reintentar; no se enviaron prompts.')
        return 2
    output = (result.stdout + result.stderr).replace(token, '[REDACTED]')
    (RUNTIME / (args.mode + '.txt')).write_text(output, encoding='utf-8')
    print(output)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
