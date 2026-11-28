import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock
import uuid
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from starlette.testclient import TestClient
from app import create_app
from config import Settings
from foundry import FoundryClient, UpstreamError

SETTINGS = Settings('https://unit.services.ai.azure.com/api/projects/demo', str(uuid.uuid4()), 'adapter.example', 'test-bearer-' + 'a' * 48)
REQUEST_ID = str(uuid.uuid4())
PAYLOAD = {'booking_id':'900020001','request':'Cambiar fechas','request_id':REQUEST_ID}

class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.gateway = SimpleNamespace(invoke=AsyncMock(return_value={'status':200,'body':{'agent':'atencion','draft':'Borrador'},'request_id':REQUEST_ID,'session_id':'session','invocation_id':'inv','elapsed_ms':1,'session_cleanup':'stopped'}))
        self.client = TestClient(create_app(SETTINGS,foundry=self.gateway),base_url='https://adapter.example')
        self.client.__enter__()
        self.headers={'Authorization':'Bearer ' + SETTINGS.provider_bearer,'Accept':'application/json, text/event-stream'}
    def tearDown(self):
        self.client.__exit__(None,None,None)
    def rpc(self,method,params=None,headers=None):
        return self.client.post('/mcp',headers=headers or self.headers,json={'jsonrpc':'2.0','id':1,'method':method,'params':params or {}})
    def call(self,args=None,name='consultar_atencion'):
        return self.rpc('tools/call',{'name':name,'arguments':PAYLOAD if args is None else args})
    def result(self,response):
        value=response.json()['result']['structuredContent']
        return value.get('result',value)
    def test_health_public(self):
        self.assertEqual(self.client.get('/healthz').json(),{'status':'ok'})
    def test_missing_bearer(self):
        self.assertEqual(self.client.post('/mcp',json={}).status_code,401)
        self.gateway.invoke.assert_not_called()
    def test_wrong_bearer(self):
        self.assertEqual(self.rpc('tools/list',headers={**self.headers,'Authorization':'Bearer wrong'}).status_code,401)
    def test_duplicate_bearer(self):
        self.assertEqual(self.client.post('/mcp',headers=[('Authorization','Bearer '+SETTINGS.provider_bearer),('Authorization','Bearer '+SETTINGS.provider_bearer)],json={}).status_code,401)
    def test_host(self):
        self.assertEqual(self.rpc('tools/list',headers={**self.headers,'Host':'wrong.example'}).status_code,421)
    def test_origin(self):
        self.assertEqual(self.rpc('tools/list',headers={**self.headers,'Origin':'https://wrong.example'}).status_code,403)
    def test_max_body(self):
        self.assertEqual(self.client.post('/mcp',headers=self.headers,content='x'*16385).status_code,413)
    def test_initialize(self):
        response=self.rpc('initialize',{'protocolVersion':'2025-03-26','capabilities':{},'clientInfo':{'name':'test','version':'1'}})
        self.assertEqual(response.status_code,200)
        self.assertIn('tools',response.json()['result']['capabilities'])
    def test_only_attention_tool(self):
        response=self.rpc('tools/list')
        self.assertEqual([t['name'] for t in response.json()['result']['tools']],['consultar_atencion'])
    def test_call_contract(self):
        result=self.result(self.call())
        self.assertEqual(result['runtime'],'microsoft_foundry')
        self.assertEqual(result['request_id'],REQUEST_ID)
        self.assertEqual(self.gateway.invoke.call_args.args,('atencion',{'booking_id':'900020001','request':'Cambiar fechas'},REQUEST_ID))
    def test_validation(self):
        for args in [dict(PAYLOAD,booking_id='select'),dict(PAYLOAD,request=''),dict(PAYLOAD,request='x'*4001),dict(PAYLOAD,request_id='invalid')]:
            self.assertEqual(self.result(self.call(args))['status'],400)
        self.gateway.invoke.assert_not_called()
    def test_unknown_tool(self):
        self.assertTrue(self.call(name='revenue').json()['result']['isError'])
        self.gateway.invoke.assert_not_called()
    def test_agent_error_preserved(self):
        self.gateway.invoke.return_value={'status':502,'body':{'error':'MCP_TOOL_ERROR'},'request_id':REQUEST_ID,'session_cleanup':'stopped'}
        result=self.result(self.call())
        self.assertEqual(result['status'],502)
        self.assertEqual(result['body']['error'],'MCP_TOOL_ERROR')
    def test_timeout_classified(self):
        self.gateway.invoke.side_effect=UpstreamError(504,'AGENT_TIMEOUT')
        result=self.result(self.call())
        self.assertEqual(result['body']['error'],'AGENT_TIMEOUT')
        self.assertEqual(result['session_cleanup'],'unknown')
    def test_exception_redacted(self):
        self.gateway.invoke.side_effect=RuntimeError('secret-sensitive')
        response=self.call()
        self.assertNotIn('secret-sensitive',response.text)
        self.assertEqual(self.result(response)['status'],500)

class StartupTests(unittest.TestCase):
    def test_real_lifespan(self):
        with TestClient(create_app(SETTINGS),base_url='https://adapter.example') as client:
            self.assertEqual(client.get('/readyz').status_code,200)

class FoundryTests(unittest.IsolatedAsyncioTestCase):
    async def run_case(self,upstream_status=200,stop_status=200):
        self.requests=[]
        def route(req):
            self.requests.append(req)
            if ':stop?' in str(req.url):return httpx.Response(stop_status,json={})
            return httpx.Response(upstream_status,json={'agent':'atencion'},headers={'x-agent-session-id':'our-session','x-agent-invocation-id':'inv'})
        credential=SimpleNamespace(get_token=AsyncMock(return_value=SimpleNamespace(token='managed-token')))
        async with httpx.AsyncClient(transport=httpx.MockTransport(route)) as http:
            return await FoundryClient(SETTINGS,credential,http).invoke('atencion',{'booking_id':'1','request':'cambiar'},REQUEST_ID)
    async def test_new_session_and_mi(self):
        result=await self.run_case()
        self.assertEqual(result['session_cleanup'],'stopped')
        self.assertEqual(len(self.requests),2)
        self.assertEqual(self.requests[0].headers['Authorization'],'Bearer managed-token')
        self.assertNotIn('x-ms-user-identity',self.requests[0].headers)
        self.assertNotIn('session_id',str(self.requests[0].url))
    async def test_stop_on_failure(self):
        self.assertEqual((await self.run_case(502))['session_cleanup'],'stopped')
    async def test_stop_denial_not_hidden(self):
        self.assertEqual((await self.run_case(stop_status=403))['session_cleanup'],'pending')
    async def test_revenue_denied(self):
        with self.assertRaises(UpstreamError):
            await FoundryClient(SETTINGS,None,None).invoke('revenue',{},REQUEST_ID)

if __name__=='__main__':unittest.main()
