"""Pause/resume only the named demo compute; never delete resources or secrets."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.local/power/state.json'
SUBSCRIPTION = '7ed24906-4255-4fb0-b9af-e5fea5237915'
GROUP = 'rg-databricks'
HOST = 'https://adb-7405608238709314.14.azuredatabricks.net'
APP = 'mcp-mallorca-revenue'
WAREHOUSE = '201bbfe6ad473483'
CONTAINERS = ('mallorca-demo-portal', 'atencion-agent-mcp', 'booking-mcp')
SCOPE = dict(subscription=SUBSCRIPTION, group=GROUP, host=HOST,
             app=APP, warehouse=WAREHOUSE)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def save(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    with temporary.open('w', encoding='utf-8') as stream:
        stream.write(json.dumps(state, indent=2) + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    # Windows scanners may briefly hold the destination without delete sharing.
    # Keep atomic replacement: never delete the recovery snapshot to bypass it.
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.1)


@contextmanager
def exclusive(path):
    """Do not let two terminals overwrite the recovery snapshot."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_suffix('.lock')
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError(f'Hay otra operacion o un bloqueo pendiente: {lock}') from None
    try:
        os.write(fd, str(os.getpid()).encode('ascii'))
        os.close(fd)
        yield
    finally:
        lock.unlink()


class Cloud:
    def __init__(self):
        from deploy_databricks_demo import client
        self.az_path = shutil.which('az')
        if not self.az_path:
            raise RuntimeError('Azure CLI no esta instalado o no esta en PATH.')
        self.w = client()
        if self.w.config.host.rstrip('/') != HOST:
            raise RuntimeError('El workspace configurado no coincide con el de la demo.')

    def az(self, *args):
        result = subprocess.run(
            [self.az_path, *args, '--subscription', SUBSCRIPTION,
             '--only-show-errors', '-o', 'json'],
            capture_output=True, text=True, encoding='utf-8', timeout=300)
        if result.returncode:
            raise RuntimeError(f'Azure CLI fallo ({result.returncode}): {" ".join(args[:3])}. '
                               'Comprobar la sesion y los permisos de Azure CLI.')
        return json.loads(result.stdout) if result.stdout.strip() else None

    def inventory(self):
        # Project only non-secret metadata. These reads do not wake compute.
        def azure():
            apps = self.az('containerapp', 'list', '-g', GROUP, '--query',
                '[].{name:name,latest:properties.latestRevisionName,'
                'mode:properties.configuration.activeRevisionsMode,'
                'min_replicas:properties.template.scale.minReplicas}')
            selected = {a['name']: a for a in apps if a['name'] in CONTAINERS}
            if set(selected) != set(CONTAINERS):
                raise RuntimeError('Falta alguna Container App de la demo; no se modifico nada.')
            for name, item in selected.items():
                item['revisions'] = self.az('containerapp', 'revision', 'list',
                    '-g', GROUP, '-n', name, '--all', '--query',
                    '[].{name:name,active:properties.active}')
            return selected

        def databricks():
            app = self.w.apps.get(APP).as_dict()
            wh = self.w.warehouses.get(WAREHOUSE).as_dict()
            return dict(app_compute=app.get('compute_status', {}).get('state'),
                        app_status=app.get('app_status', {}).get('state'),
                        warehouse_state=wh.get('state'),
                        warehouse_auto_stop_mins=wh.get('auto_stop_mins'))

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, d = pool.submit(azure), pool.submit(databricks)
            return dict(containers=a.result(), **d.result())

    def revision(self, name, revision, active):
        self.az('containerapp', 'revision', 'activate' if active else 'deactivate',
                '-g', GROUP, '-n', name, '--revision', revision)

    def app(self, active):
        operation = self.w.apps.start(APP) if active else self.w.apps.stop(APP)
        operation.result(timeout=timedelta(minutes=10))

    def warehouse(self, active):
        operation = self.w.warehouses.start(WAREHOUSE) if active else self.w.warehouses.stop(WAREHOUSE)
        operation.result(timeout=timedelta(minutes=10))


def active_revisions(item):
    return {r['name'] for r in item['revisions'] if r['active']}


def validate_inventory(current):
    if current['app_compute'] not in ('ACTIVE', 'STOPPED'):
        raise RuntimeError('Revenue esta en transicion; esperar y consultar Estado.')
    for name, item in current['containers'].items():
        if item['mode'] != 'Single' or len(active_revisions(item)) > 1:
            raise RuntimeError(f'{name}: se requiere modo Single; revisar el reparto de trafico.')


def validate_snapshot(state, current):
    if state.get('version') != 1 or state.get('scope') != SCOPE:
        raise RuntimeError('El estado guardado no corresponde a esta demo.')
    if state.get('phase') not in ('stopping', 'stopped', 'starting', 'restored'):
        raise RuntimeError('Fase de recuperacion no reconocida.')
    saved = state['before']
    validate_inventory(saved)
    if set(saved['containers']) != set(CONTAINERS):
        raise RuntimeError('Lista de recursos guardada no valida.')
    for name in CONTAINERS:
        previous, now = saved['containers'][name], current['containers'][name]
        if previous['latest'] != now['latest']:
            raise RuntimeError(f'{name}: se ha desplegado otra revision; revisar antes de restaurar.')
        known = {r['name'] for r in now['revisions']}
        for revision in active_revisions(previous):
            if not re.fullmatch(re.escape(name) + r'--[a-z0-9-]+', revision) or revision not in known:
                raise RuntimeError(f'{name}: revision guardada inexistente o no valida.')
        if not active_revisions(now) <= active_revisions(previous):
            raise RuntimeError(f'{name}: otra revision ha sido activada; no se alterara.')


def plan(action, before, current, include_warehouse):
    actions = []
    starting = action == 'Arrancar'
    if include_warehouse:
        if current['warehouse_state'] not in ('RUNNING', 'STOPPED'):
            raise RuntimeError('SQL Warehouse en transicion; esperar antes de operar.')
        target = starting and before['warehouse_state'] == 'RUNNING'
        if (current['warehouse_state'] == 'RUNNING') != target:
            actions.append(('warehouse', WAREHOUSE, target))
    app_target = starting and before['app_compute'] == 'ACTIVE'
    if (current['app_compute'] == 'ACTIVE') != app_target:
        actions.append(('app', APP, app_target))
    for name in reversed(CONTAINERS):
        desired = active_revisions(before['containers'][name]) if starting else set()
        actual = active_revisions(current['containers'][name])
        for revision in sorted(actual - desired):
            actions.append(('revision', name, revision, False))
        for revision in sorted(desired - actual):
            actions.append(('revision', name, revision, True))
    # Stop the public entry first; start dependencies before opening it again.
    return actions if starting else list(reversed(actions))


def operate(cloud, action, path=STATE, include_warehouse=False, dry_run=False):
    current = cloud.inventory()
    if action == 'Estado':
        print(json.dumps(current, indent=2))
        return
    validate_inventory(current)
    state = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    if state:
        # A completed cycle can be replaced on the next stop, never mid-cycle.
        if action == 'Detener' and state.get('phase') == 'restored':
            state = None
        else:
            validate_snapshot(state, current)
    if action == 'Arrancar' and state is None:
        raise RuntimeError('No hay estado previo. Arrancar restaura una parada realizada con este script.')
    if state is None:
        state = dict(version=1, scope=SCOPE, before=current, phase='stopping',
                     include_warehouse=include_warehouse, created_at=utc_now())
    elif action == 'Detener':
        if state['phase'] == 'starting':
            raise RuntimeError('Arranque incompleto: repetir Arrancar antes de otra parada.')
        if state['include_warehouse'] != include_warehouse:
            raise RuntimeError('Repetir Detener con la misma opcion IncluirWarehouse del primer intento.')
    actions = plan(action, state['before'], current, state['include_warehouse'])
    print(json.dumps({'accion': action, 'simulacion': dry_run,
                      'incluye_warehouse': state['include_warehouse'], 'operaciones': actions}, indent=2))
    if dry_run:
        return
    if action == 'Arrancar' and state['phase'] == 'restored':
        print('El ciclo ya esta restaurado. No se modifica el estado posterior de los recursos.')
        return
    state['phase'] = 'starting' if action == 'Arrancar' else 'stopping'
    save(path, state)  # Must be durable before the first mutation.
    for item in actions:
        print(f'Aplicando: {item}', flush=True)
        if item[0] == 'revision':
            cloud.revision(*item[1:])
        elif item[0] == 'app':
            cloud.app(item[-1])
        else:
            cloud.warehouse(item[-1])
    after = cloud.inventory()
    validate_inventory(after)
    validate_snapshot(state, after)
    if plan(action, state['before'], after, state['include_warehouse']):
        raise RuntimeError('Estado final aun no confirmado. Consultar Estado y repetir la operacion.')
    if action == 'Arrancar' and state['before']['app_compute'] == 'ACTIVE' and after['app_status'] != 'RUNNING':
        raise RuntimeError('Compute activo, pero Revenue no esta RUNNING. Revisar logs y repetir Arrancar.')
    state.update(phase='restored' if action == 'Arrancar' else 'stopped',
                 checked_at=utc_now(), after=after)
    save(path, state)
    print('Estado final confirmado. No se han invocado agentes ni ejecutado consultas SQL.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['Estado', 'Detener', 'Arrancar'])
    parser.add_argument('--include-warehouse', action='store_true')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    if args.include_warehouse and args.action != 'Detener':
        parser.error('--include-warehouse solo se usa al detener; Arrancar lee el estado guardado.')
    try:
        cloud = Cloud()
        if args.action == 'Estado' or args.dry_run:
            operate(cloud, args.action, include_warehouse=args.include_warehouse, dry_run=args.dry_run)
        else:
            with exclusive(STATE):
                operate(cloud, args.action, include_warehouse=args.include_warehouse)
        return 0
    except Exception as exc:
        print(f'ERROR ({type(exc).__name__}): {exc}', file=sys.stderr)
        print('No se ha borrado la configuracion. Conservar .local/power y revisar Estado antes de reintentar.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
