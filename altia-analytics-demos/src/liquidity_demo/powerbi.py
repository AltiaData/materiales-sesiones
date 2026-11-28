import json
import hashlib
from decimal import Decimal
from pathlib import Path
from .config import DemoError, required, identifier, source_table


def materialize(root, cfg, manifest, rows, output):
    if manifest["origin"]!="snowflake":raise DemoError("Los parámetros de demo deben proceder de Snowflake")
    if source_table(cfg)!=manifest["source_table"]:raise DemoError("La configuración apunta a otro origen")
    target=Decimal(cfg.get("DEMO_TARGET_RATIO","1.20"))
    if not target.is_finite() or target<=0:raise DemoError("Objetivo inválido")
    params={"pServer":required(cfg,"SNOWFLAKE_SERVER"),"pWarehouse":required(cfg,"SNOWFLAKE_WAREHOUSE"),
        "pRole":required(cfg,"SNOWFLAKE_ROLE"),"pDatabase":cfg.get("SNOWFLAKE_DATABASE","LIQUIDITY_RISK_DB"),
        "pSchema":cfg.get("SNOWFLAKE_SOURCE_SCHEMA","PRESENTATION"),"pTable":cfg.get("SNOWFLAKE_SOURCE_TABLE","LCR"),
        "pSourceTimestamp":manifest["source_timestamp"],"pRunId":manifest["run_id"],"pHorizon":manifest["horizon"]}
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    (out/"parameters.json").write_text(json.dumps(params,indent=2),encoding="utf-8")
    template=(root/"powerbi"/"queries"/"Forecast.pq").read_text(encoding="utf-8")
    bindings=[]
    for k,v in params.items():
        if k in ("pDatabase","pSchema","pTable"):identifier(v)
        val=str(v) if isinstance(v,int) else '"'+v.replace('"','""')+'"'
        bindings.append(f"    {k} = {val},")
    (out/"Forecast.configured.pq").write_text(template.replace("let\n","let\n"+"\n".join(bindings)+"\n",1),encoding="utf-8")
    curve="".join(f"{r['day_number']}|{r['lcr']}\n" for r in rows)
    (out/"demo-context.json").write_text(json.dumps({"runId":manifest["run_id"],"sourceTimestamp":manifest["source_timestamp"],"horizon":manifest["horizon"],"sha256":manifest["canonical_sha256"],"lcrSha256":hashlib.sha256(curve.encode("ascii")).hexdigest()},indent=2),encoding="utf-8")
    metrics={"run_id":manifest["run_id"],"rows":len(rows),"minimum_lcr":manifest["minimum_lcr"],
             "day1_lcr":rows[0]["lcr"],"last_day_lcr":rows[-1]["lcr"],"target_ratio":str(target),
             "days_below_target":sum(Decimal(r["lcr"])<target for r in rows),"point_without_day":None,
             "numeric_tolerance":1e-10,"source_timestamp":manifest["source_timestamp"]}
    (out/"expected-metrics.json").write_text(json.dumps(metrics,indent=2),encoding="utf-8")
    return {"output":str(out),"run_id":manifest["run_id"],"contains_credentials":False}
