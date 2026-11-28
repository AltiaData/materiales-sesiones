"""Deploy the Revenue agent to Databricks Apps with its own runtime identity."""
import argparse
from datetime import datetime, timezone, timedelta
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from databricks.sdk.errors import NotFound
from databricks.sdk.service import apps, catalog, sql, workspace
from deploy_databricks_demo import client

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'services/revenue-databricks'
STATE = ROOT / '.local/hybrid/revenue'
APP = 'mcp-mallorca-revenue'
REMOTE = '/Shared/mallorca-unity-gateway-demo/revenue-app'
WAREHOUSE = '201bbfe6ad473483'


def save(name, value):
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / name).write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')


def app_state(app):
    state = {key: getattr(app, key, None) for key in ('name', 'url', 'id', 'service_principal_id',
             'service_principal_client_id', 'service_principal_name', 'oauth2_app_client_id')}
    state.update(app_status=app.app_status.as_dict() if app.app_status else None,
                 compute_status=app.compute_status.as_dict() if app.compute_status else None,
                 active_deployment_id=app.active_deployment.deployment_id if app.active_deployment else None)
    save('app.json', state)
    return state


def ensure_app(w):
    try:
        app = w.apps.get(APP)
    except NotFound:
        w.apps.create(apps.App(name=APP, description='Revenue agent: fixed SQL and governed model workflow, exposed via MCP',
            default_source_code_path='/Workspace' + REMOTE, compute_size=apps.ComputeSize.MEDIUM,
            forward_user_access_token=False), no_compute=True)
        app = w.apps.get(APP)
    deadline = time.monotonic() + 120
    while (not app.service_principal_client_id or not (app.url or '').startswith('https://')) and time.monotonic() < deadline:
        time.sleep(2)
        app = w.apps.get(APP)
    if not app.service_principal_client_id or not (app.url or '').startswith('https://'):
        app_state(app)
        raise RuntimeError('App identity/URL provisioning is still pending; inspect app state before retrying')
    print(json.dumps(app_state(app)))
    return app


def provision_grants(w, app):
    principal = app.service_principal_client_id
    if not principal:
        raise RuntimeError('Databricks Apps did not supply its service principal')
    granted = []
    for typ, name, privilege in [
        ('catalog', 'mallorca_hospitality', catalog.Privilege.USE_CATALOG),
        ('schema', 'mallorca_hospitality.demo_public', catalog.Privilege.USE_SCHEMA),
        ('schema', 'mallorca_hospitality.ai', catalog.Privilege.USE_SCHEMA),
        ('table', 'mallorca_hospitality.demo_public.booking_weekly', catalog.Privilege.SELECT),
        ('table', 'mallorca_hospitality.demo_public.performance_daily', catalog.Privilege.SELECT),
        ('model_service', 'mallorca_hospitality.ai.revenue_llm', catalog.Privilege.EXECUTE),
    ]:
        w.grants.update(typ, name, changes=[catalog.PermissionsChange(principal=principal, add=[privilege])])
        granted.append({'type': typ, 'name': name, 'privilege': privilege.value})
    w.warehouses.update_permissions(WAREHOUSE, access_control_list=[sql.WarehouseAccessControlRequest(
        service_principal_name=principal, permission_level=sql.WarehousePermissionLevel.CAN_USE)])
    granted.append({'type': 'warehouse', 'name': WAREHOUSE, 'privilege': 'CAN_USE'})
    save('grants.json', {'principal': principal, 'grants': granted})


def upload(w, app):
    w.workspace.mkdirs(REMOTE + '/core')
    host = urlsplit(app.url).hostname
    if not host or not host.endswith('.databricksapps.com'):
        raise RuntimeError('Unexpected app URL')
    content = {name: (SOURCE / name).read_bytes() for name in ('app.py', 'requirements.txt')}
    content['app.yaml'] = (SOURCE / 'app.yaml').read_text(encoding='utf-8').replace('REPLACED_BY_DEPLOY_SCRIPT', host).encode()
    for name in ('revenue_demo.py', 'gateway_client.py', 'auth_runtime.py'):
        content['core/' + name] = (ROOT / 'demo_unity_gateway' / name).read_bytes()
    for name, data in content.items():
        w.workspace.upload(REMOTE + '/' + name, data, format=workspace.ImportFormat.RAW, overwrite=True)
    info = w.workspace.get_status(REMOTE)
    w.workspace.update_permissions('directories', str(info.object_id), access_control_list=[
        workspace.WorkspaceObjectAccessControlRequest(service_principal_name=app.service_principal_client_id,
            permission_level=workspace.WorkspaceObjectPermissionLevel.CAN_READ)])
    save('source-manifest.json', {'uploaded_at': datetime.now(timezone.utc).isoformat(), 'remote': REMOTE,
        'files': {name: hashlib.sha256(data).hexdigest() for name, data in content.items()}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--create-only', action='store_true')
    parser.add_argument('--status', action='store_true')
    parser.add_argument('--grant-caller', help='Databricks service principal client ID granted CAN USE on this app')
    args = parser.parse_args()
    w = client()
    app = ensure_app(w)
    if args.grant_caller:
        w.apps.update_permissions(APP, access_control_list=[apps.AppAccessControlRequest(
            service_principal_name=args.grant_caller, permission_level=apps.AppPermissionLevel.CAN_USE)])
        print('Caller CAN USE granted')
        return
    if args.status or args.create_only:
        return
    provision_grants(w, app)
    upload(w, app)
    if not app.compute_status or app.compute_status.state != apps.ComputeState.ACTIVE:
        print('Starting Databricks Apps compute', flush=True)
        app = w.apps.start(APP).result(timeout=timedelta(minutes=10))
        app_state(app)
    print('Deploying Revenue agent snapshot', flush=True)
    deployment = w.apps.deploy(APP, apps.AppDeployment(source_code_path='/Workspace' + REMOTE,
        mode=apps.AppDeploymentMode.SNAPSHOT)).result(timeout=timedelta(minutes=10))
    save('deployment.json', deployment.as_dict())
    app_state(w.apps.get(APP))
    print(json.dumps({'deployment_id': deployment.deployment_id, 'status': deployment.status.as_dict() if deployment.status else None}))


if __name__ == '__main__':
    main()
