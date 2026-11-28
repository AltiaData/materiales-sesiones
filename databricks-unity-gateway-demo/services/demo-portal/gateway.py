"""Invoke fixed MCP agent operations exclusively through Unity Gateway."""
import asyncio
from datetime import timedelta
import json
import logging
import re
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import McpError

logger=logging.getLogger('portal.gateway')
ROUTES={
    'revenue':('mallorca_hospitality.ai.revenue_agent_mcp','ejecutar_revenue','databricks_apps'),
    'atencion':('mallorca_hospitality.ai.atencion_agent_mcp','consultar_atencion','microsoft_foundry'),
}
SAFE_ID=re.compile(r'^[A-Za-z0-9_.:-]{1,180}$')
SECRET_KEY=re.compile(r'authorization|(?:access|refresh|id)[_-]?token|client[_-]?secret|password|api[_-]?key|cookie',re.I)

class UpstreamError(Exception):
    def __init__(self,status,code,*,gateway_code=None):
        self.status,self.code,self.gateway_code=status,code,gateway_code

def sanitized(value):
    if isinstance(value,dict):return {str(k):'[REDACTED]' if SECRET_KEY.search(str(k)) else sanitized(v) for k,v in value.items()}
    if isinstance(value,list):return [sanitized(v) for v in value]
    if isinstance(value,str):
        value=re.sub(r'(?i)Bearer\s+[^\s"<>]+','Bearer [REDACTED]',value)
        return re.sub(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+','[REDACTED_JWT]',value)
    return value

class GatewayOAuth(httpx.Auth):
    def __init__(self,settings,token_http):
        self.settings,self.http=settings,token_http
        self.token=None;self.expires=0;self.lock=asyncio.Lock()

    async def async_auth_flow(self,request):
        if str(request.url).split('/ai-gateway/',1)[0]!=self.settings.workspace_host:
            raise UpstreamError(502,'GATEWAY_ORIGIN_MISMATCH')
        async with self.lock:
            if not self.token or time.monotonic()>=self.expires:
                try:
                    response=await self.http.post(self.settings.workspace_host+'/oidc/v1/token',
                        data={'grant_type':'client_credentials','scope':'all-apis'},
                        auth=(self.settings.db_client_id,self.settings.db_client_secret),timeout=15)
                    response.raise_for_status()
                    body=response.json()
                    if not isinstance(body.get('access_token'),str) or not body['access_token']:raise ValueError
                    self.token=body['access_token']
                    self.expires=time.monotonic()+max(0,min(int(body['expires_in']),3600)-60)
                except Exception:
                    raise UpstreamError(503,'GATEWAY_AUTH_UNAVAILABLE') from None
        request.headers['Authorization']='Bearer '+self.token
        yield request

def leaves(error):
    if isinstance(error,BaseExceptionGroup):
        for child in error.exceptions:yield from leaves(child)
    else:yield error

def decode(result,agent,request_id):
    if result.isError:raise UpstreamError(502,'AGENT_TOOL_ERROR')
    body=result.structuredContent
    if body is None:
        texts=[block.text for block in result.content if block.type=='text']
        if len(texts)!=1:raise UpstreamError(502,'INVALID_AGENT_RESPONSE')
        try:body=json.loads(texts[0])
        except (TypeError,ValueError):raise UpstreamError(502,'INVALID_AGENT_RESPONSE') from None
    if isinstance(body,dict) and set(body)=={'result'}:body=body['result']
    if (not isinstance(body,dict) or type(body.get('status')) is not int or not 200<=body['status']<=599
            or not isinstance(body.get('body'),dict) or body.get('request_id')!=request_id
            or body.get('runtime')!=ROUTES[agent][2]):
        raise UpstreamError(502,'INVALID_AGENT_RESPONSE')
    if len(json.dumps(body))>2*1024*1024:raise UpstreamError(502,'UPSTREAM_RESPONSE_TOO_LARGE')
    return sanitized(body)

class GatewayClient:
    def __init__(self,settings,http,*,transport=None):
        self.settings,self.auth,self.transport=settings,GatewayOAuth(settings,http),transport

    async def invoke(self,agent,payload,request_id):
        if agent not in ROUTES:raise UpstreamError(404,'UNKNOWN_AGENT')
        service,tool,runtime=ROUTES[agent]
        url=self.settings.workspace_host+'/ai-gateway/mcp-services/'+service
        observed=[]
        async def record(response):
            item={'http_status':response.status_code}
            for key in ('x-databricks-request-id','x-request-id'):
                val=response.headers.get(key,'')
                if SAFE_ID.fullmatch(val):item[key]=val
            observed.append(item)
        started=time.monotonic()
        try:
            async with asyncio.timeout(240):
                async with httpx.AsyncClient(auth=self.auth,transport=self.transport,trust_env=False,
                        timeout=httpx.Timeout(30,read=235),follow_redirects=False,
                        event_hooks={'response':[record]},headers={
                        'Databricks-Ai-Gateway-Request-Tags':json.dumps({'event':'mallorca_portal','agent':agent,'run_id':request_id}),
                        'x-client-request-id':request_id}) as http:
                    async with streamable_http_client(url,http_client=http) as (read,write,_):
                        async with ClientSession(read,write,read_timeout_seconds=timedelta(seconds=235)) as session:
                            await session.initialize()
                            discovered=await session.list_tools()
                            if discovered.nextCursor or len(discovered.tools)!=1 or discovered.tools[0].name!=tool:
                                raise UpstreamError(502,'GATEWAY_TOOL_CONTRACT')
                            result=await session.call_tool(tool,arguments={**payload,'request_id':request_id})
            # Decode after closing task groups so domain errors retain their meaning.
            envelope=decode(result,agent,request_id)
        except Exception as error:
            codes=[item['http_status'] for item in observed]
            if 403 in codes:raise UpstreamError(403,'GATEWAY_ACCESS_DENIED') from None
            if 401 in codes:raise UpstreamError(502,'GATEWAY_AUTH_REJECTED') from None
            if 429 in codes:raise UpstreamError(429,'GATEWAY_RATE_LIMITED') from None
            for cause in leaves(error):
                if isinstance(cause,UpstreamError):raise cause from None
                # Gateway intentionally conflates missing service and missing grants.
                # This is a protocol error even when the HTTP transport returns 200.
                if isinstance(cause,McpError) and cause.error.code==-32007:
                    raise UpstreamError(403,'GATEWAY_ACCESS_DENIED',gateway_code=-32007) from None
                if isinstance(cause,(TimeoutError,httpx.TimeoutException)):
                    raise UpstreamError(504,'AGENT_TIMEOUT') from None
            raise UpstreamError(502,'GATEWAY_UNAVAILABLE') from None
        envelope.update(elapsed_ms=round((time.monotonic()-started)*1000),gateway={
            'service':service,'tool':tool,'route':'unity_gateway_mcp','requests':observed})
        logger.info('request_id=%s agent=%s gateway_service=%s runtime=%s status=%s',
                    request_id,agent,service,runtime,envelope['status'])
        return envelope
