# Demo de Unity Gateway: Revenue y Atención al huésped

Esta demo forma parte del repositorio único [materiales-sesiones](../README.md). Ejecuta los comandos de esta guía desde `databricks-unity-gateway-demo/`; la configuración Git se gestiona desde la raíz común.

**Guía del presentador:** [paso a paso de todas las demos](docs/Paso_a_paso_todas_las_demos.md), con comandos PowerShell, clics del portal, resultados de referencia, evidencias, recuperación y cierre. Incluye consumo/presupuesto y el estado real de Codex.

**Carga de consumo y presupuesto:** [generador con reserva de coste, comparativa de modelos y guion de Smart Routing](docs/Carga_controlada_Unity_Gateway.md). Empieza con `python tools/generate_gateway_load.py plan`; solo `run` genera inferencias.

**Smart Routing con Codex:** [demo de Codex + Omnigent](docs/Smart_Routing_Codex.md), con dos ejercicios de hotelería, comparación con modelo fijo y recogida de evidencias. `python tools/prepare_codex_routing_demo.py prepare` crea las cuatro carpetas de ensayo sin inferencias. El guion distingue el presupuesto del agente de las reservas del generador de carga.

**Ensayo real del 29/11/2026:** [entorno instalado, consumo y estado de Codex](docs/Ejecucion_real_Codex.md). Managed Configuration y Smart Routing de la cuenta activados. Qwen3.5 seleccionado para Codex y validado con una petición Responses que acepta `parallel_tool_calls`; el ejercicio completo del agente y la decisión automática del router siguen pendientes de validación.

Repositorio técnico de la demostración de **ALTIA para Mallorca Business Meeting**, preparada para la sesión con Databricks del 1 de diciembre de 2026. Incluye un portal web, Revenue en Databricks Apps, Atención en Microsoft Foundry y un MCP externo de lectura, con datos sintéticos reproducibles.

**Estado actualizado — 27/11/2026:** el [portal web ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/) invoca ambos agentes **a través de Unity Gateway**: Revenue en Databricks Apps y Atención en Foundry detrás de un adaptador MCP. Los recursos Azure comparten **`rg-databricks`** con el workspace `wsmvp`. El detalle de endpoints, identidades y pruebas está integrado a continuación y en el [informe de despliegue](docs/Despliegue_Azure_verificado.md).

**Accesos rápidos:** [abrir portal ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/) · [endpoints y despliegue](#despliegue-azure-endpoints-y-estado-verificado) · [arquitectura draw.io ALTIA](docs/arquitectura/Arquitectura_demo_ALTIA.drawio) · [guion y script de las demos](docs/Guion_demos_Azure_Foundry.md) · [preparar el equipo](#1-preparar-el-equipo-local).

En el portal, pulsar **Conectar cuenta** con `mvp@antoniosolidqualitylearning.onmicrosoft.com`, el operador inicialmente autorizado. Revenue genera el informe y Atención permite probar reservas y descargar evidencias. No hace falta instalar herramientas en el navegador del presentador. El inicio de sesión interactivo/MFA debe comprobarse antes de presentar; las pruebas autenticadas de API usan la sesión Azure CLI del operador.

El [diagrama editable](docs/arquitectura/README.md) incluye tres pestañas: arquitectura y flujos; identidades, operación y endpoints; portal ALTIA y autenticación. Utiliza colores y logotipo ALTIA con los iconos originales de servicios de la biblioteca Azure de draw.io. También hay vistas previas en PNG.

## Despliegue Azure: endpoints y estado verificado

Estado del **27/11/2026**: el portal ALTIA invoca ambos agentes **exclusivamente a través de servicios MCP de Unity Gateway**. Revenue se ejecuta como agente Python con servidor propio dentro de Databricks Apps; Atención permanece en Microsoft Foundry detrás de un adaptador MCP en Azure Container Apps. El LLM y el MCP de condiciones mantienen sus llamadas gobernadas por Gateway.

Este documento sustituye el [despliegue inicial con dos agentes Foundry y portal directo](docs/historico/Despliegue_Azure_inicial_2026-11-27.md). Los resultados de ese despliegue se conservan como históricos, sin confundirlos con las pruebas de la arquitectura actual.

### El portal entra por Gateway y distingue las dos plataformas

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

### Endpoints y objetos que se muestran en Databricks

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

### Recursos e identidades desplegados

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

### Evidencias de la migración y controles

| Comprobación | Resultado |
|---|---|
| Portal local | **25 pruebas PASS**: JWT, validación, límites, cliente MCP real ASGI, ruta exclusiva Gateway y denegación MCP dentro de HTTP200. |
| Adaptador Atención local | **20 pruebas PASS**: MCP real, bearer, Host/Origin, payload, secretos, sesiones y arranque SDK. |
| Revenue App local | **8 pruebas PASS**: contrato, identidad de App, errores y protocolo MCP. |
| Dependencias | `pip check` sin incompatibilidades en `.venv`. |
| Interfaz publicada | Escritorio y móvil de 390 px verificados sin excepciones JavaScript ni desbordamiento horizontal móvil; redirección real a Entra correcta. `.local/portal/live-browser-check.json`. |
| Revenue App directo | **6/6 PASS**: autenticación, protocolo y análisis real SQL/LLM con cifras recalculadas. Portal directo a la App rechazado HTTP401. Evidencia `.local/hybrid/revenue/smoke.json`. |
| Adaptador directo | **7/7 PASS**: salud, bearer, único tool y dos llamadas reales a Foundry; ambas sesiones detenidas. Evidencia `.local/hybrid/atencion-adapter/smoke-20261127T125742Z.json`. |
| Portal híbrido completo | **14/14 PASS**, incluidas Revenue y dos reservas HTTP200, inexistente HTTP502 con `MCP_TOOL_ERROR`, autenticación y entradas inválidas. [Evidencia](runs/portal-20261127T131518Z/summary.json). |
| Descubrimiento por Gateway | Los dos MCP devuelven únicamente su herramienta autorizada, con IDs de respuesta observados. `.local/hybrid/discovery.json`. |
| Gobierno de Revenue | **PASS**: retirar `EXECUTE` bloquea el portal; restaurarlo permite una nueva ejecución HTTP200 en Databricks Apps. [Evidencia](runs/gateway-access-20261127T130822Z/summary.json). |
| Gobierno de Atención | **PASS**: denegación y ejecución positiva tras restaurar exactamente `EXECUTE`; el descubrimiento de Revenue sigue disponible durante la retirada. [Evidencia](runs/gateway-access-20261127T131129Z/summary.json). |
| Restricción de identidades | Roles finales del portal sin Consumer: `.local/hybrid/portal-roles-final.json`; permisos efectivos Revenue: `.local/hybrid/revenue/effective-grants.json`. |

Ambos ensayos terminaron con los permisos restaurados. La lectura final de servicios, conexiones, privilegios efectivos y ACL de Revenue App está en `.local/hybrid/governance-inventory.json`: el principal del portal ejecuta únicamente los dos servicios MCP de agentes, sin privilegios sobre los modelos, condiciones MCP o acceso directo a la App.

La prueba inicial de revocación identificó que Gateway devuelve el error MCP **`-32007` dentro de HTTP200**, indicando que el servicio no existe o el llamante no tiene acceso. Al retirar `EXECUTE` de un servicio existente, ese resultado demuestra la denegación. El portal lo transforma en **HTTP403 / `GATEWAY_ACCESS_DENIED`** y conserva `gateway_mcp_code=-32007`. La corrección está cubierta por una regresión de protocolo real; no se afirma que el Gateway haya emitido HTTP403 en ese caso.

El script [test_gateway_access_remote.py](tools/test_gateway_access_remote.py) comprueba acceso inicial, retira únicamente `EXECUTE` del principal del portal sobre un servicio, prueba la denegación, restaura el permiso en `finally`, verifica la lectura posterior y ejecuta una llamada positiva a través del portal. Se ejecuta en una ventana exclusiva de ensayo; no modifica otros principales ni privilegios. Cada ensayo conserva su resumen en `runs/gateway-access-*/`.

Las respuestas y pruebas se guardan en `runs/` y `.local/hybrid/`, excluidos de Git. No contienen tokens ni secretos. Los logs de aplicación registran identificadores y estados; no registran prompts o borradores. La instrumentación de plataformas dependientes mantiene sus propias políticas de registro.

### Operación, reproducción y límites explícitos

- [Parada y arranque para ahorrar entre demos](docs/Parar_y_arrancar_demo.md): `tools/Control-Demo.ps1`, con consulta de estado, simulación y restauración del estado anterior; warehouse compartido opcional.
- [Portal](services/demo-portal/README.md) y [su infraestructura](deployment/portal/README.md).
- [Revenue en Databricks Apps](services/revenue-databricks/README.md), [despliegue](tools/deploy_revenue_app.py).
- [Adaptador Atención](services/atencion-agent-mcp/README.md), [infraestructura](deployment/atencion-agent-mcp/README.md).
- [Principales y registro de servicios](tools/configure_hybrid_gateway.py), [aceptación del portal](tools/test_portal_remote.py).
- [Guion de la demo híbrida](docs/Guion_demos_Azure_Foundry.md) y [draw.io editable de tres pestañas](docs/arquitectura/Arquitectura_demo_ALTIA.drawio).

El proyecto local conserva `.venv` Python3.12; los requisitos de cada nuevo servicio están fijados en su carpeta. El agente Atención conserva su runtime Foundry Python3.13. Revenue normaliza el host sin esquema que inyecta Databricks Apps antes de utilizar la autenticación del SDK.

Cada invocación de Atención abre una sesión independiente y el adaptador solicita su parada, incluso ante error. `session_cleanup` indica el resultado de mejor esfuerzo. **Revenue App permanece activa**: `not_applicable` indica ausencia de sesión Foundry, no parada del cómputo de Databricks Apps. Portal y adaptador escalan a cero; el arranque en frío puede aumentar la latencia. Los límites del portal son por réplica, no una cuota distribuida.

La definición anterior de Revenue en Foundry se conserva como legado fuera del recorrido activo y con sus sesiones de ensayo detenidas; el portal actual no puede invocarla. No se ha borrado para preservar la posibilidad de recuperación. Los scripts de prueba directa antiguos y sus resultados siguen disponibles para la arquitectura inicial.

Los secretos OAuth iniciales caducan el **4/12/2026, aproximadamente 10:11–10:13 de Madrid**; los nuevos del portal y de la conexión Revenue caducan ese día aproximadamente **13:49–13:51 de Madrid**. Rotar antes de esa fecha: actualizar el secreto de Key Vault y la revisión del portal, o la conexión UC según corresponda. Las credenciales del runtime Revenue App las gestiona Databricks. La rotación completa todavía no se ha ensayado.

La carga real del portal en escritorio y móvil y la redirección Entra están verificadas en Chromium. **No se completó el login interactivo/MFA del presentador**; las pruebas de API usan un token delegado obtenido con su sesión Azure CLI existente. Comprobar el login en el navegador de presentación antes de la demo.

El operador sigue sin permiso de lectura de `system.ai_gateway.usage`: no se afirma haber correlacionado esa tabla ni calculado todos los costes. La evidencia combina respuestas de Gateway con IDs observados y logs de ejecución. La evaluación generativa gestionada de Foundry sigue sin deployment evaluador; las pruebas deterministas y llamadas reales no acreditan cualquier futura respuesta del modelo. Tampoco se ha realizado carga sostenida, prueba de disponibilidad prolongada o rollback completo de esta migración.

**No eliminar `rg-databricks` para retirar la demo**: contiene el workspace existente y otros recursos compartidos.


## Qué demuestra cada recorrido

| Recorrido | Acciones | Control de Databricks |
|---|---|---|
| Revenue | El portal invoca el agente de Databricks Apps; este consulta y valida agregados y pide un análisis al modelo. | Unity Gateway autoriza la entrada mediante `revenue_agent_mcp` y la inferencia mediante `revenue_llm`; SQL Warehouse y Unity Catalog protegen los datos. |
| Atención | El portal invoca el adaptador MCP del agente Foundry; este recupera condiciones y genera un borrador. | Unity Gateway autoriza `atencion_agent_mcp`, `condiciones_mcp` y `atencion_llm` con identidades separadas; el backend de condiciones usa su propia identidad SQL. |
| Operación | Revisa actividad, costes estimados, límites y evidencias del ensayo. | Servicios, permisos, tablas de sistema y controles disponibles en el workspace. |

El portal entra por los servicios MCP de Unity Gateway. Revenue se ejecuta dentro de Databricks Apps y Atención fuera de Databricks, en Foundry. **La consulta SQL directa de Revenue no pasa por Unity Gateway**: utiliza Unity Catalog y el warehouse. Atención no modifica reservas ni comprueba disponibilidad o la diferencia final de tarifa. Revenue propone comprobaciones; no cambia precios.

Los datos representan tres hoteles ficticios. Las semanas de captación son **16–22 y 23–29 de noviembre de 2026**, con EUR como moneda del escenario. Reservas futuras e ingresos realizados se analizan por separado.

## Estructura y documentos

| Ruta | Contenido |
|---|---|
| [notebooks/](notebooks/) | Notebooks 00–03 para instalación, carga, vistas y observabilidad. |
| [demo_unity_gateway/](demo_unity_gateway/) | Clientes Python, backend MCP, lanzadores PowerShell, configuración de ejemplo y pruebas. |
| [docs/Guia_despliegue_Databricks_Unity_Gateway.md](docs/Guia_despliegue_Databricks_Unity_Gateway.md) | Procedimiento completo, permisos, servicios y criterios de aceptación. |
| [docs/Anexo_carga_datos_demo_Mallorca.md](docs/Anexo_carga_datos_demo_Mallorca.md) | Diseño y código de la carga reproducible. |
| [docs/Anexo_instalador_modelo_hotelero.md](docs/Anexo_instalador_modelo_hotelero.md) | Comportamiento y precauciones del instalador fijado. |
| [docs/Anexo_MCP_externo_Unity_Gateway.md](docs/Anexo_MCP_externo_Unity_Gateway.md) | Integración MCP y configuración del servicio. |
| [docs/Guion_demos_Azure_Foundry.md](docs/Guion_demos_Azure_Foundry.md) | Guion de presentación, comandos por caso, evidencias y cierre de sesiones Foundry. |
| [docs/LEEME_ejecutar_demos.md](docs/LEEME_ejecutar_demos.md) | Referencia complementaria de los clientes locales. |
| [demo_unity_gateway/proxy/](demo_unity_gateway/proxy/) | Ejemplo Caddy e instrucciones para publicar el MCP con TLS y autenticación. |
| [tools/generar_notebook_observabilidad.py](tools/generar_notebook_observabilidad.py) | Generador del notebook 03. |
| [runs/README.md](runs/README.md) | Convención de registros locales por fecha UTC; sus resultados no se versionan. |

## 1. Preparar el equipo local

Los apartados 1–9 siguientes describen la instalación base y los clientes locales de desarrollo. El recorrido publicado del portal híbrido se reproduce con los proyectos de `services/`, sus despliegues y el [guion actual](docs/Guion_demos_Azure_Foundry.md). Los clientes locales directos no sustituyen la prueba Portal → Gateway → Agente.

**Publicación Azure del 27/11/2026:** la configuración corresponde a `wsmvp`, en `rg-databricks` (`westeurope`). Véanse el [despliegue Foundry](deployment/foundry/revenue/README.md), el [despliegue MCP](deployment/mcp/README.md) y los [resultados verificados](docs/Despliegue_Azure_verificado.md). La [propuesta original](docs/Propuesta_Azure_Foundry.md) se conserva como antecedente.

Se ha creado también un entorno aislado en `.venv` dentro de este repositorio, excluido de Git. Para reproducirlo y usarlo explícitamente desde la raíz:

~~~powershell
.\demo_unity_gateway\preparar_entorno.ps1 -EnvironmentDirectory (Join-Path (Get-Location) '.venv') -WithTests
$DemoPython = Join-Path (Get-Location) '.venv\Scripts\python.exe'
& $DemoPython -m pip check
.\demo_unity_gateway\Ejecutar-demo.ps1 -PythonExecutable $DemoPython -Accion Offline
& $DemoPython -B -m unittest discover -s .\demo_unity_gateway\tests -v
~~~

El parámetro `-PythonExecutable` permite utilizar este entorno en cualquier acción del lanzador. Sin ese parámetro, se conserva el entorno externo descrito a continuación.

Todos los comandos de este README se ejecutan desde la raíz del repositorio:

~~~powershell
Set-Location 'C:\repos-garage\databricks-unity-gateway-demo'
$DemoPython = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
~~~

Requisitos locales:

- Windows y PowerShell para los lanzadores incluidos; Python **3.12**.
- Azure CLI y una sesión autorizada para operar Azure/Foundry o utilizar `azure-cli-user`; azd y su extensión de agentes para invocar los agentes publicados.
- Acceso HTTPS al workspace; al preparar dependencias, acceso al repositorio de paquetes autorizado.
- Para servir MCP, un alojamiento estable con DNS, TLS y conectividad al warehouse. El portátil y un proceso en localhost no constituyen por sí solos ese alojamiento.

Los comandos siguientes usan el entorno **`.venv` del repositorio**. El lanzador también conserva como opción histórica el entorno externo `%LOCALAPPDATA%\ALTIA\MallorcaUnityGateway\.venv`; indicar `-PythonExecutable $DemoPython` selecciona el entorno del repositorio. Se utiliza sin activarlo:

~~~powershell
& $DemoPython --version
& $DemoPython -m pip check
~~~

En otro equipo, o para instalar las dependencias del proyecto:

~~~powershell
.\demo_unity_gateway\preparar_entorno.ps1 -EnvironmentDirectory (Join-Path (Get-Location) '.venv') -WithTests
~~~

El script usa `py -3.12`, reutiliza un entorno existente compatible y ejecuta `pip check`. Si el lanzador no encuentra Python:

~~~powershell
$Python312 = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
.\demo_unity_gateway\preparar_entorno.ps1 -PythonExecutable $Python312 -EnvironmentDirectory (Join-Path (Get-Location) '.venv') -WithTests
~~~

No es necesario instalar Spark localmente: los notebooks de datos se ejecutan en Databricks. [requirements.txt](demo_unity_gateway/requirements.txt) fija las dependencias directas; [requirements-dev.txt](demo_unity_gateway/requirements-dev.txt) añade `nbformat`. El [lock de Windows/Python 3.12](demo_unity_gateway/requirements-lock-windows-py312.txt) conserva las versiones resueltas del entorno ensayado. No utilizar ese lock como receta de Linux.

## 2. Comprobar los contratos sin conexión

~~~powershell
.\demo_unity_gateway\Ejecutar-demo.ps1 -PythonExecutable $DemoPython -Accion Offline
& $DemoPython .\demo_unity_gateway\check_booking_mcp.py --offline
& $DemoPython .\demo_unity_gateway\booking_mcp.py --offline
& $DemoPython .\demo_unity_gateway\prueba_limites.py --offline
& $DemoPython -B -m unittest discover -s .\demo_unity_gateway\tests -v
~~~

La acción `Offline` del lanzador ejecuta Revenue y Atención; los tres comandos siguientes cubren herramienta, backend y plan de límites. Muestran solicitudes y datos sintéticos locales: **no ejecutan SQL, MCP ni inferencia remotos, ni generan una respuesta ficticia del modelo**. Las pruebas usan datos y respuestas controlados.

Los scripts pueden cargar la configuración local incluso en modo offline. Un `MALLORCA_SOURCE_ENV` inexistente o una configuración inválida puede detenerlos antes de la prueba; corregir ese origen, no introducir credenciales para el modo offline.

## 3. Configurar autenticación sin mezclar identidades

La plantilla es [demo_unity_gateway/.env.example](demo_unity_gateway/.env.example). Los scripts leen el entorno del proceso y, si existe, `demo_unity_gateway/.env`. **No sobrescribir la configuración local conservada al mover el proyecto.** En una instalación nueva se puede copiar la plantilla únicamente si no existe:

~~~powershell
if (-not (Test-Path -LiteralPath '.\demo_unity_gateway\.env')) {
    Copy-Item -LiteralPath '.\demo_unity_gateway\.env.example' -Destination '.\demo_unity_gateway\.env'
}
~~~

Inyectar secretos mediante el mecanismo corporativo autorizado. No incluirlos en comandos de ejemplo, notebooks, documentación, registros o commits. `.env` es local y está excluido de Git.

### Preparación con sesión Azure de usuario

`MALLORCA_AUTH_MODE=azure-cli-user` permite preparar y comprobar funcionalidad con una sesión de usuario autorizada. Requiere `MALLORCA_AZURE_TENANT_ID` y Azure CLI:

~~~powershell
$env:MALLORCA_AUTH_MODE = 'azure-cli-user'
$env:MALLORCA_AZURE_TENANT_ID = '<tenant-del-workspace>'
az login --tenant $env:MALLORCA_AZURE_TENANT_ID
~~~

Sustituir el marcador antes de ejecutar. Si ya se dispone de una sesión y configuración válidas, no es necesario repetir el inicio de sesión.

El modo usuario puede reutilizar infraestructura desde un archivo externo mediante `MALLORCA_SOURCE_ENV`. [auth_runtime.py](demo_unity_gateway/auth_runtime.py) lee únicamente:

- `DATABRICKS_SERVER_HOSTNAME`: hostname Azure Databricks o su origen HTTPS.
- `DATABRICKS_HTTP_PATH`: `/sql/1.0/warehouses/<id-hexadecimal-de-16-caracteres>`.

Los transforma en los hosts de los tres roles, el ID de warehouse de Revenue y el HTTP path del backend. **No importa secretos, catálogos ni identidades del origen y no modifica ese archivo.** También se pueden configurar directamente las variables por rol.

La prioridad es **entorno del proceso → archivo local → mapeo del origen**. Los valores explícitos, incluso vacíos o marcadores de la plantilla, impiden que el mapeo los sustituya: al usar `MALLORCA_SOURCE_ENV`, omitir las variables de host/warehouse que se quiera heredar.

El proveedor de usuario renueva tokens en memoria. **Un usuario compartido no demuestra aislamiento entre asistentes** y no habilita el tramo de prueba de límites entre identidades.

### Ensayo con OAuth M2M

El modo predeterminado es `oauth-m2m`. Para el recorrido de aislamiento, crear tres service principals, asignarlos al workspace y configurar sus permisos y secretos por separado:

| Rol | Variables reales | Ámbitos de API y recursos |
|---|---|---|
| Revenue | `REVENUE_DB_HOST`, `REVENUE_DB_CLIENT_ID`, `REVENUE_DB_CLIENT_SECRET`, `REVENUE_SQL_WAREHOUSE_ID`, `REVENUE_MODEL_SERVICE`. | OAuth `sql` y `ai-gateway`; dos vistas y su Model Service. |
| Atención | `AGENT_DB_HOST`, `AGENT_DB_CLIENT_ID`, `AGENT_DB_CLIENT_SECRET`, `MCP_SERVICE_NAME`, `ATENCION_MODEL_SERVICE`, `DEMO_BOOKING_ID`. | OAuth `ai-gateway`; su Model Service y el servicio MCP. |
| Backend MCP | `BACKEND_DB_HOST`, `BACKEND_DB_CLIENT_ID`, `BACKEND_DB_CLIENT_SECRET`, `BACKEND_SQL_HTTP_PATH`, `BOOKING_CATALOG`. | OAuth `sql`; solo la vista de condiciones y el warehouse. |
| Alojamiento MCP | `MCP_PUBLIC_HOST`, `MCP_BIND_HOST`. | DNS público del proxy y dirección privada del backend. |
| Proxy | `MCP_PROVIDER_BEARER`. | Credencial dedicada Gateway→MCP; distinta de los secretos OAuth. |

Los client IDs son application IDs. Un PAT no es un secreto OAuth. Los hosts son orígenes HTTPS sin rutas; el ID de warehouse y el HTTP path son parámetros diferentes. Mantener `MALLORCA_CATALOG` y `BOOKING_CATALOG` en `mallorca_hospitality`: los notebooks del recorrido usan ese destino fijo.

Una vez preparadas las tres identidades:

~~~powershell
$env:MALLORCA_AUTH_MODE = 'oauth-m2m'
~~~

## 4. Preparar Databricks y sus permisos

Requisitos del workspace:

- Unity Catalog y almacenamiento administrado aprobado. En Azure, workspace compatible con UC; confirmar edición, nube y región según la guía.
- Notebook Python/Spark con acceso a UC. Serverless actual o DBR **17.3 LTS o posterior** es la recomendación del recorrido; la disponibilidad de una función concreta no constituye un mínimo universal del instalador.
- SQL Warehouse accesible por los clientes y el backend, con `CAN USE`. No hace falta un Warehouse para ejecutar el notebook instalador.
- Unity Gateway y un modelo de destino habilitados en la región.
- Lectura autorizada de `system.ai_gateway` y `system.billing` para el operador.
- Conectividad del notebook a GitHub, de los clientes al workspace y del plano correspondiente de Databricks al MCP externo.

El administrador prepara `mallorca_hospitality` y los esquemas `demo_public`, `ai` y `observability`. La [guía de despliegue](docs/Guia_despliegue_Databricks_Unity_Gateway.md) contiene los permisos y SQL concretos.

| Identidad | Acceso mínimo del recorrido |
|---|---|
| Instalador | Uso del catálogo, creación de esquemas y facultades sobre tablas, restricciones, etiquetas y volúmenes que instala. |
| Preparador de datos | Uso y creación de tablas/vistas en `demo_public`; lectura de fuentes y modificación de las cuatro tablas que carga. |
| Configurador de IA | Uso de catálogo/esquema, creación de servicios y acceso al modelo; permisos de conexión para registrar el MCP. |
| Revenue | Lectura de `booking_weekly` y `performance_daily`, uso de padres, `CAN USE` del warehouse y ejecución de `revenue_llm`. |
| Atención | Uso de padres y ejecución de `atencion_llm` y `condiciones_mcp`. No necesita SQL directo ni `USE CONNECTION`. |
| Backend MCP | Lectura de `booking_conditions`, uso de padres y `CAN USE` del warehouse. |
| Operador | Lectura de los registros y facturación necesarios; administración de los controles que deba preparar. |

Los ámbitos OAuth y los permisos de Unity Catalog cumplen funciones distintas; hacen falta ambos. Crear un esquema con otra identidad no concede automáticamente al preparador permisos para crear objetos dentro de él.

### Ejecutar los notebooks en orden

Importar desde **Workspace → Import**. Los archivos no contienen resultados de una ejecución remota:

| Notebook | Acción y aceptación |
|---|---|
| [00_instalar_modelo_hotelero.ipynb](notebooks/00_instalar_modelo_hotelero.ipynb) | Instala el MVM completo: 87 tablas en nueve dominios y diez muestras estructurales por tabla, sin LLM. Revisar logs y cero fallos relevantes; el estado del job por sí solo no basta. |
| [01_cargar_datos_demo.ipynb](notebooks/01_cargar_datos_demo.ipynb) | Carga propia por MERGE: 444 reservas Revenue, 2 Atención, 6 políticas, 6 planes y 42 observaciones de rendimiento. Conserva muestras y reutiliza mapeos. |
| [02_publicar_vistas_demo.ipynb](notebooks/02_publicar_vistas_demo.ipynb) | Publica tres vistas y comprueba relaciones, vigencia, 12 agregados, 42 observaciones, 2 casos de Atención y totales. |
| [03_observar_uso_y_costes.ipynb](notebooks/03_observar_uso_y_costes.ipynb) | Después del ensayo: consultas de lectura para el operador. Configurar workspace e intervalo UTC. |

**El 00 se utiliza una sola vez sobre un catálogo sin tablas de dominio.** Su protección rechaza reinstalaciones. El código de origen contiene sustitución de tablas: no saltarse ese control para repetir un ensayo. El 01 puede repetirse; se detiene ante colisiones, esquemas incompatibles o datos ajenos en sus mapeos. Los MERGE son transacciones individuales, no una transacción global.

El instalador fija el commit `86ec898750bde396548c19b798237899a7b8cfd6` tanto en código como en `source_ref`. La ruta base usa `include_metrics=false`; las vistas de esta demo calculan sus ratios como cocientes de totales.

### Crear los servicios de modelo

En `mallorca_hospitality.ai`, crear dos Model Services con un destino habilitado:

- `mallorca_hospitality.ai.revenue_llm`.
- `mallorca_hospitality.ai.atencion_llm`.

Conceder ejecución a cada identidad sobre su servicio y uso de sus padres. No sustituir estas rutas de Unity Gateway por endpoints legacy: los clientes utilizan `/ai-gateway/mlflow/v1/chat/completions`. No usar `ai_query` para reproducir la prueba HTTP de controles de estos servicios personalizados.

## 5. Comprobar la conexión de preparación

Esta comprobación concreta utiliza **`azure-cli-user`**; no es una prueba genérica M2M:

~~~powershell
.\demo_unity_gateway\Ejecutar-demo.ps1 -PythonExecutable $DemoPython -Accion Comprobar
~~~

Lee metadatos y ejecuta `SELECT 1`; no instala tablas, crea servicios ni cambia permisos. Sin una comprobación estricta de recursos puede terminar correctamente aunque todavía falte la demo.

Para exigir también la presencia de sus recursos, desde una sesión configurada en modo usuario:

~~~powershell
& $DemoPython .\demo_unity_gateway\comprobar_conexion.py --require-demo-resources
~~~

Devuelve código 2 si faltan recursos. Que estén disponibles por API tampoco demuestra que sus resultados sean correctos. En modo M2M, verificar cada identidad mediante los clientes correspondientes.

## 6. Ejecutar Revenue y guardar evidencias

Para invocar Revenue publicado en Databricks Apps a través del portal y Unity Gateway, seguir el [guion de demos](docs/Guion_demos_Azure_Foundry.md). Los comandos siguientes ejecutan el cliente desde el equipo local hacia Databricks y requieren su configuración OAuth o de usuario.

Crear una carpeta por ejecución siguiendo [runs/README.md](runs/README.md):

~~~powershell
$RunStamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssfffZ')
$RunDir = Join-Path '.\runs' $RunStamp
New-Item -ItemType Directory -Path $RunDir -ErrorAction Stop | Out-Null
& $DemoPython .\demo_unity_gateway\revenue_demo.py --output (Join-Path $RunDir 'revenue.json')
~~~

El cliente realiza dos consultas, verifica **12 agregados de reservas y 6 de rendimiento**, y solo entonces pide el análisis. Rechaza resultados truncados, esquemas distintos, filas faltantes y totales incorrectos. Los archivos `--output` deben ser nuevos; no sobrescriben evidencias.

Resultados esperados del escenario:

- Reservas captadas: **220 → 224**; valor reservado: **132.000 → 134.400 EUR**.
- Hotel Bahía, canal OTA: **60 → 45 reservas**.
- Por separado, ocupación de Bahía: **80 % → 70 %**; ingreso semanal realizado: **112.000 → 98.000 EUR**.

Estos números no demuestran causas comerciales ni beneficios atribuibles a la IA. Para una ejecución sin archivo de salida también existe `.\demo_unity_gateway\Ejecutar-demo.ps1 -PythonExecutable $DemoPython -Accion Revenue`.

## 7. Publicar MCP y ejecutar Atención

El MCP actual ya está publicado en Container Apps y registrado en Unity Gateway. El [guion de demos](docs/Guion_demos_Azure_Foundry.md) utiliza ese despliegue; su infraestructura está en [deployment/mcp](deployment/mcp/README.md). El procedimiento manual siguiente queda como alternativa para otro alojamiento.

### Preparar un alojamiento externo alternativo

Instalar las dependencias en el host elegido y configurar allí las variables del **backend**, no las credenciales de Atención. El proceso interno se inicia con:

~~~powershell
& $DemoPython .\demo_unity_gateway\booking_mcp.py
~~~

Este comando mantiene el servidor en ejecución. Por defecto escucha en `127.0.0.1:8000/mcp`. Requiere un proxy HTTPS estable que autentique cada solicitud mediante un bearer dedicado. La URL externa será `https://<MCP_PUBLIC_HOST>/mcp`, accesible desde Databricks; `localhost` del portátil no sirve como destino del Gateway.

Seguir [proxy/README.md](demo_unity_gateway/proxy/README.md): proxy y backend comparten host/espacio de red con loopback, o utilizan una IPv4 privada concreta y reglas de acceso. El backend no implementa por sí mismo autenticación bearer. El Caddyfile es un ejemplo pendiente de validar en el alojamiento real, no un servicio ya desplegado.

### Registrar y probar el servicio

1. Verificar TLS, transporte Streamable HTTP, rechazo de llamadas sin bearer y acceso del backend al warehouse.
2. Registrar la conexión HTTP y crear `mallorca_hospitality.ai.condiciones_mcp` en Unity Gateway.
3. Seleccionar únicamente `get_booking_conditions` y conceder ejecución a Atención.
4. Probar por la URL del Gateway, no directamente contra el proveedor:

~~~powershell
& $DemoPython .\demo_unity_gateway\check_booking_mcp.py --booking-id 900020001
~~~

Son tres credenciales independientes: Atención→Databricks, Gateway→MCP y MCP→SQL. El acceso a MCP no transmite automáticamente una identidad de huésped al warehouse.

### Ejecutar los casos completos

~~~powershell
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 900020001 --request 'Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?'
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 900020002 --request 'Quiero cambiar las fechas de mi estancia. ¿Puedo hacerlo?'
~~~

La reserva flexible es `MBM-ATT-0001`; la restrictiva, `MBM-ATT-0002`. La aplicación recupera condiciones, valida la respuesta y genera un borrador. La política flexible tiene comisión de modificación de ejemplo de 0 EUR; quedan pendientes disponibilidad y diferencia de tarifa.

Comprobar también un ID inexistente: debe fallar la recuperación y no llamarse al modelo.

~~~powershell
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 999999999 --request 'Quiero cambiar las fechas.'
~~~

Atención y la herramienta muestran su resultado en consola; no admiten `--output`. Para guardar su salida, utilizar el procedimiento de [registros del ensayo](runs/README.md) y revisar el contenido antes de compartirlo.

## 8. Ensayar controles, consumo y costes

Con un operador autorizado, configurar previamente los permisos, el ámbito del límite de Revenue y el presupuesto que se mostrará. La [sección 9.4 de la guía](docs/Guia_despliegue_Databricks_Unity_Gateway.md#94-configurar-un-límite-bajo-únicamente-en-revenue) propone **3 solicitudes por minuto (QPM) para el principal Revenue en `revenue_llm`**, y un ámbito independiente holgado para Atención, por ejemplo **30 QPM para su principal**. Guardar y releer la configuración efectiva, y revisar límites de grupo, servicio, proveedor o presupuesto que puedan interferir. `demo_unity_gateway/prueba_limites.py` **no crea ni cambia esos controles**. La herramienta de despliegue `tools/test_gateway_limits_remote.py` sí aplica límites temporales y restaura los anteriores; su uso está separado como tramo opcional en el [guion](docs/Guion_demos_Azure_Foundry.md).

La prueba de límites requiere `oauth-m2m`, dos client IDs distintos y dos servicios distintos en el mismo workspace. Rechaza el modo usuario compartido:

~~~powershell
& $DemoPython .\demo_unity_gateway\prueba_limites.py --offline
& $DemoPython .\demo_unity_gateway\prueba_limites.py --output (Join-Path $RunDir 'limites.json')
~~~

Envía como máximo **12 solicitudes pequeñas**, sin reintentos automáticos. Deja de iniciar llamadas al superar su ventana de 55 segundos; OAuth y los timeouts por operación pueden prolongar el cierre. Se detiene antes si observa un 429 de Revenue y una respuesta correcta posterior de Atención. Código 0 significa que observó esa secuencia; código 2 significa evidencia insuficiente o fallo.

**Un 429 no demuestra por sí solo que actuó el control del Gateway**: contrastar configuración y registros, pues puede proceder del proveedor. No prometer una petición concreta rechazada ni repetir la prueba continuamente para forzarla.

En el notebook 03 configurar:

- `workspace_id`: ID numérico real.
- `start_utc` y `end_utc`: intervalo con zona; fin exclusivo para uso, máximo 31 días.
- `run_id`: opcional, para el detalle de llamadas a modelos.

El notebook consulta modelos y MCP por separado. Tokens y coste de inferencia no son una medida universal de todas las herramientas. La estimación económica utiliza **precio de lista en USD y días completos**: no es una factura, no refleja necesariamente descuentos y no calcula el coste exacto de cada petición. Los importes hoteleros en EUR son otra magnitud.

Preparar las evidencias con antelación por el retraso de las tablas de sistema:

- **E1:** Revenue limitado, respuesta del cliente y configuración aplicada.
- **E2:** inferencia correcta, con contenido únicamente si se habilitó su registro.
- **E3:** llamada MCP y evidencias disponibles de herramienta.

El `run_id` lo genera la aplicación; no es un request ID oficial ni garantiza una traza distribuida. Verificar la persistencia de etiquetas MCP en el ensayo. El presupuesto tiene un ámbito y un periodo; no representa un tope exacto al gasto total del workspace. No se genera gasto artificial para agotarlo.

## 9. Verificar cambios y trabajar con Git

Git está instalado en este equipo, pero puede no estar en el PATH de una sesión ya abierta. Los comandos siguientes utilizan su ejecutable; ajustar la ruta si la instalación es distinta.

~~~powershell
$Git = Join-Path $env:ProgramFiles 'Git\cmd\git.exe'
& $DemoPython -m pip check
& $DemoPython -B -m unittest discover -s .\demo_unity_gateway\tests -v
& $Git diff --check
& $Git status --short
~~~

La verificación local del **26/11/2026**, tras el traslado del repositorio, completó **101 pruebas sin fallos**, el lanzador offline, la compilación Python y la validación de los cuatro notebooks con `nbformat`. Las pruebas cubren seed, contratos, validación de respuestas, errores, autenticación simulada y comportamiento de límites. **No sustituyen** ejecutar los notebooks Spark, comprobar permisos, publicar MCP y ensayar las llamadas reales.

Para trabajar en un cambio:

~~~powershell
& $Git switch -c cambio/descripcion-breve
# Editar los archivos y ejecutar las comprobaciones anteriores.
& $Git diff
& $Git add -- README.md docs notebooks demo_unity_gateway tools runs/README.md .gitignore
& $Git diff --cached --stat
& $Git diff --cached
& $Git commit -m "Describe el cambio y su resultado"
~~~

Revisar lo preparado antes del commit. `.env`, `.local/`, cachés y el contenido de `runs/` —salvo su README— permanecen fuera del historial. No añadir esos archivos con `git add -f`.

Conservar las comprobaciones y la atribución del notebook 00 al actualizarlo. El notebook 01 mantiene el código del anexo de carga: si cambia el seed, actualizar ambos y sus pruebas. Si cambia el contrato de las vistas, revisar también clientes y resultados esperados. El generador de observabilidad debe mantenerse alineado con el notebook 03.

## 10. Preparar la siguiente presentación sobre el despliegue existente

Los recursos, las identidades y los recorridos remotos ya se verificaron el **27/11/2026**. Para una nueva sesión, utilizar el [guion de demos y comandos](docs/Guion_demos_Azure_Foundry.md): comprobar autenticación y vigencia de secretos, invocar los agentes, conservar las nuevas evidencias y detener únicamente las sesiones del ensayo.

Los resultados anteriores son evidencia fechada, no una comprobación de disponibilidad futura. La correlación con registros internos de Gateway y la evaluación generativa gestionada siguen pendientes por las limitaciones documentadas arriba. El análisis de costes y la verificación de presupuesto tampoco se presentan como completados. Los secretos del ensayo caducan el **4/12/2026**; la siguiente presentación debe realizarse con credenciales vigentes.

## Autoría, procedencia y licencia

La preparación del escenario, integración de clientes y herramientas, notebooks específicos y documentación corresponde a la demo de **ALTIA**.

El notebook 00 incorpora código de **Databricks, Inc.**, del repositorio [lakehouse-industry-data-models](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/tree/86ec898750bde396548c19b798237899a7b8cfd6), commit `86ec898750bde396548c19b798237899a7b8cfd6`. Su cabecera identifica las adaptaciones del evento. El modelo utilizado es [Travel & Hospitality v2 MVM](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/tree/86ec898750bde396548c19b798237899a7b8cfd6/data-models/travel_hospitality/v2/mvm).

Se conservan la [licencia del material Databricks](demo_unity_gateway/vendor/LICENSE.md) y su [NOTICE](demo_unity_gateway/vendor/NOTICE.md). Consultar esos textos para sus condiciones de uso y redistribución; no se atribuye a este repositorio una licencia MIT o Apache que no consta.
