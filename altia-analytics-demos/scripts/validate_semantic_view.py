"""Local checks for the demo YAML subset; not a Fabric or DAX compiler."""
import argparse
from datetime import date
from decimal import Decimal, localcontext
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "fabric/semantic-views/Liquidity360Demo"
CAPTURE = ROOT / "artifacts/lakehouse"
RAW_RUN = "raw_b7a46f3d339c781295ba6961"
LCR_RUN = "sf_41c6b6644dc7e9d9dcaf86c6"
LCR_TIME = "2026-11-09T08:11:32.130000000"


def load_definition(folder=VIEW):
    import yaml

    class UniqueLoader(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in result:
                raise ValueError("Duplicate YAML key: " + str(key))
            result[key] = loader.construct_object(value_node, deep=deep)
        return result

    UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    result = {"datasets": [], "relationships": [], "metrics": []}
    descriptions = set()
    paths = sorted(folder.rglob("*.yaml"))
    if not 1 <= len(paths) <= 20 or sum(p.stat().st_size for p in paths) > 16 * 1024 * 1024:
        raise ValueError("Invalid YAML file count or size")
    allowed = {
        "datasets": {"name", "source", "description"},
        "relationships": {"name", "from", "to", "from_columns", "to_columns"},
        "metrics": {"name", "description", "expression"},
    }
    required = {
        "datasets": {"name", "source"},
        "relationships": allowed["relationships"],
        "metrics": {"name", "expression"},
    }
    for path in paths:
        document = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueLoader)
        if not isinstance(document, dict) or document.get("version") != "0.2.0.dev0" or not document.get("name"):
            raise ValueError("Invalid YAML version/name: " + path.name)
        if set(document) - {"version", "name", "description", *result}:
            raise ValueError("Unsupported root property")
        if "description" in document:
            descriptions.add(document["description"])
        for kind in result:
            if kind not in document:
                continue
            objects = document[kind]
            if not isinstance(objects, list) or not objects:
                raise ValueError("Expected nonempty array: " + kind)
            for obj in objects:
                if not required[kind] <= set(obj) or set(obj) - allowed[kind]:
                    raise ValueError("Invalid properties: " + kind)
                if not isinstance(obj["name"], str) or not obj["name"].strip():
                    raise ValueError("Invalid object name")
            result[kind].extend(objects)
    if len(descriptions) > 1:
        raise ValueError("Conflicting model descriptions")
    for kind, objects in result.items():
        names = [obj["name"].casefold() for obj in objects]
        if len(names) != len(set(names)):
            raise ValueError("Duplicate names: " + kind)
    datasets = {t["name"]: t for t in result["datasets"]}
    # This demo targets lh_liquidity_demo, which does not use lakehouse schemas.
    # SQL endpoint dbo names must not be copied into Semantic View sources.
    for dataset in datasets.values():
        source = dataset["source"]
        if not isinstance(source, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", source):
            raise ValueError("This lakehouse requires unqualified table sources: " + str(source))
    measures = {m["name"] for m in result["metrics"]}
    if {n.casefold() for n in datasets} & {n.casefold() for n in measures}:
        raise ValueError("Measure/table name collision")
    for rel in result["relationships"]:
        if rel["from"] not in datasets or rel["to"] not in datasets:
            raise ValueError("Unknown relationship table")
        if len(rel["from_columns"]) != 1 or len(rel["to_columns"]) != 1:
            raise ValueError("Only single-column relationships supported")
    dependencies = {}
    for metric in result["metrics"]:
        expression = metric["expression"]
        if set(expression) != {"dialects"} or len(expression["dialects"]) != 1:
            raise ValueError("Expected one DAX dialect")
        dialect = expression["dialects"][0]
        if set(dialect) != {"dialect", "expression"} or dialect["dialect"] != "DAX" or not dialect["expression"].strip():
            raise ValueError("Invalid DAX dialect")
        dax = dialect["expression"]
        referenced_tables = set(re.findall(r"'([^']+)'", dax))
        if not referenced_tables <= datasets.keys():
            raise ValueError("Unknown DAX table")
        without_columns = re.sub(r"'[^']+'\[[^\]]+\]", "", dax)
        refs = set(re.findall(r"\[([^\]]+)\]", without_columns))
        if not refs <= measures:
            raise ValueError("Unknown DAX measure")
        dependencies[metric["name"]] = refs
    def visit(name, stack):
        if name in stack:
            raise ValueError("Cyclic measure dependencies")
        for dependency in dependencies[name]:
            visit(dependency, stack | {name})
    for name in measures:
        visit(name, set())
    return result


def inspect_data(definition):
    import pyarrow.parquet as pq
    import pyarrow.compute as pc
    manifest = json.loads((CAPTURE / "manifest.json").read_text())
    if manifest["origin"] != "snowflake" or manifest["ingestion_run_id"] != RAW_RUN:
        raise ValueError("Unexpected source capture")
    entries = {t["table"]: t for t in manifest["tables"]}
    tables = {}
    for dataset in definition["datasets"]:
        source = dataset["source"]
        if source not in entries:
            raise ValueError("Unknown source table")
        item = entries[source]
        path = CAPTURE / (item["table"] + ".parquet")
        if hashlib.sha256(path.read_bytes()).hexdigest() != item["parquet_sha256"]:
            raise ValueError("Source hash mismatch")
        tables[dataset["name"]] = pq.read_table(path)
    relationship_checks = []
    edges = {}
    for rel in definition["relationships"]:
        many, one = tables[rel["from"]], tables[rel["to"]]
        fk, pk = rel["from_columns"][0], rel["to_columns"][0]
        if many[fk].type != one[pk].type:
            raise ValueError("Relationship type mismatch")
        if one[pk].null_count or pc.count_distinct(one[pk]).as_py() != one.num_rows:
            raise ValueError("Nonunique dimension key")
        orphans = pc.sum(pc.invert(pc.is_in(many[fk], value_set=one[pk]))).as_py()
        if orphans or many[fk].null_count:
            raise ValueError("Orphan/null relationship key")
        edges.setdefault(rel["to"], []).append(rel["from"])
        relationship_checks.append({"relationship": rel["name"], "orphans": orphans, "dimension_rows": one.num_rows})
    for start in tables:
        seen = set()
        def walk(node, stack):
            if node in stack or node in seen:
                raise ValueError("Cycle or ambiguous directed filter path")
            seen.add(node)
            for child in edges.get(node, []):
                walk(child, stack | {node})
        walk(start, set())
    for metric in definition["metrics"]:
        dax = metric["expression"]["dialects"][0]["expression"]
        for table, column in re.findall(r"'([^']+)'\[([^\]]+)\]", dax):
            if column not in tables[table].column_names:
                raise ValueError("Unknown DAX column: " + column)
    lcr = tables["LCR global"].to_pylist()
    if {r["run_id"] for r in lcr} != {LCR_RUN} or {r["source_timestamp"] for r in lcr} != {LCR_TIME}:
        raise ValueError("Unexpected LCR run/timestamp")
    for name in tables.keys() - {"LCR global"}:
        if set(pc.unique(tables[name]["ingestion_run_id"]).to_pylist()) != {RAW_RUN}:
            raise ValueError("Mixed RAW runs")
    return tables, relationship_checks


def expected_values(tables):
    import pyarrow.compute as pc
    observation = date(2026, 11, 9)
    classified = {r["security_type"] for r in tables["Activo"].to_pylist() if r["has_source_classification"]}
    cases = []
    for unit in (None, "US_TREASURY"):
        facts = {}
        for name in ("Posiciones", "Entradas", "Salidas"):
            table = tables[name]
            mask = pc.equal(table["position_date"], observation)
            if unit:
                mask = pc.and_(mask, pc.equal(table["business_unit_id"], unit))
            facts[name] = table.filter(mask).to_pylist()
        def amount(name, column):
            values = [r[column] for r in facts[name]]
            return sum(values, Decimal(0)) if values else None
        def difference(a, b):
            return a - b if a is not None and b is not None else None
        n = len(facts["Posiciones"])
        unclassified = sum(r["security_type"] not in classified for r in facts["Posiciones"])
        inflow, outflow = amount("Entradas", "inflow_amount_usd"), amount("Salidas", "outflow_amount_usd")
        missing_in = sum(r['maturity_date'] is None for r in facts['Entradas'])
        missing_out = sum(r['maturity_date'] is None for r in facts['Salidas'])
        flows = len(facts['Entradas']) + len(facts['Salidas'])
        cases.append({"case": "fecha_global" if unit is None else "fecha_us_treasury", "date": observation.isoformat(), "unit": unit, "missing_maturity": {name: sum(r['maturity_date'] is None for r in facts[name]) for name in ('Entradas', 'Salidas')}, "metrics": {
            "# Posiciones": n or None,
            "Valor de posiciones (USD)": amount("Posiciones", "position_value_usd"),
            "# Posiciones sin clasificacion": unclassified or None,
            "Cobertura de clasificacion (pct)": Decimal(100) * (n - unclassified) / n if n else None,
            "Entradas observadas (USD)": inflow, "Salidas observadas (USD)": outflow,
            "Saldo contractual observado (USD)": difference(inflow, outflow),
            "# Entradas sin vencimiento": missing_in or None,
            "# Salidas sin vencimiento": missing_out or None,
            "Cobertura de vencimientos (pct)": Decimal(100) * (flows - missing_in - missing_out) / flows if flows else None}})
    rows = tables["LCR global"].to_pylist()
    cases.append({"case": "lcr_global", "metrics": {"LCR del dia (ratio)": None, "LCR minimo seleccionado (ratio)": min(r["lcr"] for r in rows), "# Dias LCR": len(rows)}})
    first = next(r for r in rows if r["day_number"] == 1)
    cases.append({"case": "lcr_dia_1", "metrics": {"LCR del dia (ratio)": first["lcr"], "LCR minimo seleccionado (ratio)": first["lcr"], "# Dias LCR": 1}})
    return {"basis": "Independent Decimal calculations over hash-verified Snowflake exports; not DAX execution", "raw_run": RAW_RUN, "lcr_run": LCR_RUN, "money_tolerance": "0.0000", "ratio_absolute_tolerance": "0.0000000001", "cases": cases}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["plan", "validate"], default="plan", nargs="?")
    args = parser.parse_args()
    plan = {"local_definition": str(VIEW), "intended_lakehouse": "ws-mvp-trial/lh_liquidity_demo", "intended_onelake_folder": "Context/Semantic Views/Liquidity360Demo", "cloud_writes": False, "validation_output": "artifacts/semantic-view-validation.json", "baseline_output": "fabric/semantic-views/acceptance/expected.json"}
    print(json.dumps(plan, indent=2))
    if args.command == "plan":
        return
    definition = load_definition()
    tables, checks = inspect_data(definition)
    with localcontext() as ctx:
        ctx.prec = 80
        baseline = expected_values(tables)
    path = ROOT / plan["baseline_output"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(baseline, indent=2, default=str), encoding="utf-8")
    result = {"status": "passed", "datasets": len(tables), "relationships": checks, "metrics": len(definition["metrics"]), "dax_execution": "not_run", "fabric_publish": "not_run", "scope": "YAML supported subset, references, dependency graph, source hashes, keys, relationships and independent Decimal baselines"}
    (ROOT / plan["validation_output"]).write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
