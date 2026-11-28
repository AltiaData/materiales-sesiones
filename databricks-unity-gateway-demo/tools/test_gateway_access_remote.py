"""Prove portal -> Unity Gateway enforcement, restoring the dedicated EXECUTE grant.

Temporarily revokes one demo service grant from the portal principal. Run during
an exclusive demo/test window. Never changes other principals or privileges.
"""
import argparse,asyncio,json,sys,time
from datetime import datetime,timezone,timedelta
from pathlib import Path

import httpx
from azure.identity import AzureCliCredential
from databricks.sdk.service import catalog as c
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError
from deploy_databricks_demo import client as workspace_client
from test_foundry_remote import CASES,validate_body,sanitized

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'services/demo-portal'))
from config import Settings
from gateway import GatewayOAuth,ROUTES,leaves
ORIGIN='https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io'
TENANT='6d20de0d-7ad9-4987-a70d-4f3e06b8194a'
CLIENT='25eb0767-4539-4d2d-94bb-6ddf4b7ce071'
HOST='https://adb-7405608238709314.14.azuredatabricks.net'

async def discover(settings,agent):
    statuses=[]
    async def observed(response):statuses.append(response.status_code)
    async with httpx.AsyncClient(timeout=15) as token_http:
        async with httpx.AsyncClient(auth=GatewayOAuth(settings,token_http),timeout=httpx.Timeout(20,read=75),
                event_hooks={'response':[observed]},follow_redirects=False) as http:
            try:
                async with asyncio.timeout(90):
                    async with streamable_http_client(HOST+'/ai-gateway/mcp-services/'+ROUTES[agent][0],http_client=http) as (r,w,_):
                        async with ClientSession(r,w,read_timeout_seconds=timedelta(seconds=75)) as session:
                            await session.initialize()
                            result=await session.list_tools()
                            return 200 if [t.name for t in result.tools]==[ROUTES[agent][1]] else 502
            except Exception as error:
                if any(isinstance(e,McpError) and e.error.code==-32007 for e in leaves(error)):return 403
                return 403 if 403 in statuses else 401 if 401 in statuses else 502

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agent',choices=list(ROUTES),default='revenue')
    args=parser.parse_args()
    secret=json.loads((ROOT/'.local/databricks-secrets/hybrid.json').read_text())['portal']
    settings=Settings(TENANT,CLIENT,frozenset(),HOST,secret['client_id'],ORIGIN,secret['client_secret'])
    directory=ROOT/'runs'/('gateway-access-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    directory.mkdir(parents=True,exist_ok=False)
    service=ROUTES[args.agent][0]
    w=workspace_client()
    def privileges():
        grants=w.grants.get('mcp_service',service)
        return sorted(p.value for a in grants.privilege_assignments or [] if a.principal==secret['client_id'] for p in a.privileges or [])
    before=privileges()
    if 'EXECUTE' not in before:raise RuntimeError('Expected existing explicit EXECUTE; no mutation performed')
    baseline=asyncio.run(discover(settings,args.agent))
    report={'agent':args.agent,'service':service,'principal':secret['client_id'],'before':before,'baseline_discovery':baseline}
    def save():
        (directory/'summary.json').write_text(json.dumps(sanitized(report),indent=2),encoding='utf-8')
    case=CASES[0] if args.agent=='revenue' else CASES[1]
    save()
    if baseline!=200:raise RuntimeError('Baseline Gateway discovery failed; no mutation performed; evidence saved')
    token=AzureCliCredential(tenant_id=TENANT).get_token('api://'+CLIENT+'/.default').token
    try:
        w.grants.update('mcp_service',service,changes=[c.PermissionsChange(principal=secret['client_id'],remove=[c.Privilege.EXECUTE])])
        for _ in range(15):
            state=asyncio.run(discover(settings,args.agent))
            if state==403:break
            time.sleep(2)
        report['revoked_discovery']=state
        if state!=403:raise RuntimeError('Grant revocation did not yield HTTP/MCP access denial')
        other='atencion' if args.agent=='revenue' else 'revenue'
        report['other_service_discovery']=asyncio.run(discover(settings,other))
        with httpx.Client(timeout=60) as http:
            denied=http.post(ORIGIN+'/api/invoke/'+args.agent,json=case.payload,
                headers={'Authorization':'Bearer '+token,'Origin':ORIGIN})
        report['denied']={'http_status':denied.status_code,'body':denied.json()}
        report['gateway_denial_protocol']='MCP -32007 over HTTP 200; portal maps to HTTP 403'
        report['denial_passed']=denied.status_code==403 and denied.json().get('error')=='GATEWAY_ACCESS_DENIED'
        save()
    finally:
        w.grants.update('mcp_service',service,changes=[c.PermissionsChange(principal=secret['client_id'],add=[c.Privilege.EXECUTE])])
        report['after']=privileges()
        report['restored']=report['after']==before
        save()
    if not report['restored']:raise RuntimeError('Grant restoration readback differs; inspect saved evidence')
    for _ in range(15):
        state=asyncio.run(discover(settings,args.agent))
        if state==200:break
        time.sleep(2)
    report['restored_discovery']=state
    with httpx.Client(timeout=250) as http:
        restored=http.post(ORIGIN+'/api/invoke/'+args.agent,json=case.payload,
            headers={'Authorization':'Bearer '+token,'Origin':ORIGIN})
    response=restored.json()
    failures=validate_body(case,restored.status_code,response.get('body'))
    if response.get('gateway',{}).get('service')!=service:failures.append('Missing Gateway route')
    report['restored_invocation']={'http_status':restored.status_code,'request_id':response.get('request_id'),
        'runtime':response.get('runtime'),'gateway':response.get('gateway'),'failures':failures}
    (directory/'restored-response.json').write_text(json.dumps(sanitized(response),ensure_ascii=False,indent=2),encoding='utf-8')
    report['passed']=bool(report.get('denial_passed') and report['restored'] and state==200
                          and report.get('other_service_discovery')==200 and not failures)
    save()
    print(json.dumps({'directory':str(directory),'passed':report['passed'],'denied_http':report['denied']['http_status'],
                      'restored_http':restored.status_code,'permissions_restored':report['restored']}))
    return 0 if report['passed'] else 1

if __name__=='__main__':sys.exit(main())
