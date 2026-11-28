"""Configuration for the single-agent MCP adapter."""
from dataclasses import dataclass, field
import os
import re
import uuid

AGENTS = ('atencion',)

@dataclass(frozen=True)
class Settings:
    project_endpoint: str
    managed_identity_client_id: str
    public_host: str
    provider_bearer: str = field(repr=False)

    @classmethod
    def from_env(cls):
        endpoint = os.environ['FOUNDRY_PROJECT_ENDPOINT'].rstrip('/')
        if not re.fullmatch(r'https://[a-zA-Z0-9-]+\.services\.ai\.azure\.com/api/projects/[a-zA-Z0-9-]+', endpoint):
            raise ValueError('Invalid Foundry project endpoint')
        client_id = str(uuid.UUID(os.environ['AZURE_CLIENT_ID']))
        host = os.environ['MCP_PUBLIC_HOST'].lower()
        if not re.fullmatch(r'(?=.{1,253}$)(?:[a-z0-9][a-z0-9-]*\.)+[a-z0-9][a-z0-9-]*', host):
            raise ValueError('Invalid MCP public host')
        bearer = os.environ['MCP_PROVIDER_BEARER']
        if not 32 <= len(bearer) <= 256 or not all(33 <= ord(c) <= 126 for c in bearer):
            raise ValueError('Invalid MCP bearer configuration')
        return cls(endpoint, client_id, host, bearer)
