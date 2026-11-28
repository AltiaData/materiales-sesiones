"""Bounded Databricks SQL and Unity Gateway clients for the Mallorca demo.

API contracts checked against Databricks documentation on 2026-11-23.
No credentials or response Authorization headers are included in evidence.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import urlsplit

import httpx
from databricks.sdk.core import Config
from databricks.sdk.credentials_provider import oauth_service_principal


class DemoError(Exception):
    """An expected failure, with safe evidence suitable for a local report."""

    def __init__(self, message: str, *, evidence: dict[str, Any] | None = None):
        super().__init__(message)
        self.evidence = evidence or {}


def validate_identifier(value: str, label: str = "identificador") -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}", value):
        raise DemoError(f"{label}: usar letras, números y guion bajo; empezar por letra o guion bajo.")
    return value


def validate_service(value: str) -> str:
    if not isinstance(value, str) or len(value.split(".")) != 3:
        raise DemoError("El servicio debe tener formato catalogo.esquema.servicio.")
    for part in value.split("."):
        validate_identifier(part, "Servicio de modelo")
    return value


def validate_host(value: str) -> str:
    """Accept a workspace HTTPS origin, never an arbitrary URL or account host."""
    try:
        parts = urlsplit(value)
        hostname = parts.hostname or ""
        valid_suffix = any(
            hostname.endswith(suffix) and hostname != suffix[1:]
            for suffix in (".cloud.databricks.com", ".azuredatabricks.net", ".gcp.databricks.com")
        )
        valid = (
            isinstance(value, str)
            and value == value.strip()
            and not any(c.isspace() for c in value)
            and parts.scheme == "https"
            and valid_suffix
            and not hostname.startswith("accounts.")
            and re.fullmatch(r"[a-z0-9.-]+", hostname)
            and parts.port in (None, 443)
            and not parts.username
            and not parts.password
            and parts.path in ("", "/")
            and not parts.query
            and not parts.fragment
        )
    except (TypeError, ValueError):
        valid = False
    if not valid:
        raise DemoError("Host no válido: indicar solo el origen HTTPS de un workspace Databricks.")
    return f"https://{hostname}"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class SqlResult:
    statement_id: str
    columns: list[dict[str, Any]]
    rows: list[dict[str, str | None]]
    evidence: list[dict[str, Any]]


class GatewayClient:
    """Explicit M2M or Azure CLI user auth, fresh headers, no HTTP retries.

    `scopes` restricts permitted operations in this client. Only M2M requests
    these OAuth scopes; Azure CLI obtains a Databricks resource token and does
    not narrow that token to sql/ai-gateway.
    `transport`, auth factories, `clock` and `sleep` allow offline unit tests.
    Do not pass a preauthenticated HTTP client; each instance has one identity.
    """

    def __init__(
        self,
        host: str,
        client_id: str | None = None,
        client_secret: str | None = None,
        *,
        auth_mode: str = "oauth-m2m",
        tenant_id: str | None = None,
        scopes: Sequence[str] = ("sql", "ai-gateway"),
        transport: httpx.BaseTransport | None = None,
        config_factory: Callable[..., Any] = Config,
        user_config_factory: Callable[..., Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.host = validate_host(host)
        if auth_mode not in ("oauth-m2m", "azure-cli-user"):
            raise DemoError("Modo de autenticación no válido: usar oauth-m2m o azure-cli-user.")
        if auth_mode == "oauth-m2m" and (not client_id or not client_secret):
            raise DemoError("Faltan el client ID o el secreto OAuth de esta aplicación.")
        if not scopes or not set(scopes).issubset({"sql", "ai-gateway"}):
            raise DemoError("Las operaciones permitidas de esta demo deben ser sql y/o ai-gateway.")
        self.auth_mode = auth_mode
        self.identity_kind = "user" if auth_mode == "azure-cli-user" else "service_principal"
        self.client_id = client_id if auth_mode == "oauth-m2m" else None
        self.scopes = tuple(sorted(set(scopes)))
        self._secrets = {client_secret} if client_secret else set()
        self._clock, self._sleep = clock, sleep
        try:
            if auth_mode == "azure-cli-user":
                if user_config_factory is None:
                    from auth_runtime import create_user_config

                    user_config_factory = create_user_config
                self._config = user_config_factory(host=self.host, tenant_id=tenant_id)
            else:
                self._config = config_factory(
                    host=self.host,
                    client_id=client_id,
                    client_secret=client_secret,
                    auth_type="oauth-m2m",
                    scopes=list(self.scopes),
                    credentials_strategy=oauth_service_principal,
                    # Never fall back to a person's CLI profile or PAT in M2M.
                    config_file=os.devnull,
                    profile="",
                    token="",
                    group_id="",
                    disable_async_token_refresh=True,
                )
        except Exception:
            message = (
                "No se pudo configurar la sesión de usuario de Azure CLI; revisar host, tenant y sesión."
                if auth_mode == "azure-cli-user"
                else "No se pudo configurar OAuth M2M; revisar host, secreto y scopes."
            )
            raise DemoError(message) from None
        self._http = httpx.Client(
            base_url=self.host,
            timeout=httpx.Timeout(25.0, connect=10.0),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
        )

    def __enter__(self) -> "GatewayClient":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _safe(self, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                str(k): self._safe(v)
                for k, v in value.items()
                if str(k).lower() not in {"authorization", "cookie", "set-cookie", "access_token", "client_secret"}
            }
        if isinstance(value, list):
            return [self._safe(v) for v in value]
        if isinstance(value, str):
            for secret in sorted(self._secrets, key=len, reverse=True):
                if secret:
                    value = value.replace(secret, "[REDACTED]")
            return re.sub(r"(?i)\bBearer\s+[^\s\"']+", "Bearer [REDACTED]", value)
        return value

    def _request(
        self,
        method: str,
        path: str,
        *,
        payload: Mapping[str, Any] | None = None,
        extra_headers: Mapping[str, str] | None = None,
        timeout: float = 25.0,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not path.startswith(("/api/2.0/sql/statements", "/ai-gateway/mlflow/v1/")) or "?" in path or "#" in path:
            raise DemoError("Ruta API fuera del alcance de la demo.")
        started = self._clock()
        evidence: dict[str, Any] = {"started_at_utc": utc_now(), "method": method, "path": path}
        try:
            # SDK token caching/renewal occurs here, not once at program startup.
            auth_headers = self._config.authenticate()
            authorization = next((v for k, v in auth_headers.items() if k.lower() == "authorization"), None)
            if not isinstance(authorization, str) or not authorization.startswith("Bearer "):
                raise ValueError("OAuth header missing")
            self._secrets.add(authorization)
            self._secrets.add(authorization.removeprefix("Bearer "))
        except Exception:
            raise DemoError("No se pudo obtener o renovar el token de la identidad configurada.", evidence=evidence) from None
        headers = {"Authorization": authorization, "Content-Type": "application/json"}
        if extra_headers:
            if set(extra_headers) != {"Databricks-Ai-Gateway-Request-Tags"}:
                raise DemoError("Cabeceras adicionales fuera del alcance permitido.")
            headers.update(extra_headers)
        try:
            response = self._http.request(method, path, headers=headers, json=payload, timeout=max(0.1, timeout))
        except httpx.RequestError as exc:
            evidence.update({"elapsed_ms": round((self._clock() - started) * 1000), "transport_error": type(exc).__name__})
            raise DemoError("Error de conexión o tiempo de espera HTTP; no se reintenta automáticamente.", evidence=evidence) from None
        evidence.update({"http_status": response.status_code, "elapsed_ms": round((self._clock() - started) * 1000)})
        diagnostics = {
            key: response.headers[key]
            for key in ("x-request-id", "x-databricks-request-id", "retry-after")
            if key in response.headers
        }
        if diagnostics:
            evidence["response_diagnostics"] = self._safe(diagnostics)
        if len(response.content) > 1_000_000:
            raise DemoError("Respuesta demasiado grande para esta demo.", evidence=evidence)
        try:
            data = response.json()
        except ValueError:
            # Cancellation acknowledges receipt and can have an empty response.
            data = {} if path.endswith("/cancel") and not response.content.strip() else {"non_json_body": response.text[:2000]}
        if not 200 <= response.status_code < 300:
            evidence["error_response"] = self._safe(data)
            raise DemoError(f"HTTP {response.status_code}; revisar la causa registrada, sin atribuirla automáticamente al Gateway.", evidence=evidence)
        if not isinstance(data, dict) or "non_json_body" in data:
            raise DemoError("La API no devolvió un objeto JSON válido.", evidence=evidence)
        return data, evidence

    def execute_sql(
        self,
        statement: str,
        warehouse_id: str,
        *,
        expected_rows: int,
        timeout_seconds: float = 45.0,
        poll_interval: float = 0.5,
        max_polls: int = 60,
    ) -> SqlResult:
        if "sql" not in self.scopes:
            raise DemoError("Este cliente no tiene habilitada la operación sql.")
        if not re.fullmatch(r"[a-fA-F0-9]{16}", warehouse_id or ""):
            raise DemoError("El warehouse ID debe contener 16 caracteres hexadecimales.")
        if not 0 < timeout_seconds <= 120 or not 0 < poll_interval <= 5 or not 1 <= max_polls <= 120:
            raise DemoError("Límites de espera SQL no válidos.")
        if not 1 <= expected_rows <= 100:
            raise DemoError("El resultado esperado debe tener entre 1 y 100 filas.")
        deadline = self._clock() + timeout_seconds
        events: list[dict[str, Any]] = []
        statement_id: str | None = None
        pending = False
        try:
            response, event = self._request(
                "POST", "/api/2.0/sql/statements",
                payload={
                    "warehouse_id": warehouse_id, "statement": statement,
                    "wait_timeout": "0s", "on_wait_timeout": "CONTINUE",
                    "disposition": "INLINE", "format": "JSON_ARRAY",
                    "row_limit": 100, "byte_limit": 200000,
                }, timeout=min(25.0, timeout_seconds),
            )
            events.append(event)
            candidate = response.get("statement_id")
            if not isinstance(candidate, str) or not re.fullmatch(r"[A-Za-z0-9-]{1,100}", candidate):
                raise DemoError("La API no devolvió un statement_id utilizable.")
            statement_id = candidate
            polls = 0
            while True:
                if response.get("statement_id") != statement_id:
                    raise DemoError("El resultado SQL pertenece a otro statement_id.")
                status = response.get("status")
                if not isinstance(status, dict):
                    raise DemoError("Falta el estado de la consulta SQL.")
                state = status.get("state")
                pending = state in {"PENDING", "RUNNING"}
                if state == "SUCCEEDED":
                    columns, rows = self._inline_rows(response, expected_rows)
                    return SqlResult(statement_id, columns, rows, events)
                if state in {"FAILED", "CANCELED", "CLOSED"}:
                    raise DemoError(f"La consulta SQL terminó en estado {state}.", evidence={"sql_status": self._safe(status)})
                if not pending:
                    raise DemoError("Estado SQL desconocido; se detiene el ensayo.")
                remaining = deadline - self._clock()
                if remaining <= 0 or polls >= max_polls:
                    raise DemoError("Tiempo o número máximo de consultas de estado SQL alcanzado.")
                self._sleep(min(poll_interval, remaining))
                remaining = deadline - self._clock()
                if remaining <= 0:
                    raise DemoError("Tiempo máximo de espera SQL alcanzado.")
                response, event = self._request(
                    "GET", f"/api/2.0/sql/statements/{statement_id}", timeout=min(25.0, remaining)
                )
                events.append(event)
                polls += 1
        except DemoError as exc:
            if statement_id and pending:
                try:
                    _, cancel_event = self._request("POST", f"/api/2.0/sql/statements/{statement_id}/cancel", timeout=5.0)
                    events.append(cancel_event)
                    exc.evidence["cancel_requested"] = True
                except DemoError as cancel_exc:
                    exc.evidence["cancel_requested"] = False
                    exc.evidence["cancel_error"] = cancel_exc.evidence
            exc.evidence.update({"statement_id": statement_id, "http_events": events})
            raise

    @staticmethod
    def _inline_rows(response: dict[str, Any], expected_rows: int) -> tuple[list[dict[str, Any]], list[dict[str, str | None]]]:
        manifest, result = response.get("manifest"), response.get("result")
        if not isinstance(manifest, dict) or not isinstance(result, dict):
            raise DemoError("SQL SUCCEEDED sin manifest/result completos.")
        if manifest.get("format") != "JSON_ARRAY" or response.get("disposition", "INLINE") != "INLINE" or manifest.get("disposition", "INLINE") != "INLINE":
            raise DemoError("Solo se admiten resultados INLINE/JSON_ARRAY.")
        if manifest.get("truncated") is not False:
            raise DemoError("El resultado SQL está truncado o no confirma que esté completo.")
        if result.get("external_links") or result.get("external_link") or "data_array" not in result:
            raise DemoError("No se admiten enlaces externos como resultado SQL.")
        if manifest.get("total_chunk_count") != 1 or result.get("chunk_index", 0) != 0 or result.get("row_offset", 0) != 0:
            raise DemoError("Se esperaba un único bloque SQL completo.")
        chunks = manifest.get("chunks", [])
        if not isinstance(chunks, list) or len(chunks) > 1:
            raise DemoError("Metadatos de bloques SQL inesperados.")
        for item in [manifest, result, *chunks]:
            if not isinstance(item, dict) or item.get("next_chunk_index") is not None or item.get("next_chunk_internal_link"):
                raise DemoError("No se admiten páginas SQL adicionales.")
        if chunks and (chunks[0].get("chunk_index") != 0 or chunks[0].get("row_offset") != 0 or chunks[0].get("row_count") != expected_rows):
            raise DemoError("El manifest no describe un bloque completo del tamaño esperado.")
        schema = manifest.get("schema", {})
        columns = schema.get("columns") if isinstance(schema, dict) else None
        data = result.get("data_array")
        if not isinstance(columns, list) or not columns or not isinstance(data, list):
            raise DemoError("Esquema o filas SQL no válidos.")
        names = [col.get("name") if isinstance(col, dict) else None for col in columns]
        if any(not isinstance(name, str) for name in names) or len(set(names)) != len(names):
            raise DemoError("El esquema SQL contiene columnas duplicadas o inválidas.")
        if schema.get("column_count") != len(columns):
            raise DemoError("El número de columnas SQL no coincide con el manifest.")
        if any(col.get("position") != index for index, col in enumerate(columns)):
            raise DemoError("El orden de columnas SQL es inconsistente.")
        if len(data) != expected_rows or manifest.get("total_row_count") != expected_rows or result.get("row_count") != expected_rows:
            raise DemoError(f"Se esperaban exactamente {expected_rows} filas SQL completas.")
        for row in data:
            if not isinstance(row, list) or len(row) != len(names) or any(v is not None and not isinstance(v, str) for v in row):
                raise DemoError("Formato JSON_ARRAY inesperado en las filas SQL.")
        return columns, [dict(zip(names, row)) for row in data]

    def chat(
        self,
        model_service: str,
        messages: list[dict[str, str]],
        *,
        run_id: str,
        agent: str,
        max_tokens: int = 700,
        timeout_seconds: float = 45.0,
    ) -> dict[str, Any]:
        if "ai-gateway" not in self.scopes:
            raise DemoError("Este cliente no tiene habilitada la operación ai-gateway.")
        validate_service(model_service)
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", run_id) or not re.fullmatch(r"[a-z_]{1,32}", agent):
            raise DemoError("run_id o agent no válidos.")
        if not 1 <= max_tokens <= 2000:
            raise DemoError("max_tokens fuera del límite de la demo.")
        if not 0 < timeout_seconds <= 120:
            raise DemoError("timeout_seconds debe ser mayor que 0 y no superar 120.")
        payload = {"model": model_service, "messages": messages, "max_tokens": max_tokens, "stream": False}
        tags = json.dumps({"event": "mallorca_demo", "run_id": run_id, "agent": agent}, separators=(",", ":"))
        try:
            response, evidence = self._request(
                "POST", "/ai-gateway/mlflow/v1/chat/completions", payload=payload,
                extra_headers={"Databricks-Ai-Gateway-Request-Tags": tags}, timeout=timeout_seconds,
            )
        except DemoError as exc:
            exc.evidence.update({"model_service": model_service, "agent": agent, "run_id": run_id})
            raise
        evidence.update({"model_service": model_service, "agent": agent, "run_id": run_id})
        choices = response.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise DemoError("Respuesta del modelo sin choices válidos.", evidence=evidence)
        choice = choices[0]
        if choice.get("finish_reason") != "stop":
            raise DemoError("El modelo no confirma una respuesta completa; no se entrega texto parcial.", evidence=evidence)
        message = choice.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str) or not message["content"].strip():
            raise DemoError("Respuesta del modelo sin texto; no se inventa una respuesta alternativa.", evidence=evidence)
        return {
            "text": self._safe(message["content"]),
            "finish_reason": choice.get("finish_reason"),
            "model_response_id": self._safe(response.get("id")),
            "usage_reported_by_response": self._safe(response.get("usage")),
            "evidence": evidence,
        }
