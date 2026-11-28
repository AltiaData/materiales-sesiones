"""Configuración local y autenticación de usuario para el ensayo de Mallorca.

Solo reutiliza host y warehouse del .env indicado. No copia secretos, catálogos de
otros procesos ni identidades de aplicación. La sesión Azure CLI pertenece al
usuario y no sustituye tres service principals de demostración.
"""
from __future__ import annotations
import os
from pathlib import Path
import re
import threading
import time
from typing import Mapping
from urllib.parse import urlsplit

from dotenv import dotenv_values, load_dotenv
from databricks.sdk.core import Config
from databricks.sdk.credentials_provider import credentials_strategy

USER_MODE = "azure-cli-user"
M2M_MODE = "oauth-m2m"
DATABRICKS_AAD_SCOPE = "2ff814a6-3304-4ab8-85cb-cd0e6f879c1d/.default"


class RuntimeAuthError(ValueError):
    """Error seguro: nunca incluye el contenido de archivos ni tokens."""


def get_auth_mode(env: Mapping[str, str] | None = None) -> str:
    value = (os.environ if env is None else env).get("MALLORCA_AUTH_MODE", M2M_MODE)
    if value not in (M2M_MODE, USER_MODE):
        raise RuntimeAuthError("MALLORCA_AUTH_MODE debe ser oauth-m2m o azure-cli-user.")
    return value


def azure_workspace_host(value: str) -> str:
    try:
        parts = urlsplit(value)
        name = parts.hostname or ""
        good = (
            parts.scheme == "https" and name.endswith(".azuredatabricks.net")
            and re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name)
            and not name.startswith("accounts.")
            and parts.path in ("", "/") and not parts.query and not parts.fragment
            and not parts.username and not parts.password and parts.port in (None, 443)
            and value == value.strip() and not any(c.isspace() for c in value)
        )
    except (TypeError, ValueError):
        good = False
    if not good:
        raise RuntimeAuthError("Indicar un origen HTTPS de Azure Databricks válido.")
    return "https://" + name


def source_mapping(values: Mapping[str, str | None]) -> dict[str, str]:
    """Mapea solo infraestructura; nunca comparte secretos entre los tres roles."""
    hostname = (values.get("DATABRICKS_SERVER_HOSTNAME") or "").strip()
    host = azure_workspace_host(hostname if hostname.startswith("https://") else "https://" + hostname)
    http_path = (values.get("DATABRICKS_HTTP_PATH") or "").strip()
    match = re.fullmatch(r"/sql/1\.0/warehouses/([0-9a-fA-F]{16})", http_path)
    if not match:
        raise RuntimeAuthError("El origen necesita un HTTP path de SQL warehouse válido.")
    return {
        "REVENUE_DB_HOST": host,
        "AGENT_DB_HOST": host,
        "BACKEND_DB_HOST": host,
        "REVENUE_SQL_WAREHOUSE_ID": match.group(1),
        "BACKEND_SQL_HTTP_PATH": http_path,
    }


def load_demo_environment(local_path: Path | None = None) -> None:
    local_path = local_path or Path(__file__).with_name(".env")
    load_dotenv(local_path, override=False)
    get_auth_mode()
    source = os.environ.get("MALLORCA_SOURCE_ENV")
    if not source:
        return
    try:
        path = Path(source)
        if not path.is_file():
            raise RuntimeAuthError("No se encuentra el archivo de configuración de origen.")
        # dotenv parses values; it does not execute shell text or expand commands.
        values = dotenv_values(path, encoding="utf-8-sig", interpolate=False)
        mapped = source_mapping(values)
    except RuntimeAuthError:
        raise
    except Exception:
        raise RuntimeAuthError("No se pudo leer la configuración de origen.") from None
    for key, value in mapped.items():
        os.environ.setdefault(key, value)


class InMemoryAzureHeaders:
    """Azure Identity oficial; caché de token en RAM y renovación anticipada."""
    def __init__(self, tenant_id: str, *, credential=None, clock=time.time):
        if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", tenant_id):
            raise RuntimeAuthError("Configurar MALLORCA_AZURE_TENANT_ID del workspace.")
        if credential is None:
            from azure.identity import AzureCliCredential
            credential = AzureCliCredential(tenant_id=tenant_id, process_timeout=15)
        self._credential = credential
        self._clock = clock
        self._token = None
        self._lock = threading.Lock()

    def __repr__(self):
        return "<InMemoryAzureHeaders token_not_displayed>"

    def __call__(self) -> dict[str, str]:
        with self._lock:
            if self._token is None or self._token.expires_on <= self._clock() + 300:
                try:
                    token = self._credential.get_token(DATABRICKS_AAD_SCOPE)
                    if not token.token or token.expires_on <= self._clock() + 30:
                        raise ValueError("Invalid token")
                    self._token = token
                except Exception:
                    raise RuntimeAuthError("No se pudo renovar la sesión de usuario. Revisar az login para el tenant del workspace.") from None
            return {"Authorization": "Bearer " + self._token.token}


def create_user_config(host: str, tenant_id: str | None = None) -> Config:
    host = azure_workspace_host(host)
    tenant_id = tenant_id or os.environ.get("MALLORCA_AZURE_TENANT_ID", "")
    provider = InMemoryAzureHeaders(tenant_id)

    @credentials_strategy("azure-cli-identity", ["host"])
    def identity_strategy(cfg):
        return provider

    try:
        return Config(
            host=host, auth_type="azure-cli-identity", credentials_strategy=identity_strategy,
            azure_tenant_id=tenant_id, config_file=os.devnull, profile="", token="",
            client_id="", client_secret="", group_id="", http_timeout_seconds=20,
            disable_async_token_refresh=True,
        )
    except Exception:
        raise RuntimeAuthError("No se pudo configurar la sesión de Azure CLI para Databricks.") from None
