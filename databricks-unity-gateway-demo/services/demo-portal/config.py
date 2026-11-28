"""Strict portal configuration; browser input never selects an upstream endpoint."""
from dataclasses import dataclass,field
import os
import re
from urllib.parse import urlsplit
import uuid

AGENTS = ('revenue', 'atencion')
CLI_CLIENT_ID = '04b07795-8ddb-461a-bbee-02f9e1bf7b46'

@dataclass(frozen=True)
class Settings:
    tenant_id: str
    client_id: str
    allowed_object_ids: frozenset[str]
    workspace_host: str
    db_client_id: str
    origin: str
    db_client_secret: str = field(repr=False,default='')

    @classmethod
    def from_env(cls, env=None):
        env = os.environ if env is None else env
        tenant = str(uuid.UUID(env['TENANT_ID']))
        client = str(uuid.UUID(env['PORTAL_CLIENT_ID']))
        allowed = frozenset(str(uuid.UUID(x.strip())) for x in env['PORTAL_ALLOWED_OBJECT_IDS'].split(',') if x.strip())
        if not allowed:
            raise ValueError('Portal requires an explicit user allowlist')
        db_client = str(uuid.UUID(env['PORTAL_DB_CLIENT_ID']))
        endpoint = env['PORTAL_DB_HOST'].rstrip('/')
        if endpoint!='https://adb-7405608238709314.14.azuredatabricks.net':
            raise ValueError('Invalid Unity Gateway workspace')
        secret=env['PORTAL_DB_CLIENT_SECRET']
        if len(secret)<20:raise ValueError('Missing Gateway OAuth credential')
        origin = env['PORTAL_ORIGIN'].rstrip('/')
        parsed = urlsplit(origin)
        if (parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment
                or not parsed.hostname or (parsed.scheme != 'https' and origin != 'http://localhost:8080')):
            raise ValueError('Invalid portal origin')
        return cls(tenant, client, allowed, endpoint, db_client, origin,secret)

    @property
    def scope(self):
        return 'api://' + self.client_id + '/access_as_user'

    @property
    def issuer(self):
        return 'https://login.microsoftonline.com/' + self.tenant_id + '/v2.0'
