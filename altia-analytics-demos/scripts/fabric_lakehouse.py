"""Read-only Snowflake export and additive Fabric demo provisioning.

Commands: plan (default), export, apply, verify. No source DDL or deletes.
"""
import argparse
from datetime import date, timedelta
from decimal import Decimal
import hashlib
import io
import json
from pathlib import Path
import sys
import time
from urllib.parse import unquote, urlparse
from uuid import UUID

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from liquidity_demo.config import settings, DemoError
from liquidity_demo.providers import connect, query, extract
from liquidity_demo.snapshot import read_snapshot, make_snapshot, compare

WORKSPACE = "941649cd-f9e1-42a0-ad93-a710affe5c8b"
NAME = "lh_liquidity_demo"
OUT = ROOT / "artifacts" / "lakehouse"
SOURCES = {
    "dim_business_unit": ("BUSINESS_UNIT_REFERENCE", "business_unit_id"),
    "dim_counterparty": ("COUNTERPARTY_DATA", "counterparty_id"),
    "dim_asset_classification": ("ASSET_CLASSIFICATIONS", "security_type"),
    "fact_positions": ("POSITIONS", "position_id"),
    "fact_cash_inflows": ("CASH_INFLOWS", "inflow_id"),
    "fact_cash_outflows": ("CASH_OUTFLOWS", "outflow_id"),
}
RELATIONS = [
    ("fact_positions", "business_unit_id", "dim_business_unit", "business_unit_id"),
    ("fact_positions", "security_type", "dim_security_type", "security_type"),
    ("fact_cash_inflows", "business_unit_id", "dim_business_unit", "business_unit_id"),
    ("fact_cash_inflows", "counterparty_id", "dim_counterparty", "counterparty_id"),
    ("fact_cash_outflows", "business_unit_id", "dim_business_unit", "business_unit_id"),
    ("fact_cash_outflows", "counterparty_id", "dim_counterparty", "counterparty_id"),
]


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


def arrow_type(col):
    import pyarrow as pa
    kind = col["data_type"]
    if kind == "NUMBER":
        return pa.decimal128(col["numeric_precision"], col["numeric_scale"])
    if kind == "DATE":
        return pa.date32()
    if kind == "BOOLEAN":
        return pa.bool_()
    if kind in ("TEXT", "TIMESTAMP_NTZ"):
        return pa.string()
    raise DemoError("Unsupported source type: " + kind)


def export():
    import pyarrow as pa
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    if (OUT / "manifest.json").exists():
        raise DemoError("Export already exists; reuse the immutable manifest")
    cfg = settings(ROOT)
    conn = connect("snowflake", cfg)
    tables, evidence = {}, []
    try:
        # One fixed UTC instant across RAW tables, independent of LCR model time.
        raw, _ = query(conn, "SELECT TO_VARCHAR(CONVERT_TIMEZONE('UTC', CURRENT_TIMESTAMP())::TIMESTAMP_NTZ, 'YYYY-MM-DD\"T\"HH24:MI:SS.FF9') AS CAPTURED")
        captured = raw[0]["captured"]
        ingestion_run = "raw_" + hashlib.sha256(captured.encode()).hexdigest()[:24]
        for target, (source, key) in SOURCES.items():
            cols, _ = query(conn, "SELECT COLUMN_NAME,DATA_TYPE,NUMERIC_PRECISION,NUMERIC_SCALE FROM LIQUIDITY_RISK_DB.INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='RAW' AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION", (source,))
            fields, selects = [], []
            for col in cols:
                name = col["column_name"]
                fields.append(pa.field(name.lower(), arrow_type(col)))
                selects.append(f"TO_VARCHAR({name}, 'YYYY-MM-DD\"T\"HH24:MI:SS.FF9') AS {name}" if col["data_type"] == "TIMESTAMP_NTZ" else name)
            sql = f"SELECT {', '.join(selects)} FROM LIQUIDITY_RISK_DB.RAW.{source} AT (TIMESTAMP => TO_TIMESTAMP_TZ(%s)) ORDER BY {key}"
            records, qid = query(conn, sql, (captured + "+00:00",))
            table = pa.Table.from_pylist(records, schema=pa.schema(fields))
            if table.num_rows == 0 or table[key].null_count or pc.count_distinct(table[key]).as_py() != table.num_rows:
                raise DemoError("Empty table or nonunique primary key: " + target)
            table = table.append_column("ingestion_run_id", pa.array([ingestion_run] * table.num_rows))
            tables[target] = table
            evidence.append({"table": target, "source": "LIQUIDITY_RISK_DB.RAW." + source, "key": key, "rows": table.num_rows, "query_id": qid, "sql": sql, "parameters": [captured + "+00:00"]})
            print(f"Extracted {target}: {table.num_rows}", flush=True)
        classifications = {r["security_type"]: r for r in tables["dim_asset_classification"].to_pylist()}
        security_types = sorted(pc.unique(tables["fact_positions"]["security_type"]).to_pylist())
        security_rows = []
        for security in security_types:
            classification = classifications.get(security, {})
            security_rows.append({"security_type": security, "has_source_classification": bool(classification), "hqla_level": classification.get("hqla_level"), "haircut_percent": classification.get("haircut_percent"), "description": classification.get("description"), "ingestion_run_id": ingestion_run})
        tables["dim_security_type"] = pa.Table.from_pylist(security_rows, schema=pa.schema([("security_type", pa.string()), ("has_source_classification", pa.bool_()), ("hqla_level", pa.string()), ("haircut_percent", pa.decimal128(5,2)), ("description", pa.string()), ("ingestion_run_id", pa.string())]))
        evidence.append({"table": "dim_security_type", "source": "Distinct RAW.POSITIONS.SECURITY_TYPE left joined to RAW.ASSET_CLASSIFICATIONS", "key": "security_type", "rows": len(security_rows), "unclassified_types": [r["security_type"] for r in security_rows if not r["has_source_classification"]], "unclassified_positions": pc.sum(pc.invert(pc.is_in(tables["fact_positions"]["security_type"], value_set=tables["dim_asset_classification"]["security_type"]))).as_py()})
        checks = []
        for fact, fk, dim, pk in RELATIONS:
            vals = tables[fact][fk]
            orphans = pc.sum(pc.invert(pc.is_in(vals, value_set=tables[dim][pk]))).as_py()
            check = {"fact": fact, "column": fk, "dimension": dim, "orphans": orphans, "nulls": vals.null_count}
            checks.append(check)
            if orphans or vals.null_count:
                raise DemoError("Unmatched relationship: " + json.dumps(check))
        dates = []
        for name in ("fact_positions", "fact_cash_inflows", "fact_cash_outflows"):
            for col in ("position_date", "maturity_date"):
                dates.extend(x for x in pc.unique(tables[name][col]).to_pylist() if x is not None)
        start, end = min(dates), max(dates)
        calendar = []
        while start <= end:
            calendar.append({"date": start, "year": start.year, "month": start.month, "day": start.day, "year_month": start.strftime("%Y-%m"), "ingestion_run_id": ingestion_run})
            start += timedelta(days=1)
        tables["dim_date"] = pa.Table.from_pylist(calendar, schema=pa.schema([("date", pa.date32()), ("year", pa.int32()), ("month", pa.int32()), ("day", pa.int32()), ("year_month", pa.string()), ("ingestion_run_id", pa.string())]))
        evidence.append({"table": "dim_date", "source": "Calendar derived from RAW position_date and maturity_date bounds", "key": "date", "rows": len(calendar)})
        manifest, expected = read_snapshot(ROOT / "data/snapshots/webinar")
        raw, qid = extract(conn, cfg, manifest["horizon"], manifest["source_timestamp"])
        _, actual = make_snapshot(raw, manifest["horizon"], manifest["source_table"], qid)
        compare(manifest, expected, actual)
        records = [{**r, **{k: Decimal(r[k]) for k in ("hqla", "total_net_cash_outflows", "lcr")}} for r in actual]
        schema = pa.schema([("run_id", pa.string()), ("day_number", pa.int32()), ("hqla", pa.decimal128(38,10)), ("total_net_cash_outflows", pa.decimal128(38,2)), ("lcr", pa.decimal128(38,12)), ("source_timestamp", pa.string()), ("data_classification", pa.string())])
        tables["fact_lcr_snapshot"] = pa.Table.from_pylist(records, schema=schema)
        evidence.append({"table": "fact_lcr_snapshot", "source": manifest["source_table"], "key": "day_number", "rows": len(records), "query_id": qid, "source_timestamp": manifest["source_timestamp"], "run_id": manifest["run_id"], "note": "Global forecast; not attributable to RAW dimensions or calendar dates"})
        OUT.mkdir(parents=True, exist_ok=True)
        for item in evidence:
            path = OUT / (item["table"] + ".parquet")
            if path.exists():
                raise DemoError("Refusing to overwrite export " + path.name)
            pq.write_table(tables[item["table"]], path, compression="snappy", version="1.0")
            item["parquet_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            item["schema"] = str(tables[item["table"]].schema)
        save(OUT / "manifest.json", {"origin": "snowflake", "workspace_id": WORKSPACE, "lakehouse": NAME, "captured_at_utc": captured, "ingestion_run_id": ingestion_run, "classification": "synthetic-demo", "tables": evidence, "relationships": checks, "lcr_manifest": manifest})
    finally:
        conn.close()


class Fabric:
    def __init__(self):
        from azure.identity import AzureCliCredential
        from azure.storage.filedatalake import DataLakeServiceClient
        self.credential = AzureCliCredential(tenant_id=settings(ROOT).get("FABRIC_TENANT_ID") or None)
        self.fs = DataLakeServiceClient("https://onelake.dfs.fabric.microsoft.com", credential=self.credential).get_file_system_client(WORKSPACE)

    def request(self, method, path, body=None):
        import requests
        url = path if path.startswith("https://") else "https://api.fabric.microsoft.com/v1/" + path
        if not url.startswith("https://api.fabric.microsoft.com/v1/"):
            raise DemoError("Unexpected API URL")
        token = self.credential.get_token("https://api.fabric.microsoft.com/.default").token
        r = requests.request(method, url, headers={"Authorization": "Bearer " + token}, json=body, timeout=120)
        if not r.ok:
            raise DemoError(f"Fabric {method}: HTTP {r.status_code}, {r.json().get('errorCode', 'unknown')}")
        return r

    def list_items(self):
        path = f"workspaces/{WORKSPACE}/items"
        items = []
        while path:
            data = self.request("GET", path).json()
            items.extend(data["value"])
            path = data.get("continuationUri")
        return items

    def poll(self, url):
        # Fabric may return a regional Location; poll the public API by ID.
        operation_id = str(UUID(urlparse(url).path.rstrip("/").split("/")[-1]))
        url = "https://api.fabric.microsoft.com/v1/operations/" + operation_id
        for _ in range(90):
            r = self.request("GET", url)
            status = r.json()["status"]
            if status == "Succeeded":
                return
            if status in ("Failed", "Cancelled"):
                raise DemoError("Fabric operation " + status + ": " + r.json().get("error", {}).get("errorCode", "unknown"))
            print("Fabric operation: " + status, flush=True)
            time.sleep(min(30, max(1, int(r.headers.get("Retry-After", 10)))))
        raise DemoError("Operation still pending; resume using recorded operation URL")

    def read_delta(self, lake, table):
        import pyarrow as pa
        import pyarrow.parquet as pq
        root = f"{lake}/Tables/{table}"
        paths = list(self.fs.get_paths(path=root + "/_delta_log"))
        if any("checkpoint" in p.name for p in paths):
            raise DemoError("Checkpoint detected; this one-time demo verifier expects JSON logs")
        active = set()
        logs = sorted(p.name for p in paths if p.name.endswith(".json"))
        if not logs:
            raise DemoError("No Delta transaction log")
        for path in logs:
            data = self.fs.get_file_client(path).download_file().readall().decode()
            for line in data.splitlines():
                action = json.loads(line)
                if "add" in action:
                    active.add(action["add"]["path"])
                if "remove" in action:
                    active.discard(action["remove"]["path"])
        parts = []
        for path in sorted(active):
            if path.startswith(("/", "http")) or ".." in path.split("/"):
                raise DemoError("Unexpected Delta data path")
            payload = self.fs.get_file_client(root + "/" + unquote(path)).download_file().readall()
            parts.append(pq.read_table(io.BytesIO(payload)))
        return pa.concat_tables(parts)


def check_table(api, lake, item):
    import pyarrow.parquet as pq
    expected = pq.read_table(OUT / (item["table"] + ".parquet")).sort_by(item["key"])
    actual = api.read_delta(lake, item["table"]).select(expected.column_names).sort_by(item["key"])
    if not expected.equals(actual):
        raise DemoError("Exact row/type reconciliation failed: " + item["table"])
    return {"table": item["table"], "rows": actual.num_rows, "matches": True}


def provision(verify_only=False):
    manifest = json.loads((OUT / "manifest.json").read_text())
    if manifest["origin"] != "snowflake":
        raise DemoError("Only Snowflake source exports are allowed")
    for item in manifest["tables"]:
        if hashlib.sha256((OUT / (item["table"] + ".parquet")).read_bytes()).hexdigest() != item["parquet_sha256"]:
            raise DemoError("Export hash mismatch")
    api = Fabric()
    state_path = OUT / "deployment.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {"operations": {}}
    if state.get("create_operation"):
        api.poll(state["create_operation"])
    matches = [i for i in api.list_items() if i["displayName"] == NAME and i["type"] == "Lakehouse"]
    if not matches:
        if verify_only:
            raise DemoError("Lakehouse does not exist")
        r = api.request("POST", f"workspaces/{WORKSPACE}/lakehouses", {"displayName": NAME, "description": "Snowflake liquidity demo: positions, cash flows, dimensions and fixed LCR. Synthetic source data; no regulatory certification."})
        if r.status_code == 202:
            state["create_operation"] = r.headers["Location"]
            save(state_path, state)
            api.poll(state["create_operation"])
        matches = [i for i in api.list_items() if i["displayName"] == NAME and i["type"] == "Lakehouse"]
    if len(matches) != 1 or matches[0]["type"] != "Lakehouse":
        raise DemoError("Ambiguous lakehouse target")
    lake = matches[0]["id"]
    state["lakehouse_id"] = lake
    state["url"] = f"https://app.fabric.microsoft.com/groups/{WORKSPACE}/lakehouses/{lake}"
    save(state_path, state)
    details = api.request("GET", f"workspaces/{WORKSPACE}/lakehouses/{lake}").json()
    if details.get("properties", {}).get("defaultSchema"):
        raise DemoError("This loader expects a lakehouse without schemas")
    state["properties"] = details.get("properties", {})
    save(state_path, state)
    results = []
    for item in manifest["tables"]:
        table = item["table"]
        exists = api.fs.get_directory_client(f"{lake}/Tables/{table}/_delta_log").exists()
        if not exists and table in state["operations"]:
            api.poll(state["operations"][table])
            exists = api.fs.get_directory_client(f"{lake}/Tables/{table}/_delta_log").exists()
        if not exists:
            if verify_only:
                raise DemoError("Missing table: " + table)
            file_path = f"Files/liquidity/{manifest['ingestion_run_id']}/{table}.parquet"
            client = api.fs.get_file_client(lake + "/" + file_path)
            payload = (OUT / (table + ".parquet")).read_bytes()
            if client.exists():
                if client.download_file().readall() != payload:
                    raise DemoError("Existing staged file differs")
            else:
                for parent in (f"{lake}/Files/liquidity", f"{lake}/Files/liquidity/{manifest['ingestion_run_id']}"):
                    directory = api.fs.get_directory_client(parent)
                    if not directory.exists():
                        directory.create_directory()
                from azure.core import MatchConditions
                # ADLS upload_data(overwrite=False) appends to an existing path.
                # Create only if absent; If-None-Match:* prevents replacement.
                client.upload_data(payload, overwrite=True, match_condition=MatchConditions.IfMissing)
            r = api.request("POST", f"workspaces/{WORKSPACE}/lakehouses/{lake}/tables/{table}/load", {"relativePath": file_path, "pathType": "File", "mode": "Append", "formatOptions": {"format": "Parquet"}})
            state["operations"][table] = r.headers["Location"]
            save(state_path, state)
            api.poll(state["operations"][table])
        result = check_table(api, lake, item)
        results.append(result)
        save(OUT / "reconciliation.json", {"lakehouse_id": lake, "tables": results, "complete": len(results) == len(manifest["tables"])})
        print(json.dumps(result), flush=True)
    print(state["url"], flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["plan", "export", "apply", "verify"], nargs="?", default="plan")
    args = parser.parse_args()
    plan = {"workspace": "ws-mvp-trial", "workspace_id": WORKSPACE, "lakehouse": NAME, "local_output": str(OUT), "tables": list(SOURCES) + ["dim_security_type", "dim_date", "fact_lcr_snapshot"], "source_access": "SELECT only, RAW at one fixed capture timestamp; LCR at existing NTZ(9)", "writes": "New Lakehouse, immutable Parquet files, new Delta tables; no deletes or overwrites"}
    print(json.dumps(plan, indent=2), flush=True)
    if args.command == "export":
        export()
    elif args.command in ("apply", "verify"):
        provision(verify_only=args.command == "verify")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Connector exceptions can contain credentials or sensitive SQL context.
        print(str(exc) if isinstance(exc, DemoError) else type(exc).__name__, file=sys.stderr)
        sys.exit(2)
