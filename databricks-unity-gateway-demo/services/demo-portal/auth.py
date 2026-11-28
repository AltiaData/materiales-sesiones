"""Validate Entra access tokens: signature, tenant, audience, scope, client and user."""
import asyncio
import time
import uuid
import jwt
from config import CLI_CLIENT_ID

class AuthError(Exception):
    def __init__(self, status, code):
        self.status, self.code = status, code

class TokenVerifier:
    def __init__(self, settings, http, *, clock=time.monotonic):
        self.settings, self.http, self.clock = settings, http, clock
        self.keys = {}
        self.expires = 0
        self.last_refresh = -1000
        self.lock = asyncio.Lock()

    async def _key(self, kid):
        now = self.clock()
        if kid in self.keys and now < self.expires:
            return self.keys[kid]
        async with self.lock:
            now = self.clock()
            if kid in self.keys and now < self.expires:
                return self.keys[kid]
            if now - self.last_refresh < 60:
                raise AuthError(401, 'INVALID_TOKEN')
            self.last_refresh = now
            try:
                response = await self.http.get(
                    'https://login.microsoftonline.com/' + self.settings.tenant_id + '/discovery/v2.0/keys',
                    timeout=10)
                response.raise_for_status()
                document = response.json()
                self.keys = {k['kid']: jwt.PyJWK.from_dict(k, algorithm='RS256').key
                             for k in document['keys'] if k.get('kty') == 'RSA' and k.get('use') == 'sig'}
                self.expires = now + 3600
            except Exception:
                raise AuthError(503, 'IDENTITY_UNAVAILABLE') from None
        if kid not in self.keys:
            raise AuthError(401, 'INVALID_TOKEN')
        return self.keys[kid]

    async def verify(self, authorization):
        if not authorization or not authorization.startswith('Bearer '):
            raise AuthError(401, 'AUTHENTICATION_REQUIRED')
        token = authorization[7:]
        if len(token) > 16384:
            raise AuthError(401, 'INVALID_TOKEN')
        try:
            header = jwt.get_unverified_header(token)
            if header.get('alg') != 'RS256' or not isinstance(header.get('kid'), str) or len(header['kid']) > 256:
                raise ValueError
            key = await self._key(header['kid'])
            claims = jwt.decode(token, key, algorithms=['RS256'], audience=self.settings.client_id,
                                issuer=self.settings.issuer, leeway=30,
                                options={'require': ['exp', 'iat', 'nbf', 'iss', 'aud', 'tid', 'oid', 'scp', 'azp']})
            oid = str(uuid.UUID(claims['oid']))
            if claims.get('ver') != '2.0' or claims['tid'] != self.settings.tenant_id:
                raise ValueError
            if 'access_as_user' not in claims['scp'].split():
                raise AuthError(403, 'INSUFFICIENT_SCOPE')
            if claims['azp'] not in (self.settings.client_id, CLI_CLIENT_ID):
                raise AuthError(403, 'CLIENT_NOT_ALLOWED')
            if oid not in self.settings.allowed_object_ids:
                raise AuthError(403, 'USER_NOT_ALLOWED')
            return {'oid': oid, 'name': str(claims.get('name') or 'Usuario autorizado')[:150]}
        except AuthError:
            raise
        except Exception:
            raise AuthError(401, 'INVALID_TOKEN') from None
