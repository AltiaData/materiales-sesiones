"""Register the deployed MCP in Unity Gateway using Key Vault credentials in memory."""
from __future__ import annotations
import argparse
import json
import logging
from pathlib import Path
import re
import sys
import httpx
from azure.identity import AzureCliCredential
from databricks.sdk.errors import NotFound
from databricks.sdk.service import catalog as c
from deploy_databricks_demo import client, CATALOG, SECRETS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True)
    p.add_argument("--vault", required=True, help="Key Vault resource name")
    p.add_argument("--secret-name", default="provider-bearer")
    args = p.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.[a-z0-9]+\.azurecontainerapps\.io", args.host):
        raise ValueError("Expected the deployed Azure Container Apps FQDN")
    if not re.fullmatch(r"[a-zA-Z0-9-]{3,24}", args.vault):
        raise ValueError("Invalid vault name")
    if not re.fullmatch(r"[a-zA-Z0-9-]+", args.secret_name):
        raise ValueError("Invalid secret name")
    logging.getLogger("azure").setLevel(logging.ERROR)
    logging.getLogger("databricks.sdk").setLevel(logging.ERROR)
    w = client()
    name = CATALOG + ".ai.booking_mcp_http"
    try:
        w.connections.get(name)
    except NotFound:
        credential = AzureCliCredential()
        token = credential.get_token("https://vault.azure.net/.default").token
        response = httpx.get(f"https://{args.vault}.vault.azure.net/secrets/{args.secret_name}",
                            params={"api-version": "7.4"}, headers={"Authorization": "Bearer " + token}, timeout=30)
        response.raise_for_status()
        bearer = response.json()["value"]
        if not bearer:
            raise ValueError("Provider credential is empty")
        w.connections.create(name="booking_mcp_http", parent="schemas/" + CATALOG + ".ai",
            connection_type=c.ConnectionType.HTTP,
            options={"host": "https://" + args.host, "port": "443", "base_path": "/mcp", "bearer_token": bearer},
            comment="Authenticated Azure Container Apps MCP for Mallorca demo")
    full_name = CATALOG + ".ai.condiciones_mcp"
    try:
        service = w.ai_gateway.get_mcp_service("mcp-services/" + full_name)
    except NotFound:
        service = w.ai_gateway.create_mcp_service(parent="schemas/" + CATALOG + ".ai",
            mcp_service_id="condiciones_mcp", mcp_service=c.McpService(comment="Read-only booking conditions",
                config=c.McpServiceConfig(source_connection=c.McpServiceConfigSourceConnection(name="connections/" + name),
                                         include_tool_selectors=["get_booking_conditions"])))
    settings = json.loads(SECRETS.read_text())
    w.grants.update("mcp_service", full_name,
        changes=[c.PermissionsChange(principal=settings["AGENT_DB_CLIENT_ID"], add=[c.Privilege.EXECUTE])])
    print(json.dumps({"connection": name, "mcp_service": service.name, "attention_execute": True}))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # A transport or API error must never reveal connection options.
        print(json.dumps({"status": "failed", "error_type": type(exc).__name__}), file=sys.stderr)
        raise SystemExit(1)
