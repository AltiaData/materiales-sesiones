"""Backend MCP de solo lectura. Requiere un proxy HTTPS con bearer dedicado."""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Callable
from urllib.parse import urlsplit

from check_booking_mcp import (
    BOOKING_FIELDS, FLAGS, DemoError, console_auth_mode, load_local_env, required_env, selected_auth_mode,
    synthetic_conditions, validate_booking_id, validate_conditions, workspace_host,
)


@dataclass(frozen=True)
class BackendSettings:
    db_host: str
    client_id: str
    client_secret: str = field(repr=False)
    sql_http_path: str
    catalog: str
    public_host: str
    bind_host: str = "127.0.0.1"
    auth_mode: str = "oauth-m2m"
    tenant_id: str | None = None

    @classmethod
    def from_env(cls):
        auth_mode = selected_auth_mode()
        tenant_id = os.environ.get("MALLORCA_AZURE_TENANT_ID", "").strip() or None
        catalog = required_env("BOOKING_CATALOG")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", catalog):
            raise DemoError("CONFIG")
        public_host = required_env("MCP_PUBLIC_HOST")
        # Host HTTPS público sin esquema, puerto, ruta ni comodines.
        if (len(public_host) > 253 or not re.fullmatch(r"(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", public_host)):
            raise DemoError("CONFIG")
        bind_host = os.environ.get("MCP_BIND_HOST", "127.0.0.1").strip()
        try:
            ip = ipaddress.ip_address(bind_host)
            private = any(ip in ipaddress.ip_network(cidr) for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
            if ip.version != 4 or not (ip.is_loopback or private):
                raise ValueError
        except ValueError:
            raise DemoError("CONFIG") from None
        sql_path = required_env("BACKEND_SQL_HTTP_PATH")
        if not sql_path.startswith("/sql/1.0/warehouses/") or not re.fullmatch(r"/sql/1\.0/warehouses/[A-Za-z0-9-]+", sql_path):
            raise DemoError("CONFIG")
        client_id = required_env("BACKEND_DB_CLIENT_ID") if auth_mode == "oauth-m2m" else ""
        client_secret = required_env("BACKEND_DB_CLIENT_SECRET") if auth_mode == "oauth-m2m" else ""
        return cls(workspace_host(required_env("BACKEND_DB_HOST")), client_id, client_secret,
                   sql_path, catalog, public_host, bind_host, auth_mode, tenant_id)


def booking_query(catalog: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", catalog):
        raise DemoError("CONFIG")
    # El único identificador interpolado está restringido; booking_id siempre es un parámetro nativo.
    return ("SELECT " + ", ".join(BOOKING_FIELDS)
            + f" FROM `{catalog}`.demo_public.booking_conditions"
            + " WHERE CAST(reservation_booking_id AS STRING) = ? LIMIT 2")


def json_value(value):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    return value


def query_booking(settings: BackendSettings, booking_id: str, *, connect: Callable,
                  credentials_provider: Callable) -> dict:
    booking_id = validate_booking_id(booking_id)
    query = booking_query(settings.catalog)
    try:
        with connect(server_hostname=urlsplit(settings.db_host).hostname,
                     http_path=settings.sql_http_path, credentials_provider=credentials_provider) as connection:
            with connection.cursor() as cursor:
                cursor.execute(query, [booking_id])
                rows = cursor.fetchall()
                columns = [item[0] for item in cursor.description]
    except Exception:
        raise DemoError("SQL_READ") from None
    if not rows:
        raise DemoError("BOOKING_NOT_FOUND")
    if len(rows) != 1:
        raise DemoError("BOOKING_AMBIGUOUS")
    if len(columns) != len(BOOKING_FIELDS) or set(columns) != set(BOOKING_FIELDS) or len(rows[0]) != len(columns):
        raise DemoError("MCP_CONTRACT")
    payload = {"booking": {k: json_value(v) for k, v in zip(columns, rows[0])},
               "source_view": f"{settings.catalog}.demo_public.booking_conditions",
               **{flag: False for flag in FLAGS}}
    return validate_conditions(payload, booking_id, settings.catalog)


def create_server(settings: BackendSettings):
    from databricks import sql
    from databricks.sdk.core import Config, oauth_service_principal
    from mcp.server.fastmcp import FastMCP
    from mcp.server.transport_security import TransportSecuritySettings

    try:
        if settings.auth_mode == "azure-cli-user":
            from auth_runtime import create_user_config
            config = create_user_config(settings.db_host, tenant_id=settings.tenant_id)
        elif settings.auth_mode == "oauth-m2m":
            config = Config(host=settings.db_host, client_id=settings.client_id,
                            client_secret=settings.client_secret, auth_type="oauth-m2m", scopes=["sql"],
                            credentials_strategy=oauth_service_principal, config_file=os.devnull,
                            profile="", token="", group_id="", disable_async_token_refresh=True)
        else:
            raise DemoError("CONFIG")
    except Exception:
        raise DemoError("CONFIG") from None

    def credentials_provider():
        if settings.auth_mode == "azure-cli-user":
            return config.authenticate
        return oauth_service_principal(config)

    server = FastMCP(
        "Booking conditions", host=settings.bind_host, port=8000, stateless_http=True,
        json_response=True, log_level="WARNING",
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=[settings.public_host, "127.0.0.1:8000", "localhost:8000", f"{settings.bind_host}:8000"],
            allowed_origins=[f"https://{settings.public_host}"],
        ),
    )

    @server.tool()
    def get_booking_conditions(booking_id: str) -> dict:
        """Lee condiciones de una reserva; no comprueba disponibilidad ni modifica reservas."""
        return query_booking(settings, booking_id, connect=sql.connect,
                             credentials_provider=credentials_provider)

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Servidor MCP interno de solo lectura; necesita proxy HTTPS autenticado.")
    parser.add_argument("--offline", action="store_true", help="Muestra contrato y SQL parametrizado sintéticos; no inicia el servidor ni usa SQL.")
    parser.add_argument("--booking-id", default="SYNTHETIC-001", help="Solo para la inspección --offline.")
    args = parser.parse_args(argv)
    try:
        load_local_env()
        if args.offline:
            booking_id = validate_booking_id(args.booking_id)
            print("OFFLINE — DATOS SINTÉTICOS. No se inicia MCP ni se llama al warehouse.")
            print(json.dumps({"mode": "offline_synthetic", "query": booking_query("mallorca_hospitality"),
                              "parameters": [booking_id], "synthetic_result": synthetic_conditions(booking_id)}, ensure_ascii=False, indent=2))
            return 0
        settings = BackendSettings.from_env()
        console_auth_mode(settings.auth_mode)
        server = create_server(settings)
        print("Iniciando MCP interno de solo lectura en puerto 8000, ruta /mcp. Requiere proxy HTTPS autenticado.", flush=True)
        server.run(transport="streamable-http")
        return 0
    except DemoError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Servidor detenido por el usuario.", file=sys.stderr)
        return 130
    except Exception:
        print(str(DemoError("INTERNAL")), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
