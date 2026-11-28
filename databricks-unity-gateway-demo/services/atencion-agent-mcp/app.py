"""Authenticated MCP facade for the external Foundry Atención agent."""
from contextlib import asynccontextmanager
import hmac
import logging
import re
import uuid
from typing import Any

import httpx
from azure.identity.aio import ManagedIdentityCredential
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route, Mount

from config import Settings
from foundry import FoundryClient, UpstreamError

log = logging.getLogger('adapter')
log.setLevel(logging.INFO)
if not log.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
    log.addHandler(handler)
log.propagate = False

def valid_input(booking_id, request, request_id):
    if not isinstance(booking_id, str) or not re.fullmatch(r'[0-9]{1,18}', booking_id):
        raise ValueError
    if not isinstance(request, str) or not 1 <= len(request.strip()) <= 4000 or any(ord(c) < 32 and c not in '\n\t' for c in request):
        raise ValueError
    if not isinstance(request_id, str) or str(uuid.UUID(request_id)) != request_id:
        raise ValueError
    return {'booking_id': booking_id, 'request': request.strip()}

def error_result(status, code, request_id=None, cleanup='not_created'):
    return {'status': status, 'body': {'agent': 'atencion', 'error': code},
            'request_id': request_id, 'runtime': 'microsoft_foundry',
            'invocation_id': None, 'session_id': None, 'session_cleanup': cleanup, 'elapsed_ms': 0}

class AccessGuard:
    def __init__(self, app, settings):
        self.app, self.settings = app, settings
        self.auth = ('Bearer ' + settings.provider_bearer).encode('ascii')

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['path'] in ('/healthz', '/readyz'):
            return await self.app(scope, receive, send)
        headers = scope['headers']
        auth = [v for k, v in headers if k.lower() == b'authorization']
        hosts = [v.decode('latin-1').lower() for k, v in headers if k.lower() == b'host']
        origins = [v.decode('latin-1') for k, v in headers if k.lower() == b'origin']
        status, code = None, None
        if len(auth) != 1 or not hmac.compare_digest(auth[0], self.auth):
            status, code = 401, 'UNAUTHORIZED'
        elif len(hosts) != 1 or hosts[0] not in (self.settings.public_host, self.settings.public_host + ':443'):
            status, code = 421, 'INVALID_HOST'
        elif origins and origins != ['https://' + self.settings.public_host]:
            status, code = 403, 'INVALID_ORIGIN'
        if status:
            return await JSONResponse({'error': code}, status_code=status)(scope, receive, send)
        if scope['method'] == 'POST':
            body = bytearray()
            while True:
                message = await receive()
                if message['type'] == 'http.disconnect':
                    return
                body.extend(message.get('body', b''))
                if len(body) > 16384:
                    return await JSONResponse({'error': 'REQUEST_TOO_LARGE'}, status_code=413)(scope, receive, send)
                if not message.get('more_body'):
                    break
            consumed = False
            original = receive
            async def replay():
                nonlocal consumed
                if not consumed:
                    consumed = True
                    return {'type': 'http.request', 'body': bytes(body), 'more_body': False}
                return await original()
            receive = replay
        return await self.app(scope, receive, send)

def create_app(settings, *, foundry=None):
    server = FastMCP('Atención en Microsoft Foundry', stateless_http=True, json_response=True,
        log_level='WARNING', transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[settings.public_host, settings.public_host + ':443'],
            allowed_origins=['https://' + settings.public_host]))
    state = {'foundry': foundry, 'active': 0}

    @server.tool()
    async def consultar_atencion(booking_id: str, request: str, request_id: str) -> dict[str, Any]:
        """Consulta condiciones y redacta un borrador con Atención en Foundry. No modifica reservas."""
        try:
            payload = valid_input(booking_id, request, request_id)
        except (ValueError, TypeError, AttributeError):
            return error_result(400, 'INVALID_REQUEST')
        if state['active'] >= 2:
            return error_result(429, 'ADAPTER_BUSY', request_id)
        state['active'] += 1
        try:
            result = await state['foundry'].invoke('atencion', payload, request_id)
            result['runtime'] = 'microsoft_foundry'
            log.info('request_id=%s runtime=microsoft_foundry status=%s invocation_id=%s', request_id, result['status'], result.get('invocation_id'))
            return result
        except UpstreamError as e:
            # A timeout can happen after Foundry accepted the request but before
            # its session ID reached us. Never claim that no session was created.
            return error_result(e.status, e.code, request_id, cleanup='unknown')
        except Exception:
            log.error('request_id=%s outcome=INTERNAL_ERROR', request_id)
            return error_result(500, 'INTERNAL_ERROR', request_id)
        finally:
            state['active'] -= 1

    mcp_app = server.streamable_http_app()
    @asynccontextmanager
    async def lifespan(app):
        if foundry is not None:
            async with server.session_manager.run():
                yield
            return
        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as http:
            async with ManagedIdentityCredential(client_id=settings.managed_identity_client_id,
                    retry_total=0, connection_timeout=5, read_timeout=10) as credential:
                state['foundry'] = FoundryClient(settings, credential, http)
                async with server.session_manager.run():
                    yield

    async def health(request):
        return JSONResponse({'status': 'ok'})
    app = Starlette(routes=[Route('/healthz', health), Route('/readyz', health), Mount('/', app=mcp_app)], lifespan=lifespan)
    app.add_middleware(AccessGuard, settings=settings)
    return app

def app_factory():
    return create_app(Settings.from_env())
