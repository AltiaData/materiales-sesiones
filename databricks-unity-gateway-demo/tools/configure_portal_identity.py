"""Create/update the dedicated single-tenant, secretless SPA/API registration.

Uses the existing Azure CLI user's Microsoft Graph authorization. It never
starts a login, creates a client secret, or prints access tokens.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from azure.identity import AzureCliCredential
import httpx

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.local/portal/identity.json'
TENANT = '6d20de0d-7ad9-4987-a70d-4f3e06b8194a'
OPERATOR = 'd739fce8-b841-4f06-a7a7-d0cf980eab14'
AZURE_CLI_APP = '04b07795-8ddb-461a-bbee-02f9e1bf7b46'
ORIGIN = 'https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io'
NAME = 'mallorca-demo-portal'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--allow-cli-test-client', action='store_true',
                        help='Preauthorize Azure CLI only for this application access_as_user scope')
    args = parser.parse_args()
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    with AzureCliCredential(tenant_id=TENANT, process_timeout=30) as credential:
        token = credential.get_token('https://graph.microsoft.com/.default').token
    with httpx.Client(base_url='https://graph.microsoft.com/v1.0', timeout=45,
                      headers={'Authorization': 'Bearer ' + token}) as client:
        def graph(method, path, **kwargs):
            response = client.request(method, path, **kwargs)
            if not response.is_success:
                try:
                    code = response.json().get('error', {}).get('code', 'GraphError')
                except ValueError:
                    code = 'GraphError'
                raise RuntimeError(f'Graph {method}: HTTP {response.status_code} {code}')
            return response.json() if response.content else {}

        if state.get('application_object_id'):
            app = graph('GET', '/applications/' + str(uuid.UUID(state['application_object_id'])))
            if app['displayName'] != NAME:
                raise RuntimeError('Saved application is not the dedicated demo registration')
        else:
            existing = graph('GET', '/applications', params={'$filter': "displayName eq 'mallorca-demo-portal'", '$select': 'id,appId,displayName'})['value']
            if existing:
                raise RuntimeError('An application with this name exists without local ownership state; inspect before updating')
            app = graph('POST', '/applications', json={'displayName': NAME, 'signInAudience': 'AzureADMyOrg'})
            state.update(application_object_id=app['id'], client_id=app['appId'])
            STATE.parent.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')

        scope_id = state.get('scope_id') or str(uuid.uuid4())
        state['scope_id'] = scope_id
        STATE.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
        preauthorized = [{'appId': app['appId'], 'delegatedPermissionIds': [scope_id]}]
        if args.allow_cli_test_client:
            preauthorized.append({'appId': AZURE_CLI_APP, 'delegatedPermissionIds': [scope_id]})
        changes = {
            'signInAudience': 'AzureADMyOrg',
            'identifierUris': ['api://' + app['appId']],
            'spa': {'redirectUris': [ORIGIN + '/', 'http://localhost:8080/']},
            'api': {'requestedAccessTokenVersion': 2,
                    'oauth2PermissionScopes': [{
                        'id': scope_id, 'value': 'access_as_user', 'type': 'User', 'isEnabled': True,
                        'adminConsentDisplayName': 'Use the Mallorca demo portal',
                        'adminConsentDescription': 'Run the two demo agents through the authenticated portal.',
                        'userConsentDisplayName': 'Use the Mallorca demo portal',
                        'userConsentDescription': 'Run Revenue and Atención demo requests as yourself.'}],
                    'preAuthorizedApplications': preauthorized},
        }
        # Graph validates preauthorized permission IDs against scopes that
        # already exist, so persist the scope before linking trusted clients.
        current_scope_ids = {scope['id'] for scope in app.get('api', {}).get('oauth2PermissionScopes', [])}
        if scope_id not in current_scope_ids:
            initial = {**changes, 'api': {**changes['api'], 'preAuthorizedApplications': []}}
            graph('PATCH', '/applications/' + app['id'], json=initial)
        graph('PATCH', '/applications/' + app['id'], json=changes)
        principals = graph('GET', '/servicePrincipals', params={'$filter': "appId eq '" + app['appId'] + "'", '$select': 'id,appId'})['value']
        principal = principals[0] if principals else graph('POST', '/servicePrincipals', json={'appId': app['appId']})
        actual = graph('GET', '/applications/' + app['id'], params={'$select': 'id,appId,displayName,signInAudience,identifierUris,spa,api,passwordCredentials,keyCredentials'})
        if actual.get('passwordCredentials') or actual.get('keyCredentials'):
            raise RuntimeError('Dedicated public client unexpectedly has credentials')
        if (actual['signInAudience'] != 'AzureADMyOrg'
                or actual['identifierUris'] != changes['identifierUris']
                or actual['api']['requestedAccessTokenVersion'] != 2
                or set(actual['spa']['redirectUris']) != set(changes['spa']['redirectUris'])
                or {item['appId']: set(item['delegatedPermissionIds']) for item in actual['api']['preAuthorizedApplications']}
                != {item['appId']: set(item['delegatedPermissionIds']) for item in preauthorized}):
            raise RuntimeError('Entra application readback differs from the expected configuration')
        state.update(tenant_id=TENANT, client_id=app['appId'], application_object_id=app['id'],
                     service_principal_id=principal['id'], scope_id=scope_id,
                     scope='api://' + app['appId'] + '/access_as_user', origin=ORIGIN,
                     allowed_object_ids=[OPERATOR], redirect_uris=actual['spa']['redirectUris'],
                     preauthorized_client_ids=[x['appId'] for x in preauthorized],
                     secretless=True, verified_at_utc=datetime.now(timezone.utc).isoformat())
        STATE.write_text(json.dumps(state, indent=2) + '\n', encoding='utf-8')
        print(json.dumps(state))


if __name__ == '__main__':
    main()
