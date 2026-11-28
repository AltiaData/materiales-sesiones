"""Copy only nonsecret deployment coordinates into the selected azd environment."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT / 'deployment/foundry/revenue'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--vault-url', required=True)
    args = parser.parse_args()
    data = json.loads((ROOT / '.local/databricks-secrets/runtime.json').read_text(encoding='utf-8'))
    values = {
        'DATABRICKS_HOST': data['REVENUE_DB_HOST'],
        'REVENUE_DB_CLIENT_ID': data['REVENUE_DB_CLIENT_ID'],
        'AGENT_DB_CLIENT_ID': data['AGENT_DB_CLIENT_ID'],
        'REVENUE_SQL_WAREHOUSE_ID': data['REVENUE_SQL_WAREHOUSE_ID'],
        'KEY_VAULT_URL': args.vault_url.rstrip('/'),
    }
    executable = shutil.which('azd')
    if not executable:
        raise RuntimeError('azd must be on PATH')
    for key, value in values.items():
        subprocess.run([executable, 'env', 'set', key, value], cwd=PROJECT,
                       env=os.environ, check=True, capture_output=True)
    print('Configured five nonsecret values; OAuth secrets remain in Key Vault.')


if __name__ == '__main__':
    main()
