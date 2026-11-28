"""One stateless Foundry call per portal action, with best-effort session stop."""
import asyncio
import json
import logging
import re
import time
import anyio
import httpx
from config import AGENTS

logger = logging.getLogger('adapter.foundry')
SAFE_ID = re.compile(r'^[A-Za-z0-9_.:-]{1,180}$')
SECRET_KEY = re.compile(r'authorization|(?:access|refresh|id)[_-]?token|client[_-]?secret|password|api[_-]?key|cookie', re.I)

class UpstreamError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code

def sanitized(value):
    if isinstance(value, dict):
        return {str(k): '[REDACTED]' if SECRET_KEY.search(str(k)) else sanitized(v) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitized(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r'(?i)Bearer\s+[^\s"<>]+', 'Bearer [REDACTED]', value)
        return re.sub(r'eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+', '[REDACTED_JWT]', value)
    return value

class FoundryClient:
    def __init__(self, settings, credential, http):
        self.settings, self.credential, self.http = settings, credential, http

    async def invoke(self, agent, payload, request_id):
        if agent not in AGENTS:
            raise UpstreamError(404, 'UNKNOWN_AGENT')
        session = None
        cleanup = 'not_created'
        metadata = {}
        started = time.monotonic()
        base = self.settings.project_endpoint + '/agents/' + agent + '/endpoint'
        result = None
        try:
            token = await self.credential.get_token('https://ai.azure.com/.default')
            # No client-selected session/user identity or endpoint is forwarded.
            # Omitting a session ID creates an independent session on Foundry.
            async with self.http.stream('POST', base + '/protocols/invocations?api-version=v1',
                json=payload, headers={'Authorization': 'Bearer ' + token.token,
                'Accept': 'application/json', 'x-client-request-id': request_id}, timeout=210) as response:
                candidate = response.headers.get('x-agent-session-id', '')
                session = candidate if SAFE_ID.fullmatch(candidate) else None
                invocation = response.headers.get('x-agent-invocation-id', '')
                metadata['invocation_id'] = invocation if SAFE_ID.fullmatch(invocation) else None
                metadata['session_id'] = session
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 2 * 1024 * 1024:
                        raise UpstreamError(502, 'UPSTREAM_RESPONSE_TOO_LARGE')
                try:
                    parsed = json.loads(body)
                    if not isinstance(parsed, dict):
                        raise ValueError
                except (ValueError, TypeError):
                    raise UpstreamError(502, 'INVALID_AGENT_RESPONSE') from None
                # Do not expose platform error descriptions or identity diagnostics.
                if response.status_code in (401, 403):
                    parsed = {'error': 'FOUNDRY_ACCESS_DENIED'}
                result = {'status': response.status_code, 'body': sanitized(parsed), **metadata}
        except UpstreamError:
            raise
        except (asyncio.TimeoutError, TimeoutError, httpx.TimeoutException):
            raise UpstreamError(504, 'AGENT_TIMEOUT') from None
        except Exception:
            raise UpstreamError(502, 'AGENT_UNAVAILABLE') from None
        finally:
            if session:
                cleanup = 'pending'
                with anyio.CancelScope(shield=True):
                    with anyio.move_on_after(20):
                        try:
                            token = await self.credential.get_token('https://ai.azure.com/.default')
                            stopped = await self.http.post(base + '/sessions/' + session + ':stop?api-version=v1',
                                headers={'Authorization': 'Bearer ' + token.token}, timeout=15)
                            if stopped.status_code in (200, 204):
                                cleanup = 'stopped'
                            elif stopped.status_code == 202:
                                cleanup = 'stop_requested'
                        except Exception:
                            pass
                logger.info('request_id=%s agent=%s session_id=%s cleanup=%s', request_id, agent, session, cleanup)
        result.update(request_id=request_id, elapsed_ms=round((time.monotonic() - started) * 1000), session_cleanup=cleanup)
        return result

