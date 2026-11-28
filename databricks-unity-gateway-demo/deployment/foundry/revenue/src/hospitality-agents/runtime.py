"""Deterministic Foundry adapters; no dotenv, interactive auth or request-global state."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
import os
from pathlib import Path
import re
import sys
import threading
from types import MappingProxyType
from typing import Callable, Mapping
from urllib.parse import urlsplit
import uuid

sys.path.insert(0, str(Path(__file__).with_name('_demo')))
import atencion_demo
import check_booking_mcp
import revenue_demo
from gateway_client import validate_host

logger = logging.getLogger(__name__)


class ConfigurationError(ValueError):
    """Static error only, never a configuration value."""


def _required(env: Mapping[str, str], key: str) -> str:
    value = env.get(key, '')
    if not isinstance(value, str) or not value.strip() or any(ord(c) < 32 for c in value):
        raise ConfigurationError('Missing or invalid runtime configuration')
    return value.strip()


@dataclass(frozen=True)
class Settings:
    role: str
    values: Mapping[str, str] = field(repr=False)
    vault_url: str
    secret_name: str

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> 'Settings':
        role = env.get('MALLORCA_AGENT_ROLE', '')
        if role not in ('revenue', 'atencion') or env.get('MALLORCA_AUTH_MODE', 'oauth-m2m') != 'oauth-m2m':
            raise ConfigurationError('Hosted agents require an explicit role and OAuth M2M')
        prefix = 'REVENUE' if role == 'revenue' else 'AGENT'
        input_prefix = 'REVENUE' if role == 'revenue' else 'ATENCION'
        try:
            host = validate_host(_required(env, input_prefix + '_DB_HOST'))
            catalog = env.get('MALLORCA_CATALOG', 'mallorca_hospitality')
            if catalog != 'mallorca_hospitality':
                raise ValueError
            values = {
                'MALLORCA_AUTH_MODE': 'oauth-m2m', 'MALLORCA_CATALOG': catalog,
                prefix + '_DB_HOST': host,
                prefix + '_DB_CLIENT_ID': _required(env, input_prefix + '_DB_CLIENT_ID'),
            }
            if role == 'revenue':
                values['REVENUE_SQL_WAREHOUSE_ID'] = _required(env, 'REVENUE_SQL_WAREHOUSE_ID')
                if not re.fullmatch(r'[0-9a-fA-F]{16}', values['REVENUE_SQL_WAREHOUSE_ID']):
                    raise ValueError
                model_key, default_model = 'REVENUE_MODEL_SERVICE', catalog + '.ai.revenue_llm'
            else:
                model_key, default_model = 'ATENCION_MODEL_SERVICE', catalog + '.ai.atencion_llm'
                values['MCP_SERVICE_NAME'] = check_booking_mcp.service_name(env.get('MCP_SERVICE_NAME', catalog + '.ai.condiciones_mcp'))
                if not values['MCP_SERVICE_NAME'].startswith(catalog + '.ai.'):
                    raise ValueError
            values[model_key] = check_booking_mcp.service_name(env.get(model_key, default_model))
            if not values[model_key].startswith(catalog + '.ai.'):
                raise ValueError
            vault = _required(env, 'KEY_VAULT_URL')
            parsed = urlsplit(vault)
            if (parsed.scheme != 'https' or not re.fullmatch(r'[a-zA-Z0-9-]+\.vault\.azure\.net', parsed.hostname or '')
                    or parsed.username or parsed.password or parsed.port not in (None, 443)
                    or parsed.path not in ('', '/') or parsed.query or parsed.fragment):
                raise ValueError
            secret = _required(env, 'DB_CLIENT_SECRET_NAME')
            if not re.fullmatch(r'[a-zA-Z0-9-]{1,127}', secret):
                raise ValueError
        except Exception:
            raise ConfigurationError('Missing or invalid runtime configuration') from None
        return cls(role, MappingProxyType(values), vault.rstrip('/'), secret)


def key_vault_secret(settings: Settings) -> str:
    from azure.identity import ManagedIdentityCredential
    from azure.keyvault.secrets import SecretClient
    # Foundry supplies IDENTITY_ENDPOINT/IDENTITY_HEADER. With no client ID,
    # its token service selects this agent instance, never the project identity.
    with ManagedIdentityCredential() as credential:
        with SecretClient(vault_url=settings.vault_url, credential=credential) as client:
            value = client.get_secret(settings.secret_name).value
    if not value:
        raise ConfigurationError('Empty credential')
    return value


def attention_config(values: Mapping[str, str]):
    from databricks.sdk.core import Config, oauth_service_principal
    return Config(
        host=values['AGENT_DB_HOST'], client_id=values['AGENT_DB_CLIENT_ID'],
        client_secret=values['AGENT_DB_CLIENT_SECRET'], auth_type='oauth-m2m',
        scopes=['ai-gateway'], credentials_strategy=oauth_service_principal,
        config_file=os.devnull, profile='', token='', group_id='', disable_async_token_refresh=True,
    )


class Runtime:
    def __init__(self, settings: Settings, *, secret_loader: Callable = key_vault_secret,
                 revenue_runner: Callable = revenue_demo.build_report,
                 attention_runner: Callable = atencion_demo.run_attention,
                 attention_factory: Callable = attention_config):
        self.settings = settings
        self._secret_loader = secret_loader
        self._revenue_runner = revenue_runner
        self._attention_runner = attention_runner
        self._attention_factory = attention_factory
        self._values = None
        self._lock = threading.Lock()

    def _configuration(self) -> Mapping[str, str]:
        # Lazy credential acquisition lets probes succeed while RBAC propagates.
        # No values from user requests are ever written to this process state.
        with self._lock:
            if self._values is None:
                values = dict(self.settings.values)
                secret = self._secret_loader(self.settings)
                if not isinstance(secret, str) or not secret:
                    raise ConfigurationError('Empty credential')
                prefix = 'REVENUE' if self.settings.role == 'revenue' else 'AGENT'
                values[prefix + '_DB_CLIENT_SECRET'] = secret
                self._values = MappingProxyType(values)
            return self._values

    async def invoke(self, payload) -> tuple[int, dict]:
        run_id = str(uuid.uuid4())
        role = self.settings.role
        try:
            if not isinstance(payload, dict):
                raise ValueError
            if role == 'revenue':
                if payload:
                    raise ValueError
            else:
                if set(payload) != {'booking_id', 'request'} or not isinstance(payload['request'], str):
                    raise ValueError
                booking_id = check_booking_mcp.validate_booking_id(payload['booking_id'])
                request = atencion_demo.validate_request(payload['request'])
        except Exception:
            return 400, {'error': 'INVALID_REQUEST', 'agent': role, 'run_id': run_id}

        try:
            values = await asyncio.to_thread(self._configuration)
            if role == 'revenue':
                report = await asyncio.to_thread(self._revenue_runner, offline=False, env=values, run_id=run_id)
                result = {'agent': role, 'run_id': run_id, 'report': report}
            else:
                config = await asyncio.to_thread(self._attention_factory, values)
                observations = []
                conditions, draft = await self._attention_runner(
                    config, booking_id, request, check_booking_mcp.request_tags(run_id),
                    service=values['MCP_SERVICE_NAME'], model=values['ATENCION_MODEL_SERVICE'],
                    observer=observations.append,
                )
                result = {'agent': role, 'run_id': run_id, 'conditions': conditions,
                          'draft': draft, 'human_review_required': True, 'http_events': observations}
            logger.info('agent=%s run_id=%s outcome=success', role, run_id)
            return 200, result
        except check_booking_mcp.DemoError as error:
            code = error.code
        except Exception:
            code = 'DEPENDENCY_FAILED'
        logger.warning('agent=%s run_id=%s outcome=%s', role, run_id, code)
        return 502, {'error': code, 'agent': role, 'run_id': run_id}
