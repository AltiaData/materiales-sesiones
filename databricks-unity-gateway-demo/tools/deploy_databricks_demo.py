"""Provision the dedicated Mallorca demo in Databricks; never print credentials."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "demo_unity_gateway"))
from auth_runtime import create_user_config, load_demo_environment
from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service import jobs, workspace, iam, catalog as c

CATALOG = "mallorca_hospitality"
REMOTE = "/Shared/mallorca-unity-gateway-demo"
STATE = ROOT / ".local" / "databricks-deployment.json"
SECRETS = ROOT / ".local" / "databricks-secrets" / "runtime.json"


def client():
    load_demo_environment()
    return WorkspaceClient(config=create_user_config(os.environ["REVENUE_DB_HOST"]))


def state_update(**values):
    STATE.parent.mkdir(exist_ok=True)
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    state.update(values)
    STATE.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def bootstrap(w):
    try:
        cat = w.catalogs.get(CATALOG)
    except NotFound:
        # An isolated managed storage prefix within the existing authorized UC location.
        loc = w.external_locations.get("wsmvp")
        cat = w.catalogs.create(CATALOG, storage_root=loc.url.rstrip("/") + "/mallorca_hospitality",
                                comment="Mallorca Unity Gateway synthetic demonstration")
    for schema in ("demo_public", "ai", "observability"):
        try:
            w.schemas.get(f"{CATALOG}.{schema}")
        except NotFound:
            w.schemas.create(schema, CATALOG)
    print(json.dumps({"catalog": cat.name, "schemas_ready": True}))


def submit(w, start):
    # Notebook 00 includes a guard against reinstalling existing domain tables.
    # Do not skip it automatically, and do not permit concurrent runs.
    if STATE.exists():
        prior = json.loads(STATE.read_text()).get("run_id")
        if prior:
            run = w.jobs.get_run(prior)
            if run.state and run.state.life_cycle_state.value not in ("TERMINATED", "SKIPPED", "INTERNAL_ERROR"):
                raise RuntimeError("An earlier deployment run is still active")
    w.workspace.mkdirs(REMOTE)
    tasks = []
    for path in sorted((ROOT / "notebooks").glob("0[012]_*.ipynb")):
        index = int(path.name[:2])
        if index < start:
            continue
        remote_path = REMOTE + "/" + path.stem
        w.workspace.upload(remote_path, path.read_bytes(), format=workspace.ImportFormat.JUPYTER,
                           overwrite=True)
        task = jobs.SubmitTask(task_key=path.stem, notebook_task=jobs.NotebookTask(notebook_path=remote_path),
                               timeout_seconds=3600, max_retries=0)
        if tasks:
            task.depends_on = [jobs.TaskDependency(task_key=tasks[-1].task_key)]
        tasks.append(task)
    response = w.jobs.submit(run_name="Mallorca demo installation", tasks=tasks,
                             timeout_seconds=7200).response
    state_update(run_id=response.run_id)
    print(json.dumps({"run_id": response.run_id, "notebooks": [t.task_key for t in tasks]}))


def status(w):
    run_id = json.loads(STATE.read_text())["run_id"]
    run = w.jobs.get_run(run_id)
    result = {"run_id": run_id, "url": run.run_page_url, "state": run.state.as_dict(), "tasks": []}
    for task in run.tasks or []:
        item = {"key": task.task_key, "run_id": task.run_id, "state": task.state.as_dict()}
        if task.state and task.state.life_cycle_state.value == "TERMINATED":
            output = w.jobs.get_run_output(task.run_id)
            item["error"] = output.error
            item["result"] = output.notebook_output.result if output.notebook_output else None
        result["tasks"].append(item)
    print(json.dumps(result, indent=2))


def identities(w):
    if not SECRETS.parent.is_dir():
        raise RuntimeError("Create a private ACL-restricted .local/databricks-secrets directory first")
    runtime = json.loads(SECRETS.read_text()) if SECRETS.exists() else {}
    for role, prefix in (("revenue", "REVENUE"), ("atencion", "AGENT"), ("mcp", "BACKEND")):
        name = f"sp_mallorca_{role}"
        candidates = list(w.service_principals.list(filter=f'displayName eq "{name}"'))
        if len(candidates) > 1:
            raise RuntimeError("Ambiguous demo service principal")
        sp = candidates[0] if candidates else w.service_principals.create(
            display_name=name, active=True, entitlements=[iam.ComplexValue(value="workspace-access")])
        if prefix + "_DB_CLIENT_SECRET" not in runtime:
            # SDK 0.136 omits account_id from its proxy helper. The workspace proxy
            # requires it here; the authenticated SDK discovery supplies the ID.
            if not w.config.account_id:
                raise RuntimeError("Databricks account ID not resolved by discovery")
            secret = w.api_client.do("POST", f"/api/2.0/accounts/servicePrincipals/{sp.id}/credentials/secrets",
                body={"account_id": w.config.account_id, "lifetime": "604800s"})
            runtime[prefix + "_DB_CLIENT_SECRET"] = secret["secret"]
            runtime[prefix + "_DB_CLIENT_ID"] = sp.application_id
            runtime[prefix + "_SECRET_ID"] = secret["id"]
            runtime[prefix + "_DB_HOST"] = os.environ["REVENUE_DB_HOST"]
            SECRETS.write_text(json.dumps(runtime, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"principal": name, "application_id": sp.application_id, "secret_saved": True}))
        w.grants.update("catalog", CATALOG, changes=[c.PermissionsChange(
            principal=sp.application_id, add=[c.Privilege.USE_CATALOG])])
        schema = "demo_public" if role == "mcp" else "ai"
        w.grants.update("schema", CATALOG + "." + schema, changes=[c.PermissionsChange(
            principal=sp.application_id, add=[c.Privilege.USE_SCHEMA])])
        if role == "revenue":
            w.grants.update("schema", CATALOG + ".demo_public", changes=[c.PermissionsChange(
                principal=sp.application_id, add=[c.Privilege.USE_SCHEMA])])
        if role in ("revenue", "mcp"):
            w.service_principals.patch(sp.id, schemas=[iam.PatchSchema.URN_IETF_PARAMS_SCIM_API_MESSAGES_2_0_PATCH_OP],
                operations=[iam.Patch(op=iam.PatchOp.ADD, path="entitlements", value=[{"value": "databricks-sql-access"}])])
            w.permissions.update("sql/warehouses", os.environ["REVENUE_SQL_WAREHOUSE_ID"],
                access_control_list=[iam.AccessControlRequest(service_principal_name=sp.application_id,
                    permission_level=iam.PermissionLevel.CAN_USE)])
    runtime.update(MALLORCA_AUTH_MODE="oauth-m2m", MALLORCA_CATALOG=CATALOG, BOOKING_CATALOG=CATALOG,
        REVENUE_SQL_WAREHOUSE_ID=os.environ["REVENUE_SQL_WAREHOUSE_ID"],
        BACKEND_SQL_HTTP_PATH=os.environ["BACKEND_SQL_HTTP_PATH"],
        REVENUE_MODEL_SERVICE=CATALOG + ".ai.revenue_llm", ATENCION_MODEL_SERVICE=CATALOG + ".ai.atencion_llm",
        MCP_SERVICE_NAME=CATALOG + ".ai.condiciones_mcp", DEMO_BOOKING_ID="900020001")
    SECRETS.write_text(json.dumps(runtime, indent=2) + "\n", encoding="utf-8")
    backend = {k: v for k, v in runtime.items() if k.startswith("BACKEND_DB_") or k in (
        "BACKEND_SQL_HTTP_PATH", "BOOKING_CATALOG", "MALLORCA_AUTH_MODE")}
    (SECRETS.parent / "mcp-backend.json").write_text(json.dumps(backend, indent=2) + "\n", encoding="utf-8")


def models(w, model, update_routing=False):
    for name in ("revenue_llm", "atencion_llm"):
        desired = c.ModelService(comment="Mallorca synthetic demo",
            config=c.ModelServiceConfig(routing=c.ModelServiceConfigRoutingConfig(destinations=[
                c.ModelServiceConfigDestinationConfig(name="primary",
                    destination_type=c.ModelServiceConfigDestinationConfigDestinationType.DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL,
                    pay_per_token_config=c.ModelServiceConfigPayPerTokenConfig(model=model), traffic_percentage=100)])))
        try:
            service = w.ai_gateway.get_model_service("model-services/" + CATALOG + ".ai." + name)
            if update_routing:
                before = service.as_dict()
                service = w.ai_gateway.update_model_service(service.name, desired,
                    c.FieldMask(["config.routing.destinations"]), etag=service.etag)
                evidence = ROOT / "runs" / "model-routing-migration"
                evidence.mkdir(parents=True, exist_ok=True)
                with (evidence / (name + "-" + uuid.uuid4().hex + ".json")).open("x", encoding="utf-8") as handle:
                    json.dump({"before": before, "after": service.as_dict()}, handle, indent=2)
        except NotFound:
            service = w.ai_gateway.create_model_service(parent="schemas/" + CATALOG + ".ai",
                model_service_id=name, model_service=desired)
        print(json.dumps({"model_service": service.name}))


def grants(w):
    runtime = json.loads(SECRETS.read_text())
    for role, prefix, views in (("revenue", "REVENUE", ("booking_weekly", "performance_daily")),
                                ("atencion", "AGENT", ()), ("mcp", "BACKEND", ("booking_conditions",))):
        principal = runtime[prefix + "_DB_CLIENT_ID"]
        for view in views:
            w.grants.update("table", CATALOG + ".demo_public." + view,
                changes=[c.PermissionsChange(principal=principal, add=[c.Privilege.SELECT])])
        if role != "mcp":
            w.grants.update("model_service", CATALOG + ".ai." + role + "_llm",
                changes=[c.PermissionsChange(principal=principal, add=[c.Privilege.EXECUTE])])
        print(json.dumps({"role": role, "grants_applied": True}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("bootstrap", "submit", "status", "identities", "models", "grants"))
    parser.add_argument("--model", default="models/system.ai.llama-4-maverick")
    parser.add_argument("--update-routing", action="store_true", help="Explicitly change only demo ModelService destinations")
    parser.add_argument("--start", type=int, choices=(0, 1, 2), default=0,
                        help="Explicitly resume from a later notebook after inspecting earlier output")
    args = parser.parse_args()
    w = client()
    if args.action == "bootstrap":
        bootstrap(w)
    elif args.action == "submit":
        submit(w, args.start)
    elif args.action == "status":
        status(w)
    elif args.action == "identities":
        identities(w)
    elif args.action == "models":
        models(w, args.model, args.update_routing)
    else:
        grants(w)


if __name__ == "__main__":
    main()
