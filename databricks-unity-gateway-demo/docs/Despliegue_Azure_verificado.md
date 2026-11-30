# Unity Gateway gobierna el acceso a los dos agentes de la demo

Estado del **27/11/2026**: el portal ALTIA invoca ambos agentes **exclusivamente a través de servicios MCP de Unity Gateway**. Revenue se ejecuta como agente Python con servidor propio dentro de Databricks Apps; Atención permanece en Microsoft Foundry detrás de un adaptador MCP en Azure Container Apps. El LLM y el MCP de condiciones mantienen sus llamadas gobernadas por Gateway.

Esta referencia conserva las pruebas de aceptación del despliegue híbrido del 27/11. Para presentar usa el [guion único](Paso_a_paso_todas_las_demos.md); para ver los recursos reconsultados el 30/11 y decidir qué eliminar, usa el [inventario y plan de limpieza](Inventario_y_limpieza.md). La propuesta y el despliegue inicial con dos agentes Foundry se retiraron del árbol activo con copia local recuperable.

## El portal entra por Gateway y distingue las dos plataformas

**[Abrir el portal ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/)**. Pulsar **Conectar cuenta** con `mvp@antoniosolidqualitylearning.onmicrosoft.com`, operador inicialmente autorizado. Otros participantes necesitan que se añada su OID a la lista de la API. La SPA utiliza Microsoft Entra y PKCE; el backend valida firma, issuer, audience, vigencia, tenant, scope, cliente y OID.

```mermaid
flowchart LR
  U[Navegador con Entra] --> P[Portal ALTIA: frontend y API]
  P -->|OAuth de la aplicación| G[Unity Gateway]
  G -->|revenue_agent_mcp / ejecutar_revenue| R[Revenue: Databricks Apps]
  G -->|atencion_agent_mcp / consultar_atencion| X[Adaptador MCP: Azure Container Apps]
  X -->|Identidad administrada| A[Atención: Microsoft Foundry]
  R -->|SQL fijo con identidad de la app| S[SQL Warehouse y Unity Catalog]
  R -->|revenue_llm| G
  A -->|atencion_llm y condiciones_mcp| G
  G --> L[Model Services: llama-4-maverick]
  G -->|condiciones_mcp| M[MCP externo de condiciones: Container Apps]
  M -->|Identidad propia| S
```

La interfaz muestra la plataforma del agente, el servicio MCP, la herramienta, el ID de petición del portal y los IDs observados de Gateway. Permite descargar la respuesta saneada. Revenue muestra cifras calculadas con `Decimal`; la narrativa del modelo puede descartarse si no supera sus comprobaciones. Atención prepara borradores que requieren revisión humana. Los datos son sintéticos; no se cambian precios ni reservas.

La identidad Entra del navegador autoriza el uso del portal. Gateway ve **el principal de aplicación del portal**, no una identidad delegada distinta por usuario. Las etiquetas de correlación no sustituyen esa identidad ni sus permisos.

## Endpoints y objetos que se muestran en Databricks

| Entrada | Endpoint / contrato |
|---|---|
| Portal | `https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/` |
| Revenue a través de Gateway | `https://adb-7405608238709314.14.azuredatabricks.net/ai-gateway/mcp-services/mallorca_hospitality.ai.revenue_agent_mcp` → `ejecutar_revenue(request_id)` |
| Atención a través de Gateway | `https://adb-7405608238709314.14.azuredatabricks.net/ai-gateway/mcp-services/mallorca_hospitality.ai.atencion_agent_mcp` → `consultar_atencion(booking_id, request, request_id)` |
| Revenue en Databricks Apps | `https://mcp-mallorca-revenue-7405608238709314.14.azure.databricksapps.com/api/mcp`; requiere OAuth y `CAN USE` de la identidad de conexión |
| Adaptador de Atención | `https://atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp`; bearer dedicado de la conexión |
| Atención en Foundry | `https://cog-47pfytwexb54e.services.ai.azure.com/api/projects/mallorca-demo/agents/atencion/endpoint/protocols/invocations?api-version=v1`; lo invoca el adaptador |
| MCP de condiciones | `https://booking-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp`; Atención lo consume mediante `mallorca_hospitality.ai.condiciones_mcp` |

En `mallorca_hospitality.ai` hay ahora **cinco servicios**: `revenue_llm`, `atencion_llm`, `condiciones_mcp`, `revenue_agent_mcp` y `atencion_agent_mcp`; y **tres conexiones HTTP**: `booking_mcp_http`, `revenue_agent_http` y `atencion_agent_http`. Las dos nuevas operaciones representan los agentes mediante MCP. No se presentan como invocaciones nativas de un Agent Service: la [documentación de Agent Services](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/agent-services#limitations) indica que su beta aún no admite invocación en tiempo de ejecución.

`revenue_agent_http` obtiene y renueva un token OAuth M2M para la App; `atencion_agent_http` utiliza el bearer del adaptador. Las conexiones guardan las credenciales del destino y los consumidores solo reciben `EXECUTE` sobre el servicio. Los mecanismos están descritos en [MCP externos](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/register-mcp-service) y [conexiones HTTP](https://learn.microsoft.com/en-us/azure/databricks/query-federation/http).

## Recursos e identidades desplegados

Los recursos Azure están en **`rg-databricks`**, suscripción `7ed24906-4255-4fb0-b9af-e5fea5237915`, región `westeurope`, junto al workspace `wsmvp`. Revenue es una Databricks App del workspace; no es una Container App Azure ni un recurso ARM adicional. El registro Entra pertenece al tenant.

| Componente | Recurso / estado |
|---|---|
| Workspace y SQL | `wsmvp`, warehouse `201bbfe6ad473483` |
| Agente Revenue | Databricks App `mcp-mallorca-revenue`, `RUNNING`, compute `ACTIVE` |
| Agente Atención | Foundry `cog-47pfytwexb54e/mallorca-demo`, agente `atencion` versión 3 |
| Adaptador Atención | Container App `atencion-agent-mcp`, revisión `atencion-agent-mcp--0000001` |
| Portal | Container App `mallorca-demo-portal`, revisión `mallorca-demo-portal--0000003`, saludable |
| MCP de condiciones | Container App `booking-mcp` |
| Entorno de contenedores / ACR | `cae-mallorca-mcp` / `mallorcamcpgpkxgdo2dxo7s.azurecr.io` |
| Key Vault | `kv-mcp-gpkxgdo2dxo7s` |
| Observabilidad | `log-mallorca-mcp`; Foundry `appi-tgdqx4wcn6jc6`, `log-tgdqx4wcn6jc6` |

Imágenes inmutables:

- Portal: `demo-portal@sha256:39e2052ed27e6134d73eb56a40d4f420d2ef91678e8b2b09098564c296df3ec6`.
- Adaptador: `atencion-agent-mcp@sha256:a491e1f5353aedaa9fd2785c137bec6f95d97e654a3942f8f09d2f85e7ec0eed`.
- Revenue App: despliegue `01f1ea6203271d12aee8311eca34666c`; fuentes en `/Shared/mallorca-unity-gateway-demo/revenue-app`.

| Identidad | Permisos necesarios y separación |
|---|---|
| Portal en Databricks: `sp_mallorca_portal_gateway`, client ID `19ae6295-8927-472c-b1af-5f370c6ae65c` | Uso de catálogo/esquema y `EXECUTE` en los dos servicios MCP de agentes. No tiene `CAN USE` de Revenue App ni recibe credenciales de Foundry o del adaptador. |
| MI del portal: `id-mallorca-portal`, client ID `bd0368ea-e23b-432b-8b84-090f23ac3c9b` | `AcrPull` y lectura exclusivamente de `portal-gateway-client-secret`. **Se retiró Foundry Agent Consumer**. |
| Conexión Gateway → Revenue: `sp_mallorca_gateway_revenue`, client ID `7e111a92-4a2a-42d0-b770-3aa4022a1d64` | `CAN USE` en `mcp-mallorca-revenue`; OAuth M2M guardado en la conexión UC. |
| Runtime Revenue App: `02669df1-b787-4f68-9260-5a0f2ce0f4f8` | Credenciales gestionadas e inyectadas por Databricks Apps. Lectura de las dos vistas, uso del warehouse y `EXECUTE` en `revenue_llm`; sin privilegios efectivos en `atencion_llm` o `condiciones_mcp`. |
| MI del adaptador: `id-atencion-adapter`, client ID `5b09bb68-ba83-44ff-9f3d-589e5e86bf39` | Consumer en el proyecto Foundry, `AcrPull` y lectura solo de `atencion-adapter-bearer`. El código solo invoca Atención. |
| Atención Foundry y MCP de condiciones | Conservan sus identidades separadas y secretos propios. Atención no tiene SQL directo; el backend de condiciones lee su vista autorizada. |

La cuenta y el secreto OAuth del portal son distintos de la identidad utilizada por Gateway para llamar a Revenue. El portal no contiene `FoundryClient`, no configura endpoints de Foundry y no tiene un fallback que eluda Gateway. La retirada de permisos se aplica al consumidor del servicio; las identidades de ejecución conservan sus permisos de datos y modelos.

## Evidencias de la migración y controles

| Comprobación | Resultado |
|---|---|
| Portal local | **25 pruebas PASS**: JWT, validación, límites, cliente MCP real ASGI, ruta exclusiva Gateway y denegación MCP dentro de HTTP200. |
| Adaptador Atención local | **20 pruebas PASS**: MCP real, bearer, Host/Origin, payload, secretos, sesiones y arranque SDK. |
| Revenue App local | **8 pruebas PASS**: contrato, identidad de App, errores y protocolo MCP. |
| Dependencias | `pip check` sin incompatibilidades en `.venv`. |
| Interfaz publicada | Escritorio y móvil de 390 px verificados sin excepciones JavaScript ni desbordamiento horizontal móvil; redirección real a Entra correcta. `.local/portal/live-browser-check.json`. |
| Revenue App directo | **6/6 PASS**: autenticación, protocolo y análisis real SQL/LLM con cifras recalculadas. Portal directo a la App rechazado HTTP401. Evidencia `.local/hybrid/revenue/smoke.json`. |
| Adaptador directo | **7/7 PASS**: salud, bearer, único tool y dos llamadas reales a Foundry; ambas sesiones detenidas. Evidencia `.local/hybrid/atencion-adapter/smoke-20261127T125742Z.json`. |
| Portal híbrido completo | **14/14 PASS**, incluidas Revenue y dos reservas HTTP200, inexistente HTTP502 con `MCP_TOOL_ERROR`, autenticación y entradas inválidas. [Evidencia](../runs/portal-20261127T131518Z/summary.json). |
| Descubrimiento por Gateway | Los dos MCP devuelven únicamente su herramienta autorizada, con IDs de respuesta observados. `.local/hybrid/discovery.json`. |
| Gobierno de Revenue | **PASS**: retirar `EXECUTE` bloquea el portal; restaurarlo permite una nueva ejecución HTTP200 en Databricks Apps. [Evidencia](../runs/gateway-access-20261127T130822Z/summary.json). |
| Gobierno de Atención | **PASS**: denegación y ejecución positiva tras restaurar exactamente `EXECUTE`; el descubrimiento de Revenue sigue disponible durante la retirada. [Evidencia](../runs/gateway-access-20261127T131129Z/summary.json). |
| Restricción de identidades | Roles finales del portal sin Consumer: `.local/hybrid/portal-roles-final.json`; permisos efectivos Revenue: `.local/hybrid/revenue/effective-grants.json`. |

Ambos ensayos terminaron con los permisos restaurados. La lectura final de servicios, conexiones, privilegios efectivos y ACL de Revenue App está en `.local/hybrid/governance-inventory.json`: el principal del portal ejecuta únicamente los dos servicios MCP de agentes, sin privilegios sobre los modelos, condiciones MCP o acceso directo a la App.

La prueba inicial de revocación identificó que Gateway devuelve el error MCP **`-32007` dentro de HTTP200**, indicando que el servicio no existe o el llamante no tiene acceso. Al retirar `EXECUTE` de un servicio existente, ese resultado demuestra la denegación. El portal lo transforma en **HTTP403 / `GATEWAY_ACCESS_DENIED`** y conserva `gateway_mcp_code=-32007`. La corrección está cubierta por una regresión de protocolo real; no se afirma que el Gateway haya emitido HTTP403 en ese caso.

El script [test_gateway_access_remote.py](../tools/test_gateway_access_remote.py) comprueba acceso inicial, retira únicamente `EXECUTE` del principal del portal sobre un servicio, prueba la denegación, restaura el permiso en `finally`, verifica la lectura posterior y ejecuta una llamada positiva a través del portal. Se ejecuta en una ventana exclusiva de ensayo; no modifica otros principales ni privilegios. Cada ensayo conserva su resumen en `runs/gateway-access-*/`.

Las respuestas y pruebas se guardan en `runs/` y `.local/hybrid/`, excluidos de Git. No contienen tokens ni secretos. Los logs de aplicación registran identificadores y estados; no registran prompts o borradores. La instrumentación de plataformas dependientes mantiene sus propias políticas de registro.

## Operación, reproducción y límites explícitos

- [Parada y arranque para ahorrar entre demos](Parar_y_arrancar_demo.md): `tools/Control-Demo.ps1`, con consulta de estado, simulación y restauración del estado anterior; warehouse compartido opcional.
- [Portal](../services/demo-portal/README.md) y [su infraestructura](../deployment/portal/README.md).
- [Revenue en Databricks Apps](../services/revenue-databricks/README.md), [despliegue](../tools/deploy_revenue_app.py).
- [Adaptador Atención](../services/atencion-agent-mcp/README.md), [infraestructura](../deployment/atencion-agent-mcp/README.md).
- [Principales y registro de servicios](../tools/configure_hybrid_gateway.py), [aceptación del portal](../tools/test_portal_remote.py).
- [Guion único de todas las demos](Paso_a_paso_todas_las_demos.md) y [draw.io editable de tres pestañas](arquitectura/Arquitectura_demo_ALTIA.drawio).

El proyecto local conserva `.venv` Python3.12; los requisitos de cada nuevo servicio están fijados en su carpeta. El agente Atención conserva su runtime Foundry Python3.13. Revenue normaliza el host sin esquema que inyecta Databricks Apps antes de utilizar la autenticación del SDK.

Cada invocación de Atención abre una sesión independiente y el adaptador solicita su parada, incluso ante error. `session_cleanup` indica el resultado de mejor esfuerzo. **Revenue App permanece activa**: `not_applicable` indica ausencia de sesión Foundry, no parada del cómputo de Databricks Apps. Portal y adaptador escalan a cero; el arranque en frío puede aumentar la latencia. Los límites del portal son por réplica, no una cuota distribuida.

La definición anterior de Revenue en Foundry se conserva como legado fuera del recorrido activo y con sus sesiones de ensayo detenidas; el portal actual no puede invocarla. No se ha borrado para preservar la posibilidad de recuperación. Los scripts de prueba directa antiguos y sus resultados siguen disponibles para la arquitectura inicial.

Los secretos OAuth iniciales caducan el **4/12/2026, aproximadamente 10:11–10:13 de Madrid**; los nuevos del portal y de la conexión Revenue caducan ese día aproximadamente **13:49–13:51 de Madrid**. Rotar antes de esa fecha: actualizar el secreto de Key Vault y la revisión del portal, o la conexión UC según corresponda. Las credenciales del runtime Revenue App las gestiona Databricks. La rotación completa todavía no se ha ensayado.

La carga real del portal en escritorio y móvil y la redirección Entra están verificadas en Chromium. **No se completó el login interactivo/MFA del presentador**; las pruebas de API usan un token delegado obtenido con su sesión Azure CLI existente. Comprobar el login en el navegador de presentación antes de la demo.

El operador sigue sin permiso de lectura de `system.ai_gateway.usage`: no se afirma haber correlacionado esa tabla ni calculado todos los costes. La evidencia combina respuestas de Gateway con IDs observados y logs de ejecución. La evaluación generativa gestionada de Foundry sigue sin deployment evaluador; las pruebas deterministas y llamadas reales no acreditan cualquier futura respuesta del modelo. Tampoco se ha realizado carga sostenida, prueba de disponibilidad prolongada o rollback completo de esta migración.

**No eliminar `rg-databricks` para retirar la demo**: contiene el workspace existente y otros recursos compartidos.
