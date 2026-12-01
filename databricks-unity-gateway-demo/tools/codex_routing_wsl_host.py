"""WSL host helper. Receives a short-lived bearer on stdin, never in argv/files."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from codex_inference_binding import bind_codex, DEFAULT_MODEL

HOST = 'https://adb-7405608238709314.14.azuredatabricks.net'
runtime = Path.home() / '.local/share/altia-codex-routing'
payload = json.load(sys.stdin)
mode = payload['mode']
if mode not in ('start', 'status', 'stop', 'check'):
    raise ValueError('Unsupported host operation')
token = payload['token']
env = os.environ.copy()
for key in list(env):
    if key.startswith(('DATABRICKS_', 'OPENAI_', 'ANTHROPIC_', 'OMNIGENT_')):
        del env[key]
env.update(DATABRICKS_HOST=HOST, DATABRICKS_TOKEN=token, DATABRICKS_BEARER=token,
           DATABRICKS_CONFIG_PROFILE='demo', DATABRICKS_CONFIG_FILE=str(runtime / 'databrickscfg'),
           OMNIGENT_CONFIG_HOME=str(runtime / 'config'), OMNIGENT_DATA_DIR=str(runtime / 'state'),
           # Explicit provider credential forwarding supported by Omnigent.
           # The short-lived bearer stays in process memory, never in config.
           OMNIGENT_RUNNER_ENV_PASSTHROUGH='DATABRICKS_TOKEN,DATABRICKS_BEARER',
           CODEX_HOME=str(runtime / 'codex-home'),
           PATH=':'.join(str(runtime / p) for p in (
               'node-v24.16.0-linux-x64/bin', 'node-tools/node_modules/.bin', 'venv/bin', 'bin'))
                + ':/usr/local/bin:/usr/bin:/bin',
           PYTHONUTF8='1')
for directory in ('config', 'state', 'codex-home', 'workspaces'):
    (runtime / directory).mkdir(parents=True, exist_ok=True)
if mode == 'start':
    (runtime / 'databrickscfg').write_text(f'[demo]\nhost = {HOST}\nauth_type = pat\n')
    import yaml
    config_path = runtime / 'config/config.yaml'
    existing = yaml.safe_load(config_path.read_text()) if config_path.exists() else {}
    config = existing or {}
    if config_path.exists():
        backup = config_path.with_name('config.before-uc-binding.yaml')
        if not backup.exists():
            shutil.copyfile(config_path, backup)
    config.setdefault('providers', {})['demo'] = {
        'kind': 'databricks', 'profile': 'demo', 'default': 'openai'}
    config['server'] = HOST
    config_path.write_text(json.dumps(bind_codex(config), indent=2))
    source = Path(__file__).resolve().parents[1] / 'demo_unity_gateway/smart_routing_codex'
    for name in ('occupancy', 'allocation'):
        destination = runtime / 'workspaces' / name
        if not destination.exists():
            shutil.copytree(source / name, destination)
            shutil.copyfile(source / 'INSTRUCTIONS.txt', destination / 'AGENTS.md')
commands = {
    'start': ['host', '--server', HOST, '--background', '--no-open', '--non-interactive'],
    'status': ['host', 'status', '--server', HOST, '--sessions', '--json'],
    'stop': ['host', 'stop', '--server', HOST],
}
if mode == 'check':
    os.environ.clear()
    os.environ.update(env)
    from omnigent.gateway_inference import gateway_inference_map
    from omnigent.harnesses.codex_native.app_server import native_codex_launch_base_url, resolve_native_codex_launch
    from omnigent.inner.codex_executor import _clean_codex_env, _databricks_codex_auth_command
    from omnigent.inference_config import resolve_bound_model, ModelNotAllowedError
    from omnigent.onboarding.provider_config import load_config
    # Exercise the actual native child environment and auth command without
    # printing its output. SDK authentication alone misses this failure mode.
    auth = subprocess.run(['sh', '-c', _databricks_codex_auth_command(HOST, 'demo')],
                          env=_clean_codex_env(), capture_output=True, text=True, timeout=25)
    auth_ok = auth.returncode == 0 and auth.stdout.strip() == token
    config = load_config()
    try:
        resolve_bound_model(config, 'codex-native', 'gpt-6.1-terra')
        stale_blocked = False
    except ModelNotAllowedError:
        stale_blocked = True
    launch = resolve_native_codex_launch(model=None)
    print(json.dumps({'gateway_inference': gateway_inference_map(),
                      'codex_base_url': native_codex_launch_base_url(launch),
                      'resolved_default_model': launch.model,
                      'retired_model_blocked': stale_blocked,
                      'native_auth_valid': auth_ok,
                      'native_inference_tested': False}))
    raise SystemExit(0 if auth_ok and stale_blocked and launch.model == DEFAULT_MODEL else 2)
result = subprocess.run([str(runtime / 'venv/bin/omni'), *commands[mode]],
                        env=env, cwd=runtime, capture_output=True, text=True, timeout=55)
print((result.stdout + result.stderr).replace(token, '[REDACTED]'))
raise SystemExit(result.returncode)
