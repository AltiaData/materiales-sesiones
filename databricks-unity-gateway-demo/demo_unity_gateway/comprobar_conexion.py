"""Comprueba sesión, SQL y recursos de Mallorca sin crear ni modificar objetos."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import sys

import httpx
from databricks.sdk import WorkspaceClient
from auth_runtime import create_user_config, get_auth_mode, load_demo_environment
from gateway_client import GatewayClient


def safe_code(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Z0-9_]{1,100}", value) else None


def inspect_response(response):
    try:
        data = response.json()
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {
        "http_status": response.status_code,
        "available": response.status_code == 200,
        "error_code": safe_code(data.get("error_code")),
    }


def run_check():
    load_demo_environment()
    if get_auth_mode() != "azure-cli-user":
        raise ValueError("Esta comprobación de preparación utiliza el modo azure-cli-user.")
    host = os.environ["REVENUE_DB_HOST"]
    warehouse_id = os.environ["REVENUE_SQL_WAREHOUSE_ID"]
    cfg = create_user_config(host)
    w = WorkspaceClient(config=cfg)
    me = w.current_user.me()
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "auth_mode": "azure-cli-user",
        "workspace_authenticated": bool(me.id),
        "shared_user_identity": True,
        "no_separate_service_principals_verified": True,
        "sql_connected": False,
    }
    # Constant query: no business/source data is read or changed.
    try:
        with GatewayClient(host, auth_mode="azure-cli-user", scopes=("sql",),
                           user_config_factory=lambda **_: cfg) as client:
            result = client.execute_sql(
                "SELECT 1 AS connection_ok", warehouse_id, expected_rows=1,
                timeout_seconds=60,
            )
            report["sql_connected"] = result.rows == [{"connection_ok": "1"}]
            report["sql_statement_id"] = result.statement_id
    except Exception as exc:
        report["sql_error_type"] = type(exc).__name__
    resources = {
        "catalog": "/api/2.1/unity-catalog/catalogs/mallorca_hospitality",
        "booking_weekly": "/api/2.1/unity-catalog/tables/mallorca_hospitality.demo_public.booking_weekly",
        "performance_daily": "/api/2.1/unity-catalog/tables/mallorca_hospitality.demo_public.performance_daily",
        "booking_conditions": "/api/2.1/unity-catalog/tables/mallorca_hospitality.demo_public.booking_conditions",
        "revenue_llm": "/api/2.1/unity-catalog/model-services/mallorca_hospitality.ai.revenue_llm",
        "atencion_llm": "/api/2.1/unity-catalog/model-services/mallorca_hospitality.ai.atencion_llm",
        "condiciones_mcp": "/api/2.1/unity-catalog/mcp-services/mallorca_hospitality.ai.condiciones_mcp",
    }
    report["resources"] = {}
    with httpx.Client(base_url=cfg.host, timeout=20, follow_redirects=False) as http:
        for key, path in resources.items():
            try:
                report["resources"][key] = inspect_response(http.get(path, headers=cfg.authenticate()))
            except Exception as exc:
                report["resources"][key] = {"available": False, "error_type": type(exc).__name__}
    report["demo_resources_available"] = all(r["available"] for r in report["resources"].values())
    report["full_demo_verified"] = False
    report["note"] = (
        "La conexión no despliega datos, servicios ni alojamiento MCP. "
        "La disponibilidad por API tampoco valida el resultado de las demos. "
        "El usuario compartido sirve para preparación; no demuestra aislamiento por agente."
    )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Guardar evidencia JSON en un archivo nuevo.")
    parser.add_argument("--require-demo-resources", action="store_true",
                        help="Código 2 si falta algún recurso, incluso con conexión correcta.")
    args = parser.parse_args(argv)
    logging.getLogger("databricks.sdk").setLevel(logging.CRITICAL)
    logging.getLogger("azure").setLevel(logging.CRITICAL)
    try:
        report = run_check()
        code = 0 if report["workspace_authenticated"] and report["sql_connected"] else 1
        if args.require_demo_resources and not report["demo_resources_available"]:
            code = 2
    except Exception as exc:
        report = {"workspace_authenticated": False, "sql_connected": False,
                  "error_type": type(exc).__name__,
                  "instruction": "Revisar configuración y sesión Azure CLI del tenant del workspace."}
        code = 1
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(payload + "\n")
        except OSError:
            print("No se pudo guardar la evidencia; comprobar la ruta y que no exista.", file=sys.stderr)
            code = 1
    print(payload)
    return code

if __name__ == "__main__":
    raise SystemExit(main())
