"""Cliente MCP de ensayo: OAuth renovable, contrato cerrado y errores sin secretos."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import uuid
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlsplit

import httpx

DEFAULT_SERVICE = "mallorca_hospitality.ai.condiciones_mcp"
DEFAULT_MODEL = "mallorca_hospitality.ai.atencion_llm"
EVENT = "mallorca_demo"
TOOL_NAME = "get_booking_conditions"
TAG_HEADER = "Databricks-Ai-Gateway-Request-Tags"
BOOKING_FIELDS = (
    "reservation_booking_id", "confirmation_number", "hotel", "arrival_date",
    "departure_date", "rate_plan_code", "allows_modification", "modification_fee",
    "is_non_refundable", "free_cancellation_window_hours", "guest_facing_summary",
    "terms_and_conditions",
)
FLAGS = ("availability_checked", "final_change_price_calculated", "reservation_modified")
ERRORS = {
    "CONFIG": "Revisa las variables de configuración requeridas; no se muestran sus valores.",
    "BOOKING_ID": "El identificador debe contener entre 1 y 128 caracteres sin controles.",
    "ORIGIN": "Se ha bloqueado el envío de la credencial fuera del workspace configurado.",
    "AUTH": "No se ha podido obtener la autorización Databricks.",
    "MCP_TRANSPORT": "La consulta MCP falló; revisa conectividad, permisos y registros del servicio.",
    "MCP_TOOLS": "La selección o el contrato de herramientas no coincide con esta demo.",
    "MCP_TOOL_ERROR": "La herramienta devolvió un error; no se generará un borrador.",
    "MCP_CONTRACT": "El resultado MCP no cumple el contrato de condiciones; no se generará un borrador.",
    "BOOKING_NOT_FOUND": "No existe una reserva con ese identificador en la vista autorizada.",
    "BOOKING_AMBIGUOUS": "La vista devuelve más de una fila para la reserva; revisa sus uniones.",
    "SQL_READ": "No se han podido leer las condiciones de la vista autorizada.",
    "REQUEST": "Proporciona una petición de entre 1 y 4000 caracteres sin controles.",
    "MODEL_HTTP": "El servicio de modelo rechazó la solicitud; revisa permisos, límites y disponibilidad.",
    "MODEL_TRANSPORT": "No se ha podido completar la conexión con el modelo.",
    "MODEL_RESPONSE": "El modelo no devolvió un borrador de texto válido.",
    "INTERNAL": "La demo se ha detenido sin mostrar detalles internos ni credenciales.",
}


class DemoError(RuntimeError):
    def __init__(self, code: str):
        self.code = code if code in ERRORS else "INTERNAL"
        super().__init__(f"{self.code}: {ERRORS[self.code]}")


def load_local_env() -> None:
    from auth_runtime import load_demo_environment
    load_demo_environment()


def selected_auth_mode() -> str:
    from auth_runtime import get_auth_mode
    try:
        mode = get_auth_mode()
        if mode not in ("oauth-m2m", "azure-cli-user"):
            raise ValueError
        return mode
    except Exception:
        raise DemoError("CONFIG") from None


def console_auth_mode(mode: str | None = None) -> None:
    mode = mode or selected_auth_mode()
    if mode == "azure-cli-user":
        print("Autenticación: usuario Azure CLI compartido. No hay aislamiento por principales de servicio.", flush=True)
    else:
        print("Autenticación: OAuth M2M del principal de servicio configurado.", flush=True)


def required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or any(ord(c) < 32 for c in value):
        raise DemoError("CONFIG")
    return value


def workspace_host(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path not in ("", "/") or parsed.query or parsed.fragment):
        raise DemoError("CONFIG")
    try:
        if parsed.port not in (None, 443):
            raise DemoError("CONFIG")
    except ValueError:
        raise DemoError("CONFIG") from None
    return f"https://{parsed.netloc}".rstrip("/")


def service_name(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*", value):
        raise DemoError("CONFIG")
    return value


def validate_booking_id(value: str) -> str:
    if not isinstance(value, str):
        raise DemoError("BOOKING_ID")
    value = value.strip()
    if not 1 <= len(value) <= 128 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise DemoError("BOOKING_ID")
    return value


def request_tags(run_id: str | None = None) -> dict[str, str]:
    return {"run_id": run_id or str(uuid.uuid4()), "event": EVENT, "agent": "atencion"}


def tag_headers(tags: dict[str, str]) -> dict[str, str]:
    return {TAG_HEADER: json.dumps(tags, ensure_ascii=True, separators=(",", ":"))}


def console_observation(observation: dict) -> None:
    print("HTTP observado: " + json.dumps(observation, ensure_ascii=False), flush=True)


def response_hook(service: str, observer):
    async def record(response: httpx.Response) -> None:
        if observer is None:
            return
        observation = {"service": service, "status_code": response.status_code}
        for header in ("x-databricks-request-id", "x-request-id"):
            value = response.headers.get(header, "")
            if re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", value):
                observation[header] = value
        # IDs copiados solo de cabeceras observadas; run_id es una etiqueta local distinta.
        observer(observation)
    return record


class DatabricksOAuth(httpx.Auth):
    """El SDK conserva y renueva el token; se consulta en cada petición al mismo origen."""
    def __init__(self, config: Any):
        self.config = config
        self.origin = httpx.URL(workspace_host(config.host))
        self.lock = asyncio.Lock()

    async def async_auth_flow(self, request: httpx.Request):
        actual = (request.url.scheme, request.url.host, request.url.port)
        expected = (self.origin.scheme, self.origin.host, self.origin.port)
        if actual != expected:
            raise DemoError("ORIGIN")
        try:
            async with self.lock:
                headers = await asyncio.to_thread(self.config.authenticate)
        except Exception:
            raise DemoError("AUTH") from None
        request.headers.update(headers)
        yield request


def attention_config():
    from databricks.sdk.core import Config, oauth_service_principal
    host = workspace_host(required_env("AGENT_DB_HOST"))
    mode = selected_auth_mode()
    if mode == "azure-cli-user":
        from auth_runtime import create_user_config
        tenant_id = os.environ.get("MALLORCA_AZURE_TENANT_ID", "").strip() or None
        try:
            return create_user_config(host, tenant_id=tenant_id)
        except Exception:
            raise DemoError("CONFIG") from None
    client_id = required_env("AGENT_DB_CLIENT_ID")
    client_secret = required_env("AGENT_DB_CLIENT_SECRET")
    try:
        return Config(host=host, client_id=client_id, client_secret=client_secret,
                      auth_type="oauth-m2m", scopes=["ai-gateway"],
                      credentials_strategy=oauth_service_principal, config_file=os.devnull,
                      profile="", token="", group_id="", disable_async_token_refresh=True)
    except Exception:
        raise DemoError("CONFIG") from None


def validate_conditions(payload: Any, booking_id: str, catalog: str = "mallorca_hospitality") -> dict:
    """Cierra proyección, tipos, reserva, origen de datos y límites de alcance."""
    booking_id = validate_booking_id(booking_id)
    if not isinstance(payload, dict) or set(payload) != {"booking", "source_view", *FLAGS}:
        raise DemoError("MCP_CONTRACT")
    booking = payload.get("booking")
    if not isinstance(booking, dict) or set(booking) != set(BOOKING_FIELDS):
        raise DemoError("MCP_CONTRACT")
    if (isinstance(booking["reservation_booking_id"], bool)
            or str(booking["reservation_booking_id"]) != booking_id
            or payload["source_view"] != f"{catalog}.demo_public.booking_conditions"
            or any(payload[flag] is not False for flag in FLAGS)):
        raise DemoError("MCP_CONTRACT")
    for field in ("allows_modification", "is_non_refundable"):
        if booking[field] is not None and type(booking[field]) is not bool:
            raise DemoError("MCP_CONTRACT")
    for field in ("confirmation_number", "hotel", "rate_plan_code", "guest_facing_summary", "terms_and_conditions"):
        if booking[field] is not None and (not isinstance(booking[field], str) or len(booking[field]) > 100000):
            raise DemoError("MCP_CONTRACT")
    for field in ("arrival_date", "departure_date"):
        try:
            if not isinstance(booking[field], str):
                raise ValueError
            date.fromisoformat(booking[field])
        except (TypeError, ValueError):
            raise DemoError("MCP_CONTRACT") from None
    if booking["departure_date"] <= booking["arrival_date"]:
        raise DemoError("MCP_CONTRACT")
    fee = booking["modification_fee"]
    if fee is not None:
        try:
            amount = Decimal(str(fee))
            if isinstance(fee, bool) or not amount.is_finite() or amount < 0:
                raise ValueError
        except (InvalidOperation, ValueError):
            raise DemoError("MCP_CONTRACT") from None
    window = booking["free_cancellation_window_hours"]
    if window is not None and (type(window) is not int or window < 0):
        raise DemoError("MCP_CONTRACT")
    if not any(isinstance(booking[f], str) and booking[f].strip()
               for f in ("guest_facing_summary", "terms_and_conditions")):
        raise DemoError("MCP_CONTRACT")
    return payload


def decode_tool_result(result: Any, booking_id: str, catalog: str) -> dict:
    if result.isError:
        raise DemoError("MCP_TOOL_ERROR")
    payload = result.structuredContent
    if payload is None:
        texts = [block.text for block in result.content if block.type == "text"]
        if len(texts) != 1:
            raise DemoError("MCP_CONTRACT")
        try:
            payload = json.loads(texts[0])
        except (ValueError, TypeError):
            raise DemoError("MCP_CONTRACT") from None
    if isinstance(payload, dict) and set(payload) == {"result"}:
        payload = payload["result"]
    return validate_conditions(payload, booking_id, catalog)


def validate_tool(tool: Any) -> None:
    schema = tool.inputSchema
    if (tool.name != TOOL_NAME or not isinstance(schema, dict)
            or schema.get("type") != "object" or set(schema.get("properties", {})) != {"booking_id"}
            or schema["properties"]["booking_id"].get("type") != "string"
            or set(schema.get("required", [])) != {"booking_id"}):
        raise DemoError("MCP_TOOLS")


async def fetch_booking_conditions(config: Any, booking_id: str, *, service: str | None = None,
                                   tags: dict[str, str] | None = None, observer=None) -> dict:
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from mcp.types import PaginatedRequestParams

    booking_id = validate_booking_id(booking_id)
    service = service_name(service or os.environ.get("MCP_SERVICE_NAME", DEFAULT_SERVICE))
    url = workspace_host(config.host) + "/ai-gateway/mcp-services/" + service
    try:
        async with httpx.AsyncClient(auth=DatabricksOAuth(config), headers=tag_headers(tags or request_tags()),
                                     timeout=httpx.Timeout(60.0, read=120.0), follow_redirects=False,
                                     event_hooks={"response": [response_hook("mcp", observer)]}) as http:
            async with streamable_http_client(url, http_client=http) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    found = []
                    cursors = set()
                    page = await session.list_tools()
                    for _ in range(20):
                        found.extend(page.tools)
                        if not page.nextCursor:
                            break
                        if page.nextCursor in cursors:
                            raise DemoError("MCP_TOOLS")
                        cursors.add(page.nextCursor)
                        page = await session.list_tools(params=PaginatedRequestParams(cursor=page.nextCursor))
                    else:
                        raise DemoError("MCP_TOOLS")
                    if len(found) != 1:
                        raise DemoError("MCP_TOOLS")
                    validate_tool(found[0])
                    result = await session.call_tool(TOOL_NAME, arguments={"booking_id": booking_id})
        # Decode after closing MCP task groups: otherwise AnyIO wraps this domain
        # error in ExceptionGroup and it is incorrectly classified as transport.
        return decode_tool_result(result, booking_id, service.split(".")[0])
    except DemoError:
        raise
    except Exception:
        # No se imprimen cuerpos remotos, cabeceras ni excepciones anidadas del transporte.
        raise DemoError("MCP_TRANSPORT") from None


def synthetic_conditions(booking_id: str = "SYNTHETIC-001") -> dict:
    """Solo para --offline. No representa una fila recuperada de Databricks."""
    return {"booking": {
        "reservation_booking_id": validate_booking_id(booking_id), "confirmation_number": "SYNTHETIC-ONLY",
        "hotel": "Hotel sintético del ensayo", "arrival_date": "2026-12-10", "departure_date": "2026-12-12",
        "rate_plan_code": "SYNTHETIC-FLEX", "allows_modification": True, "modification_fee": "25.00",
        "is_non_refundable": False, "free_cancellation_window_hours": 48,
        "guest_facing_summary": "EJEMPLO SINTÉTICO: modificación sujeta a disponibilidad y a diferencia de tarifa.",
        "terms_and_conditions": "EJEMPLO SINTÉTICO: no representa condiciones comerciales reales."
    }, "source_view": "mallorca_hospitality.demo_public.booking_conditions", **{flag: False for flag in FLAGS}}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Comprueba solo MCP; no llama al modelo ni modifica reservas.")
    parser.add_argument("--booking-id", help="Identificador de reserva; por defecto DEMO_BOOKING_ID.")
    parser.add_argument("--offline", action="store_true", help="Inspecciona solicitud y respuesta sintética; no usa red ni credenciales.")
    args = parser.parse_args(argv)
    try:
        load_local_env()
        booking_id = validate_booking_id(args.booking_id or ("SYNTHETIC-001" if args.offline else required_env("DEMO_BOOKING_ID")))
        tags = request_tags()
        if args.offline:
            print("OFFLINE — DATOS SINTÉTICOS. Sin llamadas a MCP, SQL ni modelos.")
            result = {"mode": "offline_synthetic", "request_tags": tags,
                      "tools/call": {"name": TOOL_NAME, "arguments": {"booking_id": booking_id}},
                      "synthetic_result": synthetic_conditions(booking_id)}
        else:
            console_auth_mode()
            result = asyncio.run(fetch_booking_conditions(attention_config(), booking_id, tags=tags, observer=console_observation))
            print(f"MCP comprobado. run_id={tags['run_id']}")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except DemoError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Interrumpido por el usuario.", file=sys.stderr)
        return 130
    except Exception:
        print(str(DemoError("INTERNAL")), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
