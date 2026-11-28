# Revenue ejecutado dentro de Databricks

El agente Revenue se ejecuta como servidor propio en **Databricks Apps**, aplicación `mcp-mallorca-revenue` del workspace `wsmvp`. Reutiliza el análisis determinista del repositorio: consulta dos vistas autorizadas, valida el escenario sintético, calcula cifras con `Decimal` y solicita observaciones cualitativas al servicio `mallorca_hospitality.ai.revenue_llm` a través de Unity Gateway. No modifica precios ni acepta SQL arbitrario.

Databricks documenta [servidores propios de agentes en Apps](https://learn.microsoft.com/en-us/azure/databricks/agents/deploy/). Este despliegue utiliza esa opción; no es un agente alojado en Foundry ni un endpoint de Model Serving.

## Contrato de entrada

- URL: `https://mcp-mallorca-revenue-7405608238709314.14.azure.databricksapps.com/api/mcp`.
- Transporte: MCP Streamable HTTP sin sesiones persistentes.
- Única herramienta: `ejecutar_revenue`.
- Argumentos: `{"request_id":"<UUID en minúsculas>"}`.
- Resultado JSON: `status`, `body`, `request_id`, `runtime=databricks_apps`, `invocation_id`, `elapsed_ms`, `session_id=null`, `session_cleanup=not_applicable`.
- `body` contiene `agent`, `run_id` y `report` en caso correcto; los fallos de dependencia devuelven `status=502` y `DEPENDENCY_FAILED`, sin detalles de secretos.

El portal debe consumir el servicio MCP registrado en Unity Gateway, no esta URL directamente. La URL es el destino de la conexión OAuth M2M de Gateway. La autenticación y `CAN USE` se aplican en el frontal administrado de Databricks Apps. `/api/healthz` solo comprueba el proceso, sin ejecutar SQL o inferencia.

## Identidad y recursos autorizados

Databricks crea y gestiona el service principal propio de la app, client ID `02669df1-b787-4f68-9260-5a0f2ce0f4f8`. El runtime recibe `DATABRICKS_CLIENT_ID` y `DATABRICKS_CLIENT_SECRET` del servicio administrado; no se guardan en archivos del repositorio. No se reenvía la identidad del usuario del portal como credencial SQL.

La app recibe `USE CATALOG`, `USE SCHEMA` en `demo_public` y `ai`, `SELECT` en `booking_weekly` y `performance_daily`, `CAN USE` en warehouse `201bbfe6ad473483` y `EXECUTE` en `revenue_llm`. No se le concede acceso a `atencion_llm`, al MCP de condiciones ni a las credenciales de Foundry.

La conexión Gateway→App usa una identidad distinta con `CAN USE` sobre la aplicación. El principal del portal no debe recibir ese permiso. La [autenticación de APIs de Databricks Apps](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/connect-local) requiere OAuth de Databricks; un token Entra directo o PAT no sustituye ese mecanismo.

## Reproducir pruebas y despliegue

Desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe -m pip install -r services/revenue-databricks/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s services/revenue-databricks/tests -v
.\.venv\Scripts\python.exe tools/deploy_revenue_app.py
.\.venv\Scripts\python.exe tools/deploy_revenue_app.py --status
```

`deploy_revenue_app.py` crea la aplicación si falta, concede permisos mínimos, sube un snapshot de `app.py`, requisitos, configuración y tres módulos compartidos, arranca el cómputo si estaba detenido y solicita el despliegue. Los archivos quedan en `/Shared/mallorca-unity-gateway-demo/revenue-app`; el script conserva sus SHA-256 en `.local/hybrid/revenue/source-manifest.json`. No sube `.env`, credenciales, cachés ni tests.

Los tests validan el contrato del runtime, las credenciales de la app, errores sin secretos, salud sin acceso a dependencias, protocolo MCP real y rechazo de Host inesperado. Las pruebas locales usan un runner controlado; la aceptación remota del sistema debe comprobar SQL e inferencia reales a través de Gateway.

## Verificación del 27/11/2026

App en estado `RUNNING`, cómputo `ACTIVE`, despliegue `01f1ea6203271d12aee8311eca34666c` con estado `SUCCEEDED`. **8 pruebas locales PASS** y **6/6 comprobaciones directas del runtime PASS**: anónimo y principal del portal rechazados con HTTP 401, identidad de la conexión autorizada, initialize/list MCP correctos y análisis real de Revenue con SQL e inferencia. El resultado fue recalculado mediante los validadores deterministas del repositorio.

Evidencias locales: `.local/hybrid/revenue/smoke.json`, `revenue-response.json`, `app.json`, `deployment.json`, `grants.json` y `source-manifest.json`. La prueba directa puede repetirse con `services/revenue-databricks/smoke.py`, utilizando los secretos ya preparados en el directorio privado; no imprime ni guarda tokens. Es una comprobación del destino, complementaria a la aceptación del portal a través de Unity Gateway.

El primer ensayo detectó que `DATABRICKS_HOST` nativo no incluía esquema. El adaptador normaliza ese valor a HTTPS antes de pasarlo al cliente estricto; se añadió una prueba de regresión. Los errores exponen únicamente fase y categoría, nunca el mensaje arbitrario de una excepción o credenciales.

La App permanece arrancada para servir nuevas peticiones; `session_cleanup=not_applicable` no significa que se haya detenido su cómputo. Su coste y ciclo de vida son independientes de las sesiones de Atención en Foundry. La lectura de permisos efectivos confirma acceso a las dos vistas y al modelo de Revenue, sin privilegios efectivos en `atencion_llm` ni `condiciones_mcp` (`effective-grants.json`).
