"""Run real M2M demo flows and negative permissions checks with redacted evidence."""
from __future__ import annotations
import argparse
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "demo_unity_gateway"))
from gateway_client import GatewayClient, DemoError
from revenue_demo import build_report
from atencion_demo import run_attention
from check_booking_mcp import attention_config, request_tags, DemoError as AttentionError


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("suite", choices=("revenue", "atencion", "isolation"))
    p.add_argument("--config", type=Path, default=ROOT / ".local/databricks-secrets/runtime.json")
    p.add_argument("--booking-id", choices=("900020001", "900020002", "999999999"),
                   help="Run one Attention case, useful for regression without repeating model calls.")
    args = p.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    os.environ.update({k: str(v) for k, v in config.items() if "SECRET_ID" not in k})
    os.environ["MALLORCA_SOURCE_ENV"] = ""
    os.environ["MALLORCA_AUTH_MODE"] = "oauth-m2m"
    results = []
    if args.suite == "revenue":
        try:
            report = build_report(offline=False, env=os.environ, run_id=str(uuid.uuid4()))
            results.append({"case": "revenue_sql_model_contract", "passed": report["model_result"].get("finish_reason") == "stop",
                            "requires_semantic_review": True, "report": report})
        except DemoError as exc:
            results.append({"case": "revenue_sql_model_contract", "passed": False, "error": str(exc), "evidence": exc.evidence})
    elif args.suite == "atencion":
        for booking in ((args.booking_id,) if args.booking_id else ("900020001", "900020002", "999999999")):
            try:
                conditions, draft = asyncio.run(run_attention(attention_config(), booking,
                    "Quiero cambiar las fechas de mi estancia. ¿Qué condiciones se aplican?", request_tags()))
                results.append({"case": booking, "passed": booking != "999999999",
                                "conditions": conditions, "draft": draft})
            except AttentionError as exc:
                results.append({"case": booking, "passed": booking == "999999999" and exc.code == "MCP_TOOL_ERROR",
                                "error_code": exc.code})
    else:
        from deploy_databricks_demo import client as admin_client
        admin = admin_client()
        existing_services = {name: bool(admin.ai_gateway.get_model_service("model-services/mallorca_hospitality.ai." + name).name)
                             for name in ("revenue_llm", "atencion_llm")}
        for prefix, forbidden in (("REVENUE", "booking_conditions"), ("BACKEND", "booking_weekly"),
                                   ("AGENT", "booking_conditions")):
            if prefix != "AGENT":
                # Confirm the principal can execute SQL before attributing failure to table isolation.
                with GatewayClient(config[prefix + "_DB_HOST"], config[prefix + "_DB_CLIENT_ID"],
                        config[prefix + "_DB_CLIENT_SECRET"], scopes=("sql",)) as client:
                    probe = client.execute_sql("SELECT 1 AS connection_ok", config["REVENUE_SQL_WAREHOUSE_ID"], expected_rows=1)
                results.append({"case": prefix + "_sql_allowed", "passed": probe.rows == [{"connection_ok": "1"}],
                                "statement_id": probe.statement_id})
            try:
                with GatewayClient(config[prefix + "_DB_HOST"], config[prefix + "_DB_CLIENT_ID"],
                        config[prefix + "_DB_CLIENT_SECRET"], scopes=("sql",)) as client:
                    client.execute_sql(f"SELECT * FROM mallorca_hospitality.demo_public.{forbidden} LIMIT 1",
                        config["REVENUE_SQL_WAREHOUSE_ID"], expected_rows=1)
                results.append({"case": prefix + "_denied_" + forbidden, "passed": False})
            except DemoError as exc:
                evidence = exc.evidence
                # Only an authorization failure counts as isolation evidence.
                serialized = json.dumps(evidence)
                denied = any(x in serialized for x in ("PERMISSION_DENIED", '"status": 403', '"status_code": 403',
                    '"http_status": 403', "INSUFFICIENT_PERMISSIONS")) or "permission" in str(exc).lower()
                if prefix != "AGENT":
                    denied = denied and "sql_status" in evidence
                results.append({"case": prefix + "_denied_" + forbidden, "passed": denied,
                                "error": str(exc), "evidence": evidence})
        for prefix, forbidden in (("REVENUE", "atencion_llm"), ("AGENT", "revenue_llm")):
            try:
                with GatewayClient(config[prefix + "_DB_HOST"], config[prefix + "_DB_CLIENT_ID"],
                        config[prefix + "_DB_CLIENT_SECRET"], scopes=("ai-gateway",)) as client:
                    client.chat("mallorca_hospitality.ai." + forbidden, [{"role": "user", "content": "Responde OK"}],
                                run_id=str(uuid.uuid4()), agent="isolation_probe", max_tokens=16)
                results.append({"case": prefix + "_denied_" + forbidden, "passed": False})
            except DemoError as exc:
                results.append({"case": prefix + "_denied_" + forbidden,
                                "passed": existing_services[forbidden] and exc.evidence.get("http_status") in (403, 404),
                                "admin_confirmed_service_exists": existing_services[forbidden],
                                "error": str(exc), "evidence": exc.evidence})
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = ROOT / "runs" / stamp / (args.suite + ".json")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"suite": args.suite, "passed": all(x["passed"] for x in results),
                      "evidence": str(path), "cases": [{"case": x["case"], "passed": x["passed"]} for x in results]}))
    return 0 if all(x["passed"] for x in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
