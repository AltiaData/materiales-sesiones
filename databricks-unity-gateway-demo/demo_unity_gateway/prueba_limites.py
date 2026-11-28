"""Prueba opcional y acotada del límite ya configurado; nunca lo modifica."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import time
import uuid

from auth_runtime import get_auth_mode, load_demo_environment
from gateway_client import DemoError, GatewayClient, validate_service

SEQUENCE = ("revenue",) * 4 + ("atencion",) + ("revenue",) * 3 + ("atencion",) + ("revenue",) * 3


def run_probe(clients, services, run_id, *, clock=time.monotonic):
    """No retries. A 429 alone does not identify the layer that rejected it."""
    started = clock()
    observations = []
    limited_index = None
    continuity = False
    for index, agent in enumerate(SEQUENCE, 1):
        remaining = 55.0 - (clock() - started)
        if remaining <= 0:
            break
        try:
            result = clients[agent].chat(
                services[agent], [{"role": "user", "content": "Responde únicamente OK."}],
                run_id=run_id, agent=agent, max_tokens=32,
                timeout_seconds=min(6.0, remaining),
            )
            evidence = result["evidence"]
            status = evidence.get("http_status")
        except DemoError as exc:
            evidence = exc.evidence
            status = evidence.get("http_status")
            observations.append({"attempt": index, "agent": agent, "status": status,
                                 "error": str(exc), "evidence": evidence})
            if agent == "revenue" and status == 429:
                limited_index = limited_index or index
                continue
            # Auth, transport and other statuses need investigation, not more traffic.
            break
        observations.append({"attempt": index, "agent": agent, "status": status,
                             "evidence": evidence})
        if agent == "atencion" and status == 200 and limited_index is not None:
            continuity = True
            break
    return {
        "run_id": run_id, "attempts": len(observations),
        "revenue_429_observed": limited_index is not None,
        "attention_succeeded_after_rejection": continuity,
        "cause_verified": False,
        "interpretation": (
            "Contrastar 429 con límite/configuración y registros: puede provenir del proveedor. "
            "No se han cambiado controles ni generado gasto para agotar un presupuesto."
        ),
        "observations": observations,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Muestra el plan; no envía peticiones.")
    parser.add_argument("--output", type=Path, help="JSON de evidencia nuevo; no sobrescribe.")
    args = parser.parse_args(argv)
    run_id = "limits_" + uuid.uuid4().hex
    try:
        try:
            load_demo_environment()
        except Exception:
            raise DemoError("No se pudo cargar la configuración local del ensayo.") from None
        if not args.offline and get_auth_mode() != "oauth-m2m":
            raise DemoError("La prueba de aislamiento requiere oauth-m2m y dos identidades diferentes; no se ejecuta con un usuario compartido.")
        if args.offline:
            report = {"mode": "OFFLINE_PLAN_ONLY", "network_calls": 0,
                      "run_id": run_id, "maximum_requests": len(SEQUENCE),
                      "sequence": list(SEQUENCE), "observed_results": None}
            code = 0
        else:
            config = {
                "revenue": ("REVENUE_DB_HOST", "REVENUE_DB_CLIENT_ID", "REVENUE_DB_CLIENT_SECRET"),
                "atencion": ("AGENT_DB_HOST", "AGENT_DB_CLIENT_ID", "AGENT_DB_CLIENT_SECRET"),
            }
            for names in config.values():
                if any(not os.environ.get(name) for name in names):
                    raise DemoError("Completar las credenciales de ambas identidades antes de la prueba.")
            if os.environ["REVENUE_DB_CLIENT_ID"] == os.environ["AGENT_DB_CLIENT_ID"]:
                raise DemoError("La prueba requiere dos identidades distintas.")
            services = {
                "revenue": validate_service(os.environ.get("REVENUE_MODEL_SERVICE", "mallorca_hospitality.ai.revenue_llm")),
                "atencion": validate_service(os.environ.get("ATENCION_MODEL_SERVICE", "mallorca_hospitality.ai.atencion_llm")),
            }
            if services["revenue"] == services["atencion"]:
                raise DemoError("La prueba requiere dos servicios distintos.")
            with ExitStack() as stack:
                clients = {
                    agent: stack.enter_context(GatewayClient(
                        *(os.environ[name] for name in names), scopes=("ai-gateway",)))
                    for agent, names in config.items()
                }
                if clients["revenue"].host != clients["atencion"].host:
                    raise DemoError("Ambos servicios deben pertenecer al mismo workspace para este ensayo.")
                report = run_probe(clients, services, run_id)
                report["mode"] = "ONLINE_LIMIT_PROBE"
                code = 0 if report["attention_succeeded_after_rejection"] else 2
    except DemoError as exc:
        report = {"mode": "OFFLINE" if args.offline else "ONLINE", "run_id": run_id,
                  "status": "FAILED", "error": str(exc), "evidence": exc.evidence}
        code = 2
    rendered = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("x", encoding="utf-8") as handle:
                handle.write(rendered + "\n")
        except OSError:
            print("No se pudo guardar el archivo; comprobar la ruta y que no exista.")
            code = 2
    print(rendered)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
