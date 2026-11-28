import getpass
import re
import struct
from decimal import Decimal
from .config import DemoError, identifier, required, source_table
from .snapshot import COLUMNS, SCALES, TS, compare


def connect(provider, cfg, login=False):
    if provider == "snowflake":
        import snowflake.connector
        if cfg.get("SNOWFLAKE_CONNECTION_NAME"):
            if login:
                raise DemoError("--login es para conexión directa; el perfil nombrado ya define autenticación")
            return snowflake.connector.connect(connection_name=cfg["SNOWFLAKE_CONNECTION_NAME"])
        options = {"account": required(cfg, "SNOWFLAKE_ACCOUNT"), "user": required(cfg, "SNOWFLAKE_USER"),
                   "authenticator": cfg.get("SNOWFLAKE_AUTHENTICATOR", "externalbrowser"), "login_timeout": 90}
        for key in ("ROLE", "WAREHOUSE", "PASSWORD", "TOKEN", "PRIVATE_KEY_FILE", "PRIVATE_KEY_FILE_PWD"):
            if cfg.get("SNOWFLAKE_"+key):options[key.lower()] = cfg["SNOWFLAKE_"+key]
        if login:
            options["authenticator"] = "snowflake"
            options["password"] = getpass.getpass("Contraseña Snowflake (solo memoria): ")
            code = getpass.getpass("Código MFA (vacío si usas notificación): ")
            if code: options["passcode"] = code
        return snowflake.connector.connect(**options)
    if provider == "fabric":
        import pyodbc
        from azure.identity import AzureCliCredential, InteractiveBrowserCredential, ClientSecretCredential
        mode = cfg.get("FABRIC_AUTH_MODE", "cli")
        tenant = cfg.get("FABRIC_TENANT_ID")
        if mode == "cli":
            credential = AzureCliCredential(tenant_id=tenant or None)
        elif mode == "interactive":
            credential = InteractiveBrowserCredential(**({"tenant_id": tenant} if tenant else {}))
        elif mode == "service_principal":
            credential = ClientSecretCredential(required(cfg,"FABRIC_TENANT_ID"), required(cfg,"FABRIC_CLIENT_ID"), required(cfg,"FABRIC_CLIENT_SECRET"))
        else:raise DemoError("FABRIC_AUTH_MODE debe ser cli, interactive o service_principal")
        try:token = credential.get_token("https://database.windows.net/.default").token.encode("utf-16-le")
        finally:credential.close()
        def odbc(v):return "{" + v.replace("}", "}}") + "}"
        server = required(cfg, "FABRIC_SQL_SERVER")
        if not re.fullmatch(r"[a-zA-Z0-9.-]+", server):raise DemoError("Servidor SQL inválido")
        conn = ("DRIVER="+odbc(cfg.get("FABRIC_ODBC_DRIVER","ODBC Driver 18 for SQL Server"))+
                ";SERVER="+server+";DATABASE="+odbc(required(cfg,"FABRIC_SQL_DATABASE"))+
                ";Encrypt=yes;TrustServerCertificate=no;")
        return pyodbc.connect(conn, attrs_before={1256: struct.pack("<I",len(token))+token}, autocommit=False, timeout=30)
    if provider == "databricks":
        from databricks import sql
        host = required(cfg,"DATABRICKS_SERVER_HOSTNAME")
        if not re.fullmatch(r"[a-zA-Z0-9.-]+",host):raise DemoError("Host Databricks inválido; no incluir https://")
        options = {"server_hostname":host,"http_path":required(cfg,"DATABRICKS_HTTP_PATH"),"use_cloud_fetch":False}
        mode = cfg.get("DATABRICKS_AUTH_MODE","oauth")
        if mode == "oauth":options["auth_type"]="databricks-oauth"
        elif mode == "pat":options["access_token"]=required(cfg,"DATABRICKS_TOKEN")
        elif mode == "m2m":
            from databricks.sdk.core import Config, oauth_service_principal
            config = Config(host="https://"+host, client_id=required(cfg,"DATABRICKS_CLIENT_ID"),client_secret=required(cfg,"DATABRICKS_CLIENT_SECRET"))
            options["credentials_provider"] = lambda: oauth_service_principal(config)
        else:raise DemoError("DATABRICKS_AUTH_MODE debe ser oauth, pat o m2m")
        return sql.connect(**options)
    raise DemoError("Proveedor desconocido")


def query(conn, sql, params=()):
    cursor = conn.cursor()
    try:
        cursor.execute(sql, params)
        if cursor.description is None:
            return [], getattr(cursor,"sfqid",None)
        names = [d[0].lower() for d in cursor.description] if cursor.description else []
        rows = [dict(zip(names,row)) for row in cursor.fetchall()] if names else []
        return rows, getattr(cursor,"sfqid",None)
    finally:cursor.close()


def extract(conn, cfg, horizon, timestamp="latest"):
    table = source_table(cfg)
    if timestamp != "latest" and not TS.fullmatch(timestamp):raise DemoError("Timestamp inválido; usa el del manifiesto")
    condition = f"(SELECT MAX(CREATED_TIMESTAMP) FROM {table})" if timestamp == "latest" else "TO_TIMESTAMP_NTZ(%s)"
    params = (horizon,) if timestamp=="latest" else (timestamp,horizon)
    statement = f'''SELECT DAY_NUMBER, HQLA, TOTAL_NET_CASH_OUTFLOWS, LCR,
        TO_VARCHAR(CREATED_TIMESTAMP, 'YYYY-MM-DD"T"HH24:MI:SS.FF9') AS SOURCE_TIMESTAMP
        FROM {table} WHERE CREATED_TIMESTAMP = {condition}
        AND DAY_NUMBER BETWEEN 1 AND %s ORDER BY DAY_NUMBER'''
    return query(conn, statement, params)


def table_name(provider,cfg):
    if provider=="fabric":keys=[("FABRIC_SQL_SCHEMA","dbo"),("FABRIC_SQL_TABLE","LIQUIDITY_DEMO_SNAPSHOT")]
    elif provider=="databricks":keys=[("DATABRICKS_CATALOG",None),("DATABRICKS_SCHEMA",None),("DATABRICKS_TABLE","liquidity_demo_snapshot")]
    else:raise DemoError("Snowflake es origen de solo lectura; no es destino de sync")
    return ".".join(identifier(cfg.get(k,default) or required(cfg,k)) for k,default in keys)


def ddl(provider,cfg):
    table = table_name(provider,cfg)
    columns = """run_id VARCHAR(64) NOT NULL, day_number INT NOT NULL,
        hqla DECIMAL(38,10) NOT NULL, total_net_cash_outflows DECIMAL(38,2) NOT NULL,
        lcr DECIMAL(38,12) NOT NULL, source_timestamp VARCHAR(29) NOT NULL,
        data_classification VARCHAR(32) NOT NULL"""
    if provider=="fabric":return f"IF OBJECT_ID(N'{table}', N'U') IS NULL CREATE TABLE {table} ({columns})"
    return f"CREATE TABLE IF NOT EXISTS {table} ({columns}) USING DELTA"


def read_replica(conn,provider,cfg,run):
    return query(conn, f"SELECT {', '.join(COLUMNS)} FROM {table_name(provider,cfg)} WHERE run_id = ? ORDER BY day_number", (run,))[0]


def sync(conn,provider,cfg,manifest,rows):
    if manifest["origin"]!="snowflake":raise DemoError("No se publican fixtures como datos de Snowflake")
    query(conn,ddl(provider,cfg))
    if provider=="fabric":conn.commit()
    existing=read_replica(conn,provider,cfg,manifest["run_id"])
    if existing:
        compare(manifest,rows,existing)
        return {"status":"already_present", "run_id":manifest["run_id"]}
    # One INSERT statement: atomic Delta commit, or one Warehouse transaction.
    # A single operator must load a run; Warehouse keys are not enforced.
    params=[]
    for row in rows:
        params.extend(Decimal(row[k]) if k in SCALES else row[k] for k in COLUMNS)
    marks=", ".join(["("+", ".join("?" for _ in COLUMNS)+")"]*len(rows))
    statement=f"INSERT INTO {table_name(provider,cfg)} ({', '.join(COLUMNS)}) VALUES {marks}"
    try:
        query(conn,statement,params)
        check=compare(manifest,rows,read_replica(conn,provider,cfg,manifest["run_id"]))
        if provider=="fabric":conn.commit()
        return {"status":"loaded", **check}
    except Exception:
        if provider=="fabric":conn.rollback()
        raise
