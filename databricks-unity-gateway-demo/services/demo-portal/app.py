"""ALTIA portal: Entra-protected UI/API, both agents invoked via Unity Gateway."""
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import json
import logging
from pathlib import Path
import re
import time
import uuid

import httpx
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from auth import AuthError, TokenVerifier
from config import Settings, AGENTS
from gateway import GatewayClient, UpstreamError, ROUTES

STATIC = Path(__file__).with_name('static')
logger = logging.getLogger('portal')
logger.setLevel(logging.INFO)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s'))
    logger.addHandler(handler)
logger.propagate = False

class Admission:
    """Bound concurrency and bursts per replica; not a distributed quota."""
    def __init__(self, *, clock=time.monotonic):
        self.active = set()
        self.calls = defaultdict(deque)
        self.clock = clock

    def enter(self, oid):
        now = self.clock()
        history = self.calls[oid]
        while history and history[0] <= now - 60:
            history.popleft()
        if oid in self.active:
            raise AuthError(409, 'REQUEST_IN_PROGRESS')
        if len(self.active) >= 2 or len(history) >= 6:
            raise AuthError(429, 'PORTAL_BUSY')
        self.active.add(oid)
        history.append(now)

    def leave(self, oid):
        self.active.discard(oid)

class ResponseHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.update({
            'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer',
            'X-Frame-Options': 'DENY', 'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self' https://login.microsoftonline.com; frame-src https://login.microsoftonline.com; object-src 'none'; base-uri 'none'; form-action 'self' https://login.microsoftonline.com; frame-ancestors 'none'",
        })
        if request.url.path.startswith('/api/'):
            response.headers['Cache-Control'] = 'no-store'
        if request.app.state.settings.origin.startswith('https://'):
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

async def health(request):
    return JSONResponse({'status': 'ok'})

async def index(request):
    return FileResponse(STATIC / 'index.html', headers={'Cache-Control': 'no-cache'})

async def public_config(request):
    s = request.app.state.settings
    return JSONResponse({'tenant_id': s.tenant_id, 'client_id': s.client_id, 'scope': s.scope,
                         'agents': list(AGENTS), 'origin': s.origin,
                         'routing':{agent:{'service':route[0],'runtime':route[2]} for agent,route in ROUTES.items()}})

async def principal(request):
    return await request.app.state.verifier.verify(request.headers.get('authorization'))

async def me(request):
    try:
        return JSONResponse(await principal(request))
    except AuthError as e:
        return JSONResponse({'error': e.code}, status_code=e.status)

async def body_json(request):
    if request.headers.get('content-type', '').split(';')[0].strip().lower() != 'application/json':
        raise AuthError(415, 'JSON_REQUIRED')
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > 16384:
            raise AuthError(413, 'REQUEST_TOO_LARGE')
    try:
        value = json.loads(content)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, TypeError):
        raise AuthError(400, 'INVALID_JSON') from None

def validate(agent, payload):
    if agent == 'revenue' and not payload:
        return {}
    if agent != 'atencion' or set(payload) != {'booking_id', 'request'}:
        raise AuthError(400, 'INVALID_REQUEST')
    booking, question = payload['booking_id'], payload['request']
    if (not isinstance(booking, str) or not re.fullmatch(r'[0-9]{1,18}', booking)
            or not isinstance(question, str) or not 1 <= len(question.strip()) <= 4000
            or any(ord(c) < 32 and c not in '\n\t' for c in question)):
        raise AuthError(400, 'INVALID_REQUEST')
    return {'booking_id': booking, 'request': question.strip()}

async def invoke(request):
    request_id = str(uuid.uuid4())
    agent = request.path_params['agent']
    admitted = None
    started = time.monotonic()
    try:
        user = await principal(request)
        if request.headers.get('origin') not in (None, request.app.state.settings.origin):
            raise AuthError(403, 'ORIGIN_NOT_ALLOWED')
        if agent not in AGENTS:
            raise AuthError(404, 'UNKNOWN_AGENT')
        payload = validate(agent, await body_json(request))
        request.app.state.admission.enter(user['oid'])
        admitted = user['oid']
        result = await request.app.state.gateway.invoke(agent, payload, request_id)
        upstream = result['status']
        status = upstream if 400 <= upstream <= 599 else 200
        logger.info('request_id=%s agent=%s http_status=%s elapsed_ms=%s',
                    request_id, agent, status, round((time.monotonic() - started) * 1000))
        return JSONResponse(result, status_code=status)
    except (AuthError, UpstreamError) as e:
        logger.info('request_id=%s agent=%s http_status=%s outcome=%s',request_id,agent,e.status,e.code)
        payload={'error': e.code, 'request_id': request_id}
        if getattr(e,'gateway_code',None) is not None:payload['gateway_mcp_code']=e.gateway_code
        return JSONResponse(payload, status_code=e.status,
                            headers={'Retry-After': '10'} if e.status == 429 else None)
    except Exception:
        logger.error('request_id=%s agent=%s outcome=INTERNAL_ERROR', request_id, agent)
        return JSONResponse({'error': 'INTERNAL_ERROR', 'request_id': request_id}, status_code=500)
    finally:
        if admitted:
            request.app.state.admission.leave(admitted)

def create_app(settings, *, verifier=None, gateway=None):
    @asynccontextmanager
    async def lifespan(app):
        if verifier is not None and gateway is not None:
            yield
            return
        async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as http:
            app.state.verifier = verifier or TokenVerifier(settings, http)
            app.state.gateway = gateway or GatewayClient(settings, http)
            yield
    app = Starlette(routes=[Route('/', index), Route('/healthz', health), Route('/readyz', health),
        Route('/api/config', public_config), Route('/api/me', me),
        Route('/api/invoke/{agent}', invoke, methods=['POST']),
        Mount('/static', StaticFiles(directory=STATIC, check_dir=False), name='static')], lifespan=lifespan)
    app.state.settings, app.state.verifier, app.state.gateway = settings, verifier, gateway
    app.state.admission = Admission()
    app.add_middleware(ResponseHeaders)
    return app

def app_factory():
    return create_app(Settings.from_env())
