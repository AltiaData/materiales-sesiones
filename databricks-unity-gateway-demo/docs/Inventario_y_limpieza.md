# Conserva Revenue en Databricks y Atención en Foundry para presentar las demos

**Inventario consultado el 30/11/2026, 19:18–19:20 CET.** La demo vigente usa `mcp-mallorca-revenue` en Databricks Apps y `atencion` en Foundry. El agente `revenue` de Foundry es el despliegue antiguo y es el principal candidato a eliminar si quieres limpiar sin perder el guion. **Esta revisión no ha eliminado, detenido ni desplegado recursos cloud ni ha enviado inferencias.**

El [paso a paso de todas las demos](Paso_a_paso_todas_las_demos.md) es el único guion de presentación. Los [diagramas actuales](arquitectura/README.md) representan ese recorrido. El resto de documentos son referencias de instalación, operación y evidencias.

## 1. Estos son los agentes que tienes ahora

| Plataforma | Recurso confirmado | Papel en el guion | Decisión para conservar las demos |
|---|---|---|---|
| Databricks Apps, workspace `wsmvp` | `mcp-mallorca-revenue`; compute `ACTIVE`, aplicación `RUNNING` | Agente Revenue; herramienta `ejecutar_revenue` publicada mediante Gateway | **Conservar** |
| Foundry, cuenta `cog-47pfytwexb54e`, proyecto `mallorca-demo` | Agente `atencion`; versiones 1, 2 y 3; última versión 3 | Atención al huésped; el adaptador MCP llama a su endpoint | **Conservar el agente y la versión que sirve el endpoint**; la configuración documentada usa v3 |
| Mismo proyecto Foundry | Agente `revenue`; versiones 1, 2 y 3 | Despliegue inicial, fuera del portal y del guion actual | **Eliminar el agente antiguo completo** si no necesitas recuperar aquella arquitectura |
| Omnigent + host WSL local | Codex, configurado con `system.ai.qwen35-122b-a10b` en el último ensayo | Preparación de la demo de código | Conservar si mostrarás ese bloque; no es otro agente hospedado en Foundry ni otra App de Databricks |

La API de Foundry devuelve las seis versiones con estado `active` y 38 sesiones registradas: **34 de Atención y 4 de Revenue, todas `idle`**. `active` en una versión no acredita cómputo ocupado; `idle` tampoco demuestra que la sesión esté eliminada ni que todos los costes sean cero. La consulta de versiones no sustituye comprobar cuál está asignada al endpoint antes de borrar versiones antiguas.

La ruta activa se comprueba también en [gateway.py](../services/demo-portal/gateway.py): Revenue apunta a `revenue_agent_mcp` y Atención a `atencion_agent_mcp`. El [adaptador de Atención](../services/atencion-agent-mcp/foundry.py) invoca Foundry. El nombre local de la carpeta `deployment/foundry/revenue/` es histórico: contiene el proyecto de despliegue compartido; **no hay que borrarla para retirar únicamente el Revenue antiguo de la nube**.

## 2. Para limpiar y mantener el guion, elimina solo el Revenue antiguo de Foundry

1. Abre [Microsoft Foundry](https://ai.azure.com/), selecciona `cog-47pfytwexb54e` → proyecto `mallorca-demo` → agentes.
2. Selecciona **`revenue`**, comprueba el nombre y guarda las evidencias que quieras conservar.
3. Revisa sus sesiones y finaliza cualquier ejecución que haya aparecido desde este inventario. Elimina el agente **`revenue` con todas sus versiones**. No selecciones `atencion`.
4. Si también quieres retirar las versiones 1 y 2 de `atencion`, comprueba antes que el endpoint sirve la 3 y que ninguna sesión o integración necesita las anteriores. Es una limpieza opcional; conservarlas mantiene la posibilidad de rollback.
5. Comprueba el resultado en la lista de agentes. El portal debe seguir apuntando a Revenue en Databricks y a Atención en Foundry. Una prueba funcional posterior genera nuevas llamadas y coste.

La eliminación de un agente es irreversible y abarca sus versiones; si la API rechaza el borrado por sesiones activas, revisa esas sesiones antes de forzar nada. Procedimiento oficial: [gestionar agentes hospedados](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/manage-hosted-agent#delete-an-agent).

**En Databricks no se ha identificado un agente duplicado que sobre:** la API lista una sola App, `mcp-mallorca-revenue`. Conserva los dos Model Services, los tres MCP Services, las tres conexiones y los datos detallados abajo. `sp_mallorca_revenue` sigue siendo necesario para los clientes locales y algunos ensayos del guion, aunque el runtime de la App use otra identidad.

**No borres `gpt-6.2-astra` por asociación de nombre o cuenta.** Se ha confirmado un deployment de ese modelo en `cog-47pfytwexb54e`; el guion no acredita que lo use ni que sea exclusivo de esta demo. Revisa sus consumidores por separado. Esto también impide recomendar el borrado indiscriminado de la cuenta Foundry.

## 3. Para retirar toda la demo, elimina estos recursos en este orden

Este apartado es un plan de desmantelamiento: ejecutarlo dejaría de permitir presentar las demos. No es necesario para limpiar el repositorio ni para quitar el Revenue duplicado.

### 3.1. Cierra entradas y conserva las evidencias

Guarda los JSON y capturas que necesites de `runs/`, el ledger de `.local/gateway-load/` y las evidencias de gobierno. El ledger contiene reservas, no facturación; no lo reinicies para volver a gastar dentro del mismo límite.

Desde `databricks-unity-gateway-demo/`, puedes detener primero el cómputo exclusivo y el host local:

```powershell
.\tools\Control-Demo.ps1 -Accion Detener -WhatIf
.\tools\Control-Demo.ps1 -Accion Detener
& .\.local\codex-routing\venv\Scripts\python.exe .\tools\codex_routing_wsl.py stop
```

Estos comandos **no se han ejecutado en esta revisión**. El controlador no elimina recursos, no detiene las sesiones Foundry y no incluye por defecto el warehouse compartido. Continúa con el cierre de sesiones/endpoints en Foundry. Consulta el [procedimiento de parada](Parar_y_arrancar_demo.md) si solo buscas ahorrar entre presentaciones.

### 3.2. Retira los agentes y sus entradas en Gateway

| Dónde | Qué eliminar al desmantelar por completo | Dependencia que desaparece |
|---|---|---|
| Foundry → `mallorca-demo` → agentes | `revenue` y `atencion`, con sus versiones y sesiones | Ambos agentes hospedados; solo Atención forma parte del recorrido vigente |
| Databricks → Apps | `mcp-mallorca-revenue` | Runtime del Revenue vigente |
| Unity Gateway → MCP | `mallorca_hospitality.ai.revenue_agent_mcp` | Entrada gobernada de Revenue |
| Unity Gateway → MCP | `mallorca_hospitality.ai.atencion_agent_mcp` | Entrada gobernada de Atención |
| Unity Gateway → MCP | `mallorca_hospitality.ai.condiciones_mcp` | Consulta de condiciones de reservas |
| Unity Gateway → Modelos | `mallorca_hospitality.ai.revenue_llm` y `mallorca_hospitality.ai.atencion_llm` | Servicios de modelo de la demo |
| Unity Catalog → esquema `mallorca_hospitality.ai` → conexiones | `revenue_agent_http`, `atencion_agent_http`, `booking_mcp_http` | Credenciales y destinos de los MCP; retirar tras sus servicios consumidores |

Las conexiones están dentro del esquema: sus nombres completos empiezan por **`mallorca_hospitality.ai.`**. La enumeración de conexiones sin indicar ese ámbito devolvió una lista vacía; la consulta por nombre completo confirmó las tres. No confundir esa lista vacía con ausencia de conexiones.

La App tiene el principal administrado `02669df1-b787-4f68-9260-5a0f2ce0f4f8` (`app-1jtj9i mcp-mallorca-revenue`). Databricks elimina ese principal al eliminar la App; no debe retirarse antes como si fuera una identidad independiente. [Identidad de Databricks Apps](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/auth).

### 3.3. Retira datos y credenciales propios, conservando la plataforma compartida

| Objeto | Acción al retirar toda la demo |
|---|---|
| Catálogo `mallorca_hospitality` | Exporta lo necesario y revisa dependencias; después elimina sus objetos y el catálogo si sigue siendo exclusivo de esta demo. Se observaron **92 tablas/vistas: 89 tablas gestionadas y 3 vistas**, distribuidas entre los esquemas hoteleros y `demo_public`. |
| Esquemas del catálogo | `_install`, `_metamodel`, `ai`, `channel`, `default`, `demo_public`, `event`, `fnb`, `guest`, `inventory`, `loyalty`, `observability`, `property`, `reservation`, `revenue`; `information_schema` es del sistema. No basta con borrar `demo_public`: quedan las tablas del modelo hotelero. |
| Carpeta de Workspace | `/Shared/mallorca-unity-gateway-demo`, incluidas las fuentes de `revenue-app`, después de retirar la App y comprobar que no la referencia ningún job. Ruta tomada del despliegue conservado. |
| Jobs | No se encontraron jobs persistentes visibles con `mallorca` en su nombre. El instalador usa ejecuciones `jobs.submit`: revisa ejecuciones activas y referencias por ruta antes de retirar el contenido. Esto no acredita ausencia de trabajos renombrados o no visibles. |
| Principales Databricks | Tras retirar consumidores, revoca secretos y permisos y elimina los cinco principales `sp_mallorca_*` enumerados abajo si no se han reutilizado. |
| Omnigent/Codex | Finaliza sesiones de esta demo, retira su host si ya no se usará y revisa la configuración administrada creada para el ensayo. No desactives previews de toda la cuenta por limpiar una demo. |
| Presupuesto y dashboard | Conserva mientras quieras mostrar consumo. Retíralos solo si son exclusivos de esta demo; el presupuesto documentado `presupuesto-hospitality` tiene ámbito workspace, no solo agente. No se ha inventariado el ID del dashboard en esta revisión. |

Principales confirmados:

| Nombre | Application ID |
|---|---|
| `sp_mallorca_revenue` | `70aec1d9-5eab-421e-9802-6f77abfd5267` |
| `sp_mallorca_atencion` | `da491858-645d-4d96-96ca-63be44e95b5c` |
| `sp_mallorca_mcp` | `b76152fc-6f5c-4408-ba41-b198229970ed` |
| `sp_mallorca_gateway_revenue` | `7e111a92-4a2a-42d0-b770-3aa4022a1d64` |
| `sp_mallorca_portal_gateway` | `19ae6295-8927-472c-b1af-5f370c6ae65c` |

No se observaron secret scopes en la enumeración del workspace; las credenciales de esta demo están en conexiones, Key Vault y configuración local privada. La referencia guardada de Codex es `coding-agent-configs/4b50d874-2e43-43fc-97f4-772badfb1c68`; confirmar alcance y consumidores antes de retirarla, pues es configuración del workspace.

Eliminar un catálogo no implica borrado físico instantáneo: los datos gestionados tienen un periodo de recuperación y purga posterior; los datos externos no se eliminan con el catálogo. No borres manualmente el almacenamiento compartido para acelerar ese proceso. [Ciclo de borrado de catálogos](https://learn.microsoft.com/en-us/azure/databricks/catalogs/manage-catalog#delete-a-catalog).

### 3.4. Retira también los auxiliares Azure exclusivos de la demo

Todos los siguientes recursos se observaron en `rg-databricks`, suscripción `7ed24906-4255-4fb0-b9af-e5fea5237915`. Borrar solo los agentes no retira estos componentes.

| Orden | Recursos | Condición |
|---|---|---|
| 1 | Container Apps `mallorca-demo-portal`, `atencion-agent-mcp`, `booking-mcp` | Retirada completa del portal, adaptador y MCP |
| 2 | Entorno `cae-mallorca-mcp` | Que no aloje otras aplicaciones, jobs o sesiones |
| 3 | ACR `mallorcamcpgpkxgdo2dxo7s` | Que ninguna otra aplicación use sus imágenes; si está compartido, retirar solo repositorios/imágenes de la demo |
| 4 | Key Vault `kv-mcp-gpkxgdo2dxo7s` | Que no contenga secretos de otros consumidores; respeta retención y protección contra purga |
| 5 | Identidades `id-mallorca-mcp`, `id-mallorca-portal`, `id-atencion-adapter` | Retirar las asignaciones de rol de la demo y confirmar que las identidades no se reutilizan |
| 6 | Proyecto `cog-47pfytwexb54e/mallorca-demo` | Solo tras retirar agentes y revisar otros recursos/integraciones del proyecto |
| 7 | Application Insights `appi-tgdqx4wcn6jc6`, Log Analytics `log-tgdqx4wcn6jc6` y `log-mallorca-mcp` | Exportar evidencias y confirmar que no reciben registros de otros recursos |
| 8 | Regla `Failure Anomalies - appi-tgdqx4wcn6jc6` | Asociada al componente que se retira. El grupo `Application Insights Smart Detection` puede compartirse: comprobar sus referencias |
| 9 | Registro Entra del portal, client ID `25eb0767-4539-4d2d-94bb-6ddf4b7ce071` | Referencia del despliegue previo, no reenumerada aquí. Retirar aplicación/enterprise application y credenciales solo si sigue siendo exclusiva del portal |

**Conserva por defecto `cog-47pfytwexb54e`: contiene también `gpt-6.2-astra`.** Solo elimina toda la cuenta si has revisado y decidido retirar también ese deployment y cualquier otra dependencia. No se ha acreditado su exclusividad.

## 4. Estos recursos compartidos deben quedar fuera de la limpieza

- **`rg-databricks` y el workspace `wsmvp`**: el grupo contiene la plataforma existente; no ejecutar un borrado global del grupo ni `azd down` sin revisar su alcance.
- **Warehouse `201bbfe6ad473483`, `Serverless Starter Warehouse`**: compartido; a las 19:18 CET estaba `STOPPING`. Se puede detener cuando no lo use nadie, pero no hay motivo para eliminarlo por esta demo.
- **Metastore, external location `wsmvp`, credenciales de almacenamiento y cuentas de almacenamiento compartidas**.
- **Catálogo `system` y modelos `system.ai.*`**, incluido Qwen. Son distintos de los servicios personalizados de `mallorca_hospitality.ai`.
- **Recursos de Snowflake, Power BI y Fabric** y el proyecto `altia-analytics-demos`.
- **Presupuestos, dashboard y ajustes generales de la cuenta** que se utilicen fuera de estas demos.

La limpieza termina cuando no quedan agentes, apps, servicios MCP/modelos personalizados, datos, identidades ni auxiliares exclusivos de esta demo; la ausencia se debe verificar en sus portales y las credenciales retiradas. El consumo histórico y los cargos pendientes de ingestión o retención no desaparecen al borrar recursos.

## 5. El repositorio conserva el código y un único guion

Se conservaron íntegros código, notebooks, despliegues, pruebas, entornos locales y los tres diagramas actuales. Se retiraron del árbol activo el guion anterior, la propuesta inicial de dos agentes Foundry, el despliegue histórico y las tres investigaciones previas. Los anexos técnicos vigentes permanecen porque explican el código que se ejecuta en el guion.

Copia local de la documentación anterior: `C:\repos-altiadata\archivo-documentacion-databricks-20261130-192031`. Está fuera del repositorio y no se sincroniza con Git. Contiene `docs-originales/`, `README-original.md` y los seis documentos retirados en `retirados-del-repo/`. El historial Git también conserva las versiones que ya estaban registradas.

Evidencia local de las consultas de solo lectura: `.local/cleanup-inventory/databricks.json` y `foundry.json`, con nombres/estados y sin tokens ni secretos. El inventario describe lo visible con la identidad actual; no es un análisis exhaustivo de consumidores externos, permisos de toda la cuenta o dependencias de otros proyectos.
