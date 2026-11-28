"""Store runtime secrets in Key Vault and emit nonsecret ARM parameters."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import re
import secrets
from urllib.parse import urlsplit

import httpx
from azure.identity import AzureCliCredential


def prepare(foundation_file: Path, backend_file: Path, digest: str, output_file: Path):
    outputs = json.loads(foundation_file.read_text(encoding="utf-8-sig"))
    values = {key: entry["value"] for key, entry in outputs.items()}
    backend = json.loads(backend_file.read_text(encoding="utf-8-sig"))
    required = ("BACKEND_DB_HOST", "BACKEND_DB_CLIENT_ID", "BACKEND_DB_CLIENT_SECRET", "BACKEND_SQL_HTTP_PATH")
    if not all(isinstance(backend.get(key), str) and backend[key].strip() for key in required):
        raise ValueError("Backend configuration is missing a required nonempty setting")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise ValueError("Use an immutable sha256 image digest")
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", backend["BACKEND_DB_CLIENT_ID"]):
        raise ValueError("Backend client ID must be a UUID")
    host = urlsplit(backend["BACKEND_DB_HOST"])
    if host.scheme != "https" or not (host.hostname or "").endswith(".azuredatabricks.net") or host.path not in ("", "/"):
        raise ValueError("Backend host must be an Azure Databricks HTTPS origin")
    if not re.fullmatch(r"/sql/1\.0/warehouses/[0-9a-fA-F]{16}", backend["BACKEND_SQL_HTTP_PATH"]):
        raise ValueError("Backend SQL HTTP path is invalid")
    vault = urlsplit(values["vaultUri"])
    if vault.scheme != "https" or not (vault.hostname or "").endswith(".vault.azure.net") or vault.username:
        raise ValueError("Unexpected Key Vault origin")
    credential = AzureCliCredential()
    token = credential.get_token("https://vault.azure.net/.default").token
    with httpx.Client(headers={"Authorization": "Bearer " + token}, timeout=30, follow_redirects=False) as client:
        def get(name):
            response = client.get(values["vaultUri"] + "secrets/" + name, params={"api-version": "7.4"})
            if response.status_code == 404:
                return None
            if response.status_code != 200:
                raise RuntimeError(f"Key Vault read failed: HTTP {response.status_code}")
            return response.json()["value"]
        def put(name, value):
            if get(name) == value:
                return
            response = client.put(values["vaultUri"] + "secrets/" + name, params={"api-version": "7.4"},
                                  json={"value": value, "attributes": {"enabled": True}})
            if response.status_code != 200:
                raise RuntimeError(f"Key Vault write failed: HTTP {response.status_code}")
        put("backend-db-client-secret", backend["BACKEND_DB_CLIENT_SECRET"])
        for key, name in (("REVENUE_DB_CLIENT_SECRET", "revenue-db-client-secret"),
                          ("AGENT_DB_CLIENT_SECRET", "atencion-db-client-secret")):
            if backend.get(key):
                put(name, backend[key])
        if get("provider-bearer") is None:
            put("provider-bearer", secrets.token_urlsafe(48))
    params = {key: values[key] for key in ("registryServer", "vaultUri", "environmentId", "identityId", "mcpHost")}
    params.update(imageDigest=digest, backendHost=backend["BACKEND_DB_HOST"],
                  backendClientId=backend["BACKEND_DB_CLIENT_ID"], backendSqlHttpPath=backend["BACKEND_SQL_HTTP_PATH"])
    document = {"$schema": "https://schema.management.azure.com/schemas/2019-04-01/deploymentParameters.json#",
                "contentVersion": "1.0.0.0", "parameters": {k: {"value": v} for k, v in params.items()}}
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print("Key Vault secrets prepared; nonsecret application parameters written.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--foundation", type=Path, required=True)
    parser.add_argument("--backend-config", type=Path, required=True)
    parser.add_argument("--image-digest", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        prepare(args.foundation, args.backend_config, args.image_digest, args.output)
    except Exception as exc:
        # The exception may originate in credentials or file parsing; never echo payloads.
        print("Preparation failed (" + type(exc).__name__ + "); check credentials, input files and Key Vault RBAC.")
        raise SystemExit(2)
