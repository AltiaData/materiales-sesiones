import argparse
import importlib.util
import json
import sys
from pathlib import Path
from .config import DemoError, settings, source_table
from .snapshot import make_snapshot, write_snapshot, read_snapshot, compare
from . import providers, powerbi


def main(argv=None):
    p=argparse.ArgumentParser(description="ALTIA: una ejecución de Snowflake, tres entornos")
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    commands=p.add_subparsers(dest="command",required=True)
    d=commands.add_parser("doctor");d.add_argument("--provider",choices=["snowflake","fabric","databricks"],required=True);d.add_argument("--connect",action="store_true");d.add_argument("--login",action="store_true")
    e=commands.add_parser("extract");e.add_argument("--output",type=Path,required=True);e.add_argument("--timestamp",default="latest");e.add_argument("--horizon",type=int);e.add_argument("--login",action="store_true")
    v=commands.add_parser("validate");v.add_argument("--snapshot",type=Path,required=True)
    s=commands.add_parser("sync");s.add_argument("--snapshot",type=Path,required=True);s.add_argument("--target",choices=["fabric","databricks"],required=True);s.add_argument("--apply",action="store_true")
    v=commands.add_parser("verify");v.add_argument("--snapshot",type=Path,required=True);v.add_argument("--targets",default="snowflake,fabric,databricks");v.add_argument("--login",action="store_true");v.add_argument("--output",type=Path,default=Path("artifacts/reconciliation.json"))
    b=commands.add_parser("powerbi-config");b.add_argument("--snapshot",type=Path,required=True);b.add_argument("--output",type=Path,default=Path("artifacts/powerbi"))
    args=p.parse_args(argv)
    try:
        result=run(args)
        print(json.dumps(result,indent=2,ensure_ascii=True));return 0
    except (DemoError,FileNotFoundError,ImportError) as exc:
        print(f"Error: {exc}",file=sys.stderr);return 2
    except Exception as exc:
        # Drivers may echo passwords, tokens, SQL or connection strings. Do not print them.
        print(f"Operación fallida ({type(exc).__name__}). Revisa autenticación, permisos y configuración; no se muestran secretos ni el mensaje del driver.",file=sys.stderr);return 3


def run(a):
    config=lambda:settings(a.root)
    if a.command=="doctor":
        modules={"snowflake":["snowflake.connector"],"fabric":["pyodbc","azure.identity"],"databricks":["databricks.sql","databricks.sdk"]}[a.provider]
        available={}
        for m in modules:
            try:available[m]=importlib.util.find_spec(m) is not None
            except ModuleNotFoundError:available[m]=False
        cfg=config()
        result={"provider":a.provider,"config_file":str(a.root.resolve()/".env"),"modules":available,"configured_keys":sorted(k for k,v in cfg.items() if v and k.startswith(("DEMO_",a.provider.upper()+"_"))),"connected":False}
        if a.connect:
            conn=providers.connect(a.provider,cfg,a.login)
            try:providers.query(conn,"SELECT 1 AS connectivity");result["connected"]=True
            finally:conn.close()
        return result
    if a.command=="extract":
        cfg=config();horizon=a.horizon if a.horizon is not None else int(cfg.get("DEMO_HORIZON",30))
        if not 1<=horizon<=150:raise DemoError("Horizonte fuera de 1..150")
        conn=providers.connect("snowflake",cfg,a.login)
        try:rows,qid=providers.extract(conn,cfg,horizon,a.timestamp)
        finally:conn.close()
        manifest,rows=make_snapshot(rows,horizon,source_table(cfg),qid)
        write_snapshot(a.output,manifest,rows)
        return manifest
    manifest,rows=read_snapshot(a.snapshot)
    if a.command=="validate":return {"valid":True,**manifest}
    if a.command=="powerbi-config":return powerbi.materialize(a.root,config(),manifest,rows,a.output)
    if manifest["origin"]!="snowflake":raise DemoError("Fixture de test: no se conecta a entornos")
    if a.command=="sync":
        cfg=config()
        if not a.apply:return {"mode":"plan","target":a.target,"ddl":providers.ddl(a.target,cfg),"rows":len(rows),"writes":False}
        conn=providers.connect(a.target,cfg)
        try:return providers.sync(conn,a.target,cfg,manifest,rows)
        finally:conn.close()
    results=[]
    targets=a.targets.split(",")
    if not targets or any(t not in ("snowflake","fabric","databricks") for t in targets):raise DemoError("Destinos inválidos")
    for target in targets:
        cfg=config();conn=providers.connect(target,cfg,a.login and target=="snowflake")
        try:
            if target=="snowflake":
                if source_table(cfg)!=manifest["source_table"]:raise DemoError("Origen Snowflake distinto al del manifiesto")
                observed,_=providers.extract(conn,cfg,manifest["horizon"],manifest["source_timestamp"])
                observed=[{**r,"run_id":manifest["run_id"],"data_classification":"synthetic-demo"} for r in observed]
            else:observed=providers.read_replica(conn,target,cfg,manifest["run_id"])
            results.append({"provider":target,**compare(manifest,rows,observed)})
        finally:conn.close()
    result={"all_match":True,"run_id":manifest["run_id"],"results":results}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2),encoding="utf-8")
    return result


if __name__=="__main__":sys.exit(main())
