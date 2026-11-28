import unittest,sys,json,uuid
from pathlib import Path
from types import SimpleNamespace
import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult,TextContent

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from config import Settings
from gateway import GatewayClient,GatewayOAuth,UpstreamError,ROUTES,decode

S=Settings(str(uuid.uuid4()),str(uuid.uuid4()),frozenset([str(uuid.uuid4())]),
    'https://adb-7405608238709314.14.azuredatabricks.net',str(uuid.uuid4()),'https://portal.example','unit-only-secret-12345678')
RUN=str(uuid.uuid4())

class GatewayTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_mcp_goes_only_to_gateway_and_preserves_wrapper(self):
        path='/ai-gateway/mcp-services/'+ROUTES['revenue'][0]
        server=FastMCP('test',stateless_http=True,json_response=True,streamable_http_path=path,
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
        calls=[];requests=[];tokens=[]
        @server.tool()
        async def ejecutar_revenue(request_id:str)->dict:
            calls.append(request_id)
            return {'status':200,'body':{'agent':'revenue','report':{}},'request_id':request_id,
                    'runtime':'databricks_apps','session_cleanup':'not_applicable'}
        app=server.streamable_http_app()
        async def wrapped(scope,receive,send):
            if scope['type']=='http':requests.append((scope['path'],dict(scope['headers'])))
            await app(scope,receive,send)
        def issue(request):
            tokens.append(request)
            self.assertEqual(str(request.url),S.workspace_host+'/oidc/v1/token')
            self.assertEqual(request.headers['authorization'].split()[0],'Basic')
            return httpx.Response(200,json={'access_token':'oauth-token-test','expires_in':3600})
        async with httpx.AsyncClient(transport=httpx.MockTransport(issue)) as token_http:
            client=GatewayClient(S,token_http,transport=httpx.ASGITransport(app=wrapped))
            async with server.session_manager.run():
                result=await client.invoke('revenue',{},RUN)
        self.assertEqual(calls,[RUN]);self.assertEqual(len(tokens),1)
        self.assertEqual(result['runtime'],'databricks_apps')
        self.assertEqual(result['gateway']['service'],ROUTES['revenue'][0])
        self.assertTrue(all(p==path for p,h in requests))
        self.assertTrue(all(h[b'authorization']==b'Bearer oauth-token-test' for p,h in requests))
        self.assertNotIn('oauth-token-test',json.dumps(result))

    async def test_gateway_denial_never_falls_back_to_upstream(self):
        observed=[]
        def token(req):return httpx.Response(200,json={'access_token':'test','expires_in':3600})
        def deny(req):
            observed.append(str(req.url))
            return httpx.Response(403,json={'error_code':'PERMISSION_DENIED'},headers={'x-request-id':'gateway-denied-1'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(token)) as token_http:
            gateway=GatewayClient(S,token_http,transport=httpx.MockTransport(deny))
            with self.assertRaises(UpstreamError) as caught:await gateway.invoke('revenue',{},RUN)
        self.assertEqual((caught.exception.status,caught.exception.code),(403,'GATEWAY_ACCESS_DENIED'))
        self.assertTrue(observed)
        self.assertTrue(all('/ai-gateway/mcp-services/' in u for u in observed))

    async def test_oauth_origin_guard_and_token_error_redaction(self):
        def fail(req):return httpx.Response(401,json={'secret':'never expose'})
        async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as token_http:
            auth=GatewayOAuth(S,token_http)
            for url,code in [('https://external.example/','GATEWAY_ORIGIN_MISMATCH'),
                             (S.workspace_host+'/ai-gateway/mcp-services/x','GATEWAY_AUTH_UNAVAILABLE')]:
                with self.assertRaises(UpstreamError) as caught:
                    async for _ in auth.async_auth_flow(httpx.Request('POST',url)):pass
                self.assertEqual(caught.exception.code,code)

    async def test_gateway_mcp_permission_denial_inside_http_200(self):
        def token(req):return httpx.Response(200,json={'access_token':'test','expires_in':3600})
        def deny(req):
            body=json.loads(req.content)
            return httpx.Response(200,json={'jsonrpc':'2.0','id':body['id'],
                'error':{'code':-32007,'message':'MCP service does not exist, or you do not have access to it.'}})
        async with httpx.AsyncClient(transport=httpx.MockTransport(token)) as token_http:
            gateway=GatewayClient(S,token_http,transport=httpx.MockTransport(deny))
            with self.assertRaises(UpstreamError) as caught:await gateway.invoke('revenue',{},RUN)
        self.assertEqual((caught.exception.status,caught.exception.code,caught.exception.gateway_code),
                         (403,'GATEWAY_ACCESS_DENIED',-32007))

    async def test_decode_preserves_agent_error_but_rejects_wrong_runtime_or_id(self):
        body={'status':502,'body':{'error':'MCP_TOOL_ERROR','client_secret':'secret'},
              'runtime':'microsoft_foundry','request_id':RUN}
        def response(x):return CallToolResult(content=[],structuredContent=x)
        value=decode(response(body),'atencion',RUN)
        self.assertEqual(value['status'],502)
        self.assertEqual(value['body']['client_secret'],'[REDACTED]')
        for change in [{'runtime':'databricks_apps'},{'request_id':str(uuid.uuid4())},{'status':'200'}]:
            with self.assertRaises(UpstreamError):decode(response({**body,**change}),'atencion',RUN)
        with self.assertRaises(UpstreamError):decode(CallToolResult(isError=True,content=[]),'atencion',RUN)

if __name__=='__main__':unittest.main()
