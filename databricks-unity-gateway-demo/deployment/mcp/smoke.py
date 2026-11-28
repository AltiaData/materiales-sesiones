"""Remote MCP acceptance; secrets remain in memory, evidence contains statuses only."""
from __future__ import annotations
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

import httpx
from azure.identity import AzureCliCredential
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "demo_unity_gateway"))
from check_booking_mcp import decode_tool_result, validate_tool


async def run(host, vault, include_sql, evidence):
    evidence.update(checked_at=datetime.now(timezone.utc).isoformat(), host=host, checks=[])
    def record(name, passed, status=None):
        evidence["checks"].append({"check": name, "passed": passed, "status": status})
    token = AzureCliCredential().get_token("https://vault.azure.net/.default").token
    async with httpx.AsyncClient(timeout=30, follow_redirects=False) as http:
        response = await http.get(vault.rstrip("/") + "/secrets/provider-bearer?api-version=7.4",
                                  headers={"Authorization": "Bearer " + token})
        response.raise_for_status()
        bearer = response.json()["value"]
        for path in ("healthz", "readyz"):
            response = await http.get(f"https://{host}/{path}")
            record(path, response.status_code == 200, response.status_code)
        for name, headers in (("missing_bearer", {}), ("wrong_bearer", {"Authorization": "Bearer wrong"})):
            response = await http.post(f"https://{host}/mcp", json={}, headers=headers)
            record(name, response.status_code == 401, response.status_code)
        headers = {"Authorization": "Bearer " + bearer, "Accept": "application/json, text/event-stream"}
        request = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "azure-smoke", "version": "1"}}}
        response = await http.post(f"https://{host}/mcp", headers={**headers, "Origin": "https://evil.example.test"}, json=request)
        record("invalid_origin", response.status_code == 403, response.status_code)
        response = await http.post(f"https://{host}/mcp", headers={**headers, "Host": "evil.example.test"}, json=request)
        record("invalid_host", 400 <= response.status_code < 500, response.status_code)
    async with httpx.AsyncClient(headers={"Authorization": "Bearer " + bearer}, timeout=120) as http:
        async with streamable_http_client(f"https://{host}/mcp", http_client=http) as (read, write, _):
            async with ClientSession(read, write) as session:
                initialized = await session.initialize()
                record("initialize", bool(initialized.protocolVersion))
                tools = await session.list_tools()
                valid = len(tools.tools) == 1
                if valid:
                    validate_tool(tools.tools[0])
                record("tools_list", valid)
                if include_sql:
                    for booking in ("900020001", "900020002"):
                        result = await session.call_tool("get_booking_conditions", {"booking_id": booking})
                        decode_tool_result(result, booking, "mallorca_hospitality")
                        record("booking_" + booking, True)
                    result = await session.call_tool("get_booking_conditions", {"booking_id": "999999999"})
                    record("unknown_booking", bool(result.isError))
                    booking_ids = ("900020001", "900020002")
                    concurrent = await asyncio.gather(*(session.call_tool("get_booking_conditions", {"booking_id": booking})
                                                        for booking in booking_ids))
                    for booking, result in zip(booking_ids, concurrent):
                        decode_tool_result(result, booking, "mallorca_hospitality")
                    record("concurrent_booking_isolation", True)
    evidence["passed"] = all(check["passed"] for check in evidence["checks"])
    return evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--vault", required=True)
    parser.add_argument("--include-sql", action="store_true")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = {"passed": False}
    try:
        asyncio.run(run(args.host, args.vault, args.include_sql, result))
    except Exception as exc:
        result.update(passed=False, error_type=type(exc).__name__)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 2)
