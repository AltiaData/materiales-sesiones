from pathlib import Path
import re
import nbformat as nbf

base = Path(__file__).resolve().parents[1]
guide = (base / "docs" / "Guia_despliegue_Databricks_Unity_Gateway.md").read_text(encoding="utf-8")
queries = re.findall(r"~~~sql\n(.*?)\n~~~", guide, re.S)
usage = next(q for q in queries if "SELECT event_time, requester, requester_type" in q)
mcp = next(q for q in queries if "mcp_metadata.tool_name" in q)
cost = next(q for q in queries if "usd_precio_lista" in q)
notebook = nbf.v4.new_notebook()
md, py = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell
notebook.cells = [
md("""# 03 · Consultar uso y costes de las demos
Notebook de lectura para el operador. Ejecutarlo después del ensayo con una identidad autorizada sobre system.ai_gateway y system.billing; no usar los principales de los asistentes.

Los registros pueden tardar en aparecer. La ausencia inmediata no prueba que la llamada no se haya producido. El coste se calcula a precio de lista USD, sobre días completos; no es una factura ni el coste exacto de una petición.

Pendiente de ejecución en el workspace. No contiene resultados observados. Las consultas están tomadas de la guía del evento, con límites de visualización para mantener el recorrido acotado.

Fuentes: [uso](https://docs.databricks.com/aws/en/ai-gateway/usage-tracking), [costes](https://docs.databricks.com/aws/en/ai-gateway/cost-observability).
"""),
md("## 1. Configurar workspace e intervalo UTC\nEl workspace de esta demo es wsmvp (`7405608238709314`). Se utiliza por defecto y también si quedó guardado un widget vacío de la versión anterior. Para otro workspace, indicar su ID numérico. Ejecutar esta celda antes de las consultas."),
py('''DEMO_WORKSPACE_ID = "7405608238709314"
dbutils.widgets.text("workspace_id", DEMO_WORKSPACE_ID, "Workspace ID")
dbutils.widgets.text("start_utc", "2026-11-23T00:00:00Z", "Inicio UTC")
dbutils.widgets.text("end_utc", "2026-12-02T00:00:00Z", "Fin UTC exclusivo para uso")
dbutils.widgets.text("run_id", "", "run_id opcional (solo detalle modelo)")
from datetime import datetime
import re
workspace_id = dbutils.widgets.get("workspace_id").strip()
if not workspace_id:
    # Databricks puede conservar el valor vacío del widget de una ejecución anterior.
    workspace_id = DEMO_WORKSPACE_ID
    dbutils.widgets.remove("workspace_id")
    dbutils.widgets.text("workspace_id", workspace_id, "Workspace ID")
if not re.fullmatch(r"[0-9]+", workspace_id):
    raise ValueError("Workspace ID debe ser numérico. Para wsmvp usar " + DEMO_WORKSPACE_ID)
start_utc = dbutils.widgets.get("start_utc").strip()
end_utc = dbutils.widgets.get("end_utc").strip()
start = datetime.fromisoformat(start_utc.replace("Z", "+00:00"))
end = datetime.fromisoformat(end_utc.replace("Z", "+00:00"))
if start.tzinfo is None or end.tzinfo is None or not start < end:
    raise ValueError("Usar fechas con zona UTC y un intervalo creciente.")
if (end - start).days > 31:
    raise ValueError("Acotar el intervalo a un máximo de 31 días.")
params = {"workspace_id": workspace_id, "start_utc": start_utc, "end_utc": end_utc}
run_id = dbutils.widgets.get("run_id").strip()
spark.sql("SET TIME ZONE 'UTC'")
print("Workspace ID:", workspace_id)
print("Intervalo:", start_utc, "a", end_utc)
'''),
md("## 2. Revisar el esquema disponible"),
py('display(spark.sql("DESCRIBE TABLE system.ai_gateway.usage"))'),
md("## 3. Llamadas a los modelos\nMáximo 500 filas de detalle. Varias invocaciones pueden pertenecer a una petición. El run_id es una etiqueta de la aplicación."),
py("usage_sql = " + repr(usage.replace("ORDER BY event_time, request_id, invocation_id;", "ORDER BY event_time DESC, request_id, invocation_id LIMIT 500;")) + '''
if run_id:
    usage_sql = usage_sql.replace("ORDER BY event_time DESC", "AND request_tags['run_id'] = :run_id ORDER BY event_time DESC")
    params["run_id"] = run_id
display(spark.sql(usage_sql, args=params))
'''),
md("## 4. Herramientas MCP\nSeparar tools/call de inicialización y descubrimiento. HTTP 200 no sustituye comprobar isError y el contrato de la herramienta."),
py("mcp_sql = " + repr(mcp.replace("ORDER BY event_time;", "ORDER BY event_time DESC LIMIT 500;")) + "\ndisplay(spark.sql(mcp_sql, args=params))"),
md("## 5. Resumen por servicio\nEste resumen usa todo el intervalo, sin el filtro opcional de run_id. Los tokens corresponden a las invocaciones registradas."),
py('''display(spark.sql("""
SELECT service_name, service_type,
       COUNT(DISTINCT request_id) AS solicitudes,
       COUNT(*) AS invocaciones,
       SUM(CASE WHEN status_code >= 400 THEN 1 ELSE 0 END) AS invocaciones_con_error,
       SUM(total_tokens) AS tokens,
       AVG(latency_ms) AS latencia_media_ms
FROM system.ai_gateway.usage
WHERE workspace_id = :workspace_id
  AND event_time >= CAST(:start_utc AS TIMESTAMP)
  AND event_time < CAST(:end_utc AS TIMESTAMP)
  AND service_name IN (
    'mallorca_hospitality.ai.revenue_llm',
    'mallorca_hospitality.ai.atencion_llm',
    'mallorca_hospitality.ai.condiciones_mcp'
  )
GROUP BY service_name, service_type ORDER BY service_name
""", args=params))
'''),
md("## 6. Estimación a precio de lista\nIncluye los días completos de inicio y fin en UTC. Solo modelos facturados por Databricks en DBU. No sumar al coste de proveedor externo sin revisar conceptos; no incluye warehouse ni alojamiento MCP."),
py("cost_sql = " + repr(cost) + "\ndisplay(spark.sql(cost_sql, args=params))"),
md("""## 7. Preparar evidencias del recorrido
Guardar fecha UTC, servicio, identidad, run_id y los identificadores devueltos por el cliente.
- E1: rechazo verificado en el cliente y configuración del límite.
- E2: llamada correcta al modelo y su contenido en inference logging, si está habilitado.
- E3: llamada correcta a get_booking_conditions por Gateway.

Usar la sección 9 de la guía para habilitar registros de contenido y presupuestos. Este notebook no activa previews, cambia permisos ni modifica límites. No atribuir automáticamente E1, E2 y E3 a una única traza.
"""),
]
notebook.metadata = {"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},
                     "language_info":{"name":"python"},
                     "mallorca":{"execution_status":"not_executed_in_databricks"}}
nbf.validate(notebook)
nbf.write(notebook, base / "notebooks" / "03_observar_uso_y_costes.ipynb")
print("03_observar_uso_y_costes.ipynb:", len(notebook.cells), "celdas")
