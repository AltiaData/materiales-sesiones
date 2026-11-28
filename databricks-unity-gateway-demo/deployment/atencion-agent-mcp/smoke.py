"""Bounded adapter smoke checks. --invoke runs two paid Foundry/MCP cases."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid
import httpx
from azure.identity import AzureCliCredential

ROOT=Path(__file__).resolve().parents[2]
HOST='https://atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io'
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--invoke',action='store_true')
    args=parser.parse_args()
    path=ROOT/'.local/hybrid/atencion-adapter'/('smoke-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json')
    checks=[]
    def check(name,passed,**metadata):
        checks.append(dict(name=name,passed=passed,**metadata))
        path.write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
        print(name,'PASS' if passed else 'FAIL',flush=True)
    with httpx.Client(timeout=30,trust_env=False,follow_redirects=False) as http:
        response=http.get(HOST+'/healthz')
        check('health',response.status_code==200,http_status=response.status_code)
        for title,headers in [('anonymous',{}),('invalid-bearer',{'Authorization':'Bearer invalid'})]:
            response=http.post(HOST+'/mcp',headers=headers,json={})
            check(title,response.status_code==401,http_status=response.status_code)
        token=AzureCliCredential().get_token('https://vault.azure.net/.default').token
        response=http.get('https://kv-mcp-gpkxgdo2dxo7s.vault.azure.net/secrets/atencion-adapter-bearer?api-version=7.4',headers={'Authorization':'Bearer '+token})
        response.raise_for_status()
        bearer=response.json()['value']
        headers={'Authorization':'Bearer '+bearer,'Accept':'application/json, text/event-stream'}
        def rpc(method,params=None):
            return http.post(HOST+'/mcp',headers=headers,json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}},timeout=240)
        response=rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'adapter-smoke','version':'1'}})
        check('initialize',response.status_code==200,http_status=response.status_code)
        response=rpc('tools/list')
        names=[t['name'] for t in response.json()['result']['tools']]
        check('single-tool',names==['consultar_atencion'],tool_names=names)
        if args.invoke:
            for name,booking,expected in [('flexible','900020001',200),('missing','999999999',502)]:
                request_id=str(uuid.uuid4())
                response=rpc('tools/call',{'name':'consultar_atencion','arguments':{'booking_id':booking,'request':'Quiero cambiar fechas.','request_id':request_id}})
                result=response.json()['result']['structuredContent']
                result=result.get('result',result)
                body=result.get('body',{})
                valid_body=(body.get('human_review_required') is True and bool(body.get('draft'))) if expected==200 else (body.get('error')=='MCP_TOOL_ERROR' and 'draft' not in body)
                passed=result.get('status')==expected and result.get('request_id')==request_id and result.get('session_cleanup')=='stopped' and result.get('runtime')=='microsoft_foundry' and valid_body and bool(result.get('session_id')) and bool(result.get('invocation_id'))
                check(name,passed,http_status=response.status_code,upstream_status=result.get('status'),request_id=request_id,session_id=result.get('session_id'),invocation_id=result.get('invocation_id'),session_cleanup=result.get('session_cleanup'),error=result.get('body',{}).get('error'))
    return 0 if all(c['passed'] for c in checks) else 1
if __name__=='__main__':
    raise SystemExit(main())
