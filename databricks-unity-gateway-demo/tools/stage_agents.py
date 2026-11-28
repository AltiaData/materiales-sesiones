"""Copy a fixed allowlist of core modules into the Foundry source package."""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
MODULES = ('revenue_demo.py', 'atencion_demo.py', 'check_booking_mcp.py', 'gateway_client.py', 'auth_runtime.py')


def stage():
    source = ROOT / 'demo_unity_gateway'
    target = ROOT / 'deployment/foundry/revenue/src/hospitality-agents/_demo'
    target.mkdir(parents=True, exist_ok=True)
    for name in MODULES:
        shutil.copyfile(source / name, target / name)
    extra = [p.name for p in target.iterdir() if p.is_file() and p.name not in MODULES]
    if extra:
        raise RuntimeError('Unexpected files in generated source; inspect before packaging')
    print(f'Staged {len(MODULES)} reviewed Python modules; no environment files copied.')


if __name__ == '__main__':
    stage()
