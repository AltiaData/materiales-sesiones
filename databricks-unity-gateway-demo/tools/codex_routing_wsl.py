"""Start/status/stop the isolated WSL host using Azure CLI authentication in RAM."""
import argparse
from pathlib import Path
import json
import subprocess

from generate_gateway_load import Api, TENANT, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('start', 'status', 'stop', 'check'))
    args = parser.parse_args()
    token = Api(TENANT).headers()['Authorization'].removeprefix('Bearer ')
    windows_path = str(ROOT / 'tools/codex_routing_wsl_host.py').replace('\\', '/')
    linux_path = '/mnt/' + windows_path[0].lower() + windows_path[2:]
    command = ['wsl', '-d', 'Ubuntu', '--', '/home/adminsql/.local/share/altia-codex-routing/venv/bin/python', linux_path]
    try:
        result = subprocess.run(command, input=json.dumps({'mode': args.mode, 'token': token}),
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=65)
    except subprocess.TimeoutExpired:
        print('Timeout del cliente. Consulta status antes de reintentar; no se han enviado prompts.')
        return 2
    output = (result.stdout + result.stderr).replace(token, '[REDACTED]')
    local = ROOT / '.local/codex-routing'
    local.mkdir(parents=True, exist_ok=True)
    (local / ('wsl-' + args.mode + '.txt')).write_text(output, encoding='utf-8')
    print(output)
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
