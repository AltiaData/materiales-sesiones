"""Deploy the dedicated Atención MCP adapter without writing bearer credentials to disk."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time

import httpx
from azure.identity import AzureCliCredential

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.local/hybrid/atencion-adapter'
VAULT = 'https://kv-mcp-gpkxgdo2dxo7s.vault.azure.net'
HOST = 'atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io'

def az(*args):
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8', AZURE_CORE_NO_COLOR='true')
    result = subprocess.run([shutil.which('az'), *args], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        raise RuntimeError('Azure command failed: ' + ' '.join(args[:4]) + '\n' + result.stderr[-3500:])
    return json.loads(result.stdout) if result.stdout.strip() else None

def save(name, data):
    (STATE / name).write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

def ensure_secret():
    token = AzureCliCredential().get_token('https://vault.azure.net/.default').token
    with httpx.Client(timeout=30, trust_env=False) as client:
        url = VAULT + '/secrets/atencion-adapter-bearer?api-version=7.4'
        headers = {'Authorization': 'Bearer ' + token}
        response = client.get(url, headers=headers)
        if response.status_code == 404:
            response = client.put(url, headers=headers, json={'value': secrets.token_urlsafe(48), 'contentType': 'MCP dedicated bearer'})
        response.raise_for_status()
        assert len(response.json()['value']) >= 32
        save('secret-metadata.json', {'vault': VAULT, 'secret_name': 'atencion-adapter-bearer', 'configured': True})

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', default='20261127-hybrid-v1')
    parser.add_argument('--digest')
    args = parser.parse_args()
    STATE.mkdir(parents=True, exist_ok=True)
    ensure_secret()
    outputs = az('deployment','group','create','-g','rg-databricks','-n','atencion-adapter-foundation',
        '--template-file','deployment/atencion-agent-mcp/foundation.bicep','--query','properties.outputs','-o','json')
    save('foundation.json', outputs)
    print('Identity and minimum roles provisioned', flush=True)
    digest = args.digest
    if not digest:
        build = az('acr','build','--registry','mallorcamcpgpkxgdo2dxo7s','--image','atencion-agent-mcp:' + args.tag,
            '--file','services/atencion-agent-mcp/Dockerfile','services/atencion-agent-mcp','--no-logs','-o','json')
        save('build.json', build)
        digest = az('acr','repository','show','--name','mallorcamcpgpkxgdo2dxo7s','--image','atencion-agent-mcp:' + args.tag,'--query','digest','-o','json')
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', digest):
        raise ValueError('Invalid image digest')
    print('Image digest: ' + digest, flush=True)
    template = 'deployment/atencion-agent-mcp/app.bicep'
    preview = az('deployment','group','what-if','-g','rg-databricks','-n','atencion-agent-mcp','--template-file',template,'--parameters','imageDigest=' + digest,'--no-pretty-print','-o','json')
    save('what-if.json', preview)
    deployed = az('deployment','group','create','-g','rg-databricks','-n','atencion-agent-mcp','--template-file',template,'--parameters','imageDigest=' + digest,'--query','properties.outputs','-o','json')
    save('app-outputs.json', deployed)
    for attempt in range(24):
        try:
            response = httpx.get('https://' + HOST + '/healthz', timeout=10, trust_env=False)
            if response.status_code == 200 and response.json().get('status') == 'ok':
                revision = az('containerapp','show','-g','rg-databricks','-n','atencion-agent-mcp',
                    '--query','{latest:properties.latestRevisionName,ready:properties.latestReadyRevisionName,image:properties.template.containers[0].image}','-o','json')
                if revision['latest'] == revision['ready'] and revision['image'].endswith('@' + digest):
                    break
        except httpx.HTTPError:
            pass
        print('Waiting for health ' + str(attempt + 1), flush=True)
        time.sleep(5)
    else:
        raise RuntimeError('Deployment did not become healthy')
    status = az('containerapp','show','-g','rg-databricks','-n','atencion-agent-mcp','--query',
        '{name:name,state:properties.provisioningState,running:properties.runningStatus,revision:properties.latestReadyRevisionName,image:properties.template.containers[0].image,fqdn:properties.configuration.ingress.fqdn,identity:identity}','-o','json')
    save('app-status.json',status)
    save('deployment-health.json',{'ready':True,'checked_at_utc':datetime.now(timezone.utc).isoformat(),'url':'https://' + HOST + '/healthz'})
    print(json.dumps({'healthy':True,'mcp_url':'https://' + HOST + '/mcp','digest':digest}))

if __name__ == '__main__':
    main()
