"""Provision dedicated callers and MCP registrations for the hybrid demo.

Secrets remain in the ACL-restricted local directory and Key Vault/UC connections.
Never changes the existing booking MCP or the agents' Databricks identities.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from azure.identity import AzureCliCredential
from databricks.sdk.errors import NotFound
from databricks.sdk.service import catalog as c, iam
from deploy_databricks_demo import client

ROOT=Path(__file__).resolve().parents[1]
PRIVATE=ROOT/'.local/databricks-secrets/hybrid.json'
PUBLIC=ROOT/'.local/hybrid/gateway.json'
CATALOG='mallorca_hospitality'
HOST='https://adb-7405608238709314.14.azuredatabricks.net'
VAULT='https://kv-mcp-gpkxgdo2dxo7s.vault.azure.net'
SERVICES={'revenue':'revenue_agent_mcp','atencion':'atencion_agent_mcp'}

def save(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')

def vault(method,name,value=None):
    token=AzureCliCredential().get_token('https://vault.azure.net/.default').token
    result=httpx.request(method,VAULT+'/secrets/'+name,params={'api-version':'7.4'},
        headers={'Authorization':'Bearer '+token},json={'value':value} if value is not None else None,timeout=30)
    if not result.is_success:raise RuntimeError('Key Vault operation failed: '+str(result.status_code))
    return result.json()

def principals(w):
    if not PRIVATE.parent.is_dir():raise RuntimeError('Private ACL directory must already exist')
    private=json.loads(PRIVATE.read_text()) if PRIVATE.exists() else {}
    public={}
    for key,name in [('portal','sp_mallorca_portal_gateway'),('revenue_connection','sp_mallorca_gateway_revenue')]:
        matches=list(w.service_principals.list(filter=f'displayName eq "{name}"'))
        if len(matches)>1:raise RuntimeError('Ambiguous principal')
        sp=matches[0] if matches else w.service_principals.create(display_name=name,active=True,
                entitlements=[iam.ComplexValue(value='workspace-access')])
        if key not in private:
            secret=w.api_client.do('POST',f'/api/2.0/accounts/servicePrincipals/{sp.id}/credentials/secrets',
                body={'account_id':w.config.account_id,'lifetime':'604800s'},
                headers={'Accept':'application/json','Content-Type':'application/json',
                         'X-Databricks-Workspace-Id':'7405608238709314'})
            private[key]={'client_id':sp.application_id,'client_secret':secret['secret'],
                          'secret_id':secret['id'],'expires_at':secret.get('expire_time')}
            save(PRIVATE,private)
        if private[key]['client_id']!=sp.application_id:raise RuntimeError('Principal does not match private state')
        public[key]={'client_id':sp.application_id,'principal_id':sp.id,'display_name':name,
                     'expires_at':private[key].get('expires_at')}
        if key=='portal':
            for kind,name2,permission in [('catalog',CATALOG,c.Privilege.USE_CATALOG),
                                        ('schema',CATALOG+'.ai',c.Privilege.USE_SCHEMA)]:
                w.grants.update(kind,name2,changes=[c.PermissionsChange(principal=sp.application_id,add=[permission])])
    vault('PUT','portal-gateway-client-secret',private['portal']['client_secret'])
    public.update(workspace_host=HOST,services={k:CATALOG+'.ai.'+v for k,v in SERVICES.items()})
    save(PUBLIC,public)
    print(json.dumps(public))

def register(w,agent,url,app_name=None):
    parsed=urlsplit(url)
    expected_path='/api/mcp' if agent=='revenue' else '/mcp'
    if parsed.scheme!='https' or parsed.username or parsed.query or parsed.fragment or parsed.path!=expected_path:
        raise ValueError('Expected exact HTTPS MCP endpoint')
    private=json.loads(PRIVATE.read_text())
    public=json.loads(PUBLIC.read_text())
    connection=agent+'_agent_http'
    options={'host':'https://'+parsed.netloc,'port':'443','base_path':expected_path}
    if agent=='revenue':
        if not (parsed.hostname or '').endswith('.azure.databricksapps.com'):raise ValueError('Expected Databricks App')
        creds=private['revenue_connection']
        options.update(client_id=creds['client_id'],client_secret=creds['client_secret'],
                       oauth_scope='all-apis',token_endpoint=HOST+'/oidc/v1/token')
        if not app_name:raise ValueError('App name is required')
        from databricks.sdk.service import apps
        w.apps.update_permissions(app_name,access_control_list=[apps.AppAccessControlRequest(
            service_principal_name=creds['client_id'],permission_level=apps.AppPermissionLevel.CAN_USE)])
    else:
        if parsed.hostname!='atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io':
            raise ValueError('Expected dedicated adapter')
        options['bearer_token']=vault('GET','atencion-adapter-bearer')['value']
    fullname=CATALOG+'.ai.'+connection
    try:
        existing=w.connections.get(fullname)
        if existing.options.get('host')!=options['host'] or existing.options.get('base_path')!=expected_path:
            raise RuntimeError('Existing connection target differs; inspect before changing')
    except NotFound:
        w.connections.create(name=connection,parent='schemas/'+CATALOG+'.ai',connection_type=c.ConnectionType.HTTP,
            options=options,comment='Hybrid demo: Unity Gateway to '+agent+' agent MCP')
    service_name=public['services'][agent]
    tool='ejecutar_revenue' if agent=='revenue' else 'consultar_atencion'
    try:
        service=w.ai_gateway.get_mcp_service('mcp-services/'+service_name)
        if service.config.source_connection.name!='connections/'+fullname:raise RuntimeError('Unexpected service connection')
    except NotFound:
        service=w.ai_gateway.create_mcp_service(parent='schemas/'+CATALOG+'.ai',mcp_service_id=SERVICES[agent],
            mcp_service=c.McpService(comment='Governed '+agent+' agent operation; MCP adaptation, not native Agent Service',
            config=c.McpServiceConfig(source_connection=c.McpServiceConfigSourceConnection(name='connections/'+fullname),
                                      include_tool_selectors=[tool])))
    w.grants.update('mcp_service',service_name,changes=[c.PermissionsChange(
        principal=private['portal']['client_id'],add=[c.Privilege.EXECUTE])])
    public.setdefault('registrations',{})[agent]={'service':service_name,'connection':fullname,'upstream':url,'tool':tool}
    save(PUBLIC,public)
    print(json.dumps(public['registrations'][agent]))

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['principals','register'])
    parser.add_argument('--agent',choices=list(SERVICES))
    parser.add_argument('--url')
    parser.add_argument('--app-name')
    args=parser.parse_args()
    w=client()
    if args.action=='principals':principals(w)
    else:register(w,args.agent,args.url,args.app_name)
