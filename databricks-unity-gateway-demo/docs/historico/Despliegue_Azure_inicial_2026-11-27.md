> Estado histórico anterior a la migración híbrida. Para el recorrido vigente ver [despliegue actual](../Despliegue_Azure_verificado.md).

# Agentes Foundry y MCP en el grupo de Databricks

Fecha del despliegue y comprobaciones: **27/11/2026**. Este documento sustituye el estado previo de la [propuesta](../Propuesta_Azure_Foundry.md). Los datos son sintéticos; Atención solo prepara borradores y Revenue no modifica precios.

## Los recursos comparten `rg-databricks`

Suscripción: `7ed24906-4255-4fb0-b9af-e5fea5237915`. Región de aplicación: `westeurope`. El workspace existente `wsmvp` permanece en su grupo original; no se ha desplegado en su grupo administrado por Databricks.

| Componente | Recurso |
|---|---|
| Workspace y SQL | `wsmvp`; warehouse `201bbfe6ad473483` |
| Microsoft Foundry | Cuenta `cog-47pfytwexb54e`, proyecto `mallorca-demo` |
| Agentes alojados | `revenue` versión 3, `atencion` versión 3; protocolo Invocations 2.0.0 |
| MCP | Container App `booking-mcp`, entorno `cae-mallorca-mcp` |
| Portal ALTIA | Container App `mallorca-demo-portal`, mismo entorno `cae-mallorca-mcp` |
| Identidad del portal | `id-mallorca-portal`; Consumer en el proyecto Foundry y AcrPull en ACR |
| Registro de imágenes | `mallorcamcpgpkxgdo2dxo7s.azurecr.io` |
| Secretos | `kv-mcp-gpkxgdo2dxo7s` |
| Identidad MCP | `id-mallorca-mcp` |
| Observabilidad Foundry | `appi-tgdqx4wcn6jc6`, `log-tgdqx4wcn6jc6` |
| Observabilidad MCP | `log-mallorca-mcp` |

```mermaid
flowchart LR
  U[Navegador con identidad Entra] --> P0[Container Apps: portal ALTIA y API]
  P0 -->|Identidad administrada| R[Foundry: Revenue]
  P0 -->|Identidad administrada| A[Foundry: Atención]
  R --> S[Databricks SQL + Unity Catalog]
  R --> G[Unity Gateway]
  A --> G
  G --> M[Model Services]
  G --> P[Container Apps: proxy MCP HTTPS]
  P --> B[Backend MCP en loopback]
  B --> S
  K[Key Vault] -. secreto individual .-> R
  K -. secreto individual .-> A
  K -. secretos backend y provider .-> P
```

La consulta SQL de Revenue no atraviesa Unity Gateway. La inferencia de ambos agentes conserva los Model Services de Databricks (`revenue_llm`, `atencion_llm`), con el modelo `llama-4-maverick`. Foundry aloja y autentica los agentes; este proyecto no tiene un despliegue de modelo Foundry. El MCP se publica por HTTPS con bearer y se consume a través del servicio `mallorca_hospitality.ai.condiciones_mcp`.

## La separación se aplica también a identidades y secretos

Cada agente usa su propia identidad administrada de Foundry para leer únicamente su secreto OAuth de Key Vault. Revenue, Atención y backend MCP usan tres service principals distintos en Databricks. El principal de Atención no tiene acceso SQL; Revenue y backend tienen permisos sobre sus vistas correspondientes.

La identidad de Container Apps solo puede leer `backend-db-client-secret` y `provider-bearer`. Ambos contenedores comparten esa identidad: la separación de variables entre proxy y backend no constituye una barrera frente a una intrusión de uno de ellos. Los secretos no están en Git ni en `azure.yaml`; la configuración local sensible está excluida y protegida por ACL.

Los secretos OAuth creados para este ensayo caducan el **4/12/2026**, aproximadamente a las **10:11–10:13, hora de Madrid**. Deben rotarse antes de esa fecha. Tras actualizar Key Vault, iniciar sesiones nuevas de Foundry para renovar su caché y verificar las nuevas revisiones de Container Apps. La rotación del bearer del provider debe coordinarse con la conexión MCP de Unity Gateway.

## Revenue publica cifras calculadas y Atención exige revisión humana

Las pruebas reales detectaron truncamiento y errores aritméticos en la narrativa de modelos. El código ahora exige `finish_reason=stop`. Revenue calcula las comparaciones con `Decimal` y genera por código el informe de reservas, valor reservado, ingresos, ocupación, ADR y RevPAR; el modelo solo propone comprobaciones cualitativas. Si esa parte incluye cifras o incumple el formato, se descarta explícitamente. Si el modelo falla, el informe numérico verificado sigue disponible y declara `model_completed=false`.

Esto valida la aritmética del escenario, no la veracidad de sus datos sintéticos ni todas las afirmaciones cualitativas posibles. Atención valida el contrato MCP y exige una respuesta completa del modelo, pero sus borradores siguen necesitando revisión humana.

## La ejecución se reproduce desde el repositorio

- [Proyecto Foundry](../../deployment/foundry/revenue/README.md): infraestructura Bicep, configuración azd y despliegue de ambos agentes.
- [Proyecto MCP](../../deployment/mcp/README.md): imagen por digest, infraestructura, secretos y pruebas del endpoint.
- [Adaptadores Foundry](../../deployment/foundry/revenue/src/hospitality-agents/README.md): contratos de invocación y dependencias fijadas.
- [Bootstrap Databricks](../../tools/deploy_databricks_demo.py): notebooks, identidades y servicios.
- [Pruebas Foundry](../../tools/test_foundry_remote.py), [aislamiento Databricks](../../tools/verify_databricks_remote.py) y [límites con restauración](../../tools/test_gateway_limits_remote.py).

El entorno local `.venv` usa Python 3.12. El adaptador tiene su entorno independiente de Python 3.13, igual que el runtime publicado, con dependencias fijadas en `uv.lock`. Los resultados reales se guardan en `runs/` y `.local/mcp/`, excluidos de Git; no se sustituyen por fixtures cuando falla un servicio remoto.

## Las pruebas cubren funcionalidad, aislamiento y recuperación

| Comprobación | Resultado y evidencia local |
|---|---|
| Núcleo Python | **110 pruebas PASS**: contratos, SQL, aritmética, auth, errores, MCP real ASGI y respuestas truncadas. |
| Adaptadores Foundry | **14 pruebas PASS**, incluido el SDK real de Invocations. |
| MCP/proxy local | **12 pruebas PASS**, incluido cliente MCP a través del proxy. |
| Herramientas de aceptación | **12 pruebas PASS**, incluida restauración con `etag` y cuotas int64 serializadas como texto. |
| Dependencias | `pip check` del entorno raíz y `uv pip check` del entorno Foundry correctos; 96 paquetes compatibles en este último. |
| Instalación Databricks | Notebooks 00–02 SUCCESS; job `743678158547697`. [Evidencia](../../runs/20261127T092708761005Z/databricks-bootstrap.json). |
| Foundry extremo a extremo, versiones 3 | **8/8 PASS**: ambos endpoints sin bearer 401; Revenue y las dos reservas 200; reserva inexistente 502 con `MCP_TOOL_ERROR`; dos entradas inválidas 400. [Evidencia final](../../runs/foundry-20261127T093812559069Z/summary.json). |
| Calidad de los tres resultados positivos | Informe numérico recalculado y borradores contrastados con condiciones reales del escenario. En la última pasada Revenue descartó su narrativa cualitativa y conservó el informe verificado; no se oculta esa degradación. [Revisión](../../runs/foundry-20261127T093812559069Z/quality-review.json). |
| Identidades Databricks | **7 comprobaciones PASS**, con consultas de control válidas antes de denegaciones cruzadas. [Evidencia](../../runs/20261127T092551107477Z/isolation.json). |
| MCP publicado y recuperación | **12 comprobaciones PASS** después de reiniciar la revisión: TLS, health/readiness, bearer ausente/incorrecto, Host/Origin, initialize/list, dos reservas, inexistente y concurrencia. [Evidencia](../../.local/mcp/smoke-after-restart.json). |
| Key Vault desde el contenedor | Backend/provider HTTP200; secretos Revenue/Atención HTTP403. [Evidencia](../../.local/mcp/vault-isolation.json). |
| Trazas persistidas de Foundry | **3/3 invocaciones positivas de las versiones 3** localizadas por ID exacto en Application Insights, con dependencias correlacionadas sin fallos. [Evidencia](../../runs/foundry-traces-20261127T094010590767Z/summary.json). |
| Límites y continuidad | Cinco solicitudes: Revenue 200, 200, 429 por QPS del modelo, 429 explícito por límite del principal; Atención 200 después. Configuraciones previas restauradas y verificadas. [Evidencia](../../runs/gateway-limits-20261127T093656303176Z/response-classification.json). |

Las 148 pruebas locales no se presentan como sustituto de las invocaciones remotas. Se preservan también las ejecuciones fallidas que dieron lugar a correcciones. La reserva inexistente reveló un error de clasificación: los grupos AnyIO envolvían `MCP_TOOL_ERROR` como error de transporte. El cliente ahora decodifica la respuesta después de cerrar esos grupos; la regresión usa protocolo MCP real y está incluida en las 110 pruebas.

La consulta de Application Insights proyecta únicamente metadatos operativos. En una prueba negativa el SDK registró `resultCode=0`/`success=true` pese al HTTP400 esperado; para validar códigos funcionales se usan las respuestas HTTP guardadas, no ese campo del SDK. El [inventario final de Azure](../../runs/foundry-20261127T093812559069Z/azure-resources.json) confirma los 13 recursos ARM dentro de `rg-databricks`.

Endpoints autenticados de Invocations:

- [Revenue](https://cog-47pfytwexb54e.services.ai.azure.com/api/projects/mallorca-demo/agents/revenue/endpoint/protocols/invocations?api-version=v1), cuerpo `{}`.
- [Atención](https://cog-47pfytwexb54e.services.ai.azure.com/api/projects/mallorca-demo/agents/atencion/endpoint/protocols/invocations?api-version=v1), cuerpo `{"booking_id":"900020001","request":"Quiero cambiar las fechas"}`.
- [MCP](https://booking-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp), transporte Streamable HTTP. El acceso de aplicación se hace mediante Unity Gateway; el bearer del provider se guarda en Key Vault.

La prueba de cuotas detectó la serialización REST de int64 como texto. Se corrigió la comparación, se recuperó la configuración original con comprobación de concurrencia y se repitió la transacción completa satisfactoriamente. La [recuperación](../../runs/gateway-limits-20261127T093506993045Z/recovery.json) queda conservada.

## El portal ALTIA permite ejecutar la demo desde el navegador

**URL:** [Laboratorio de agentes ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/). Pulsar **Conectar cuenta** con `mvp@antoniosolidqualitylearning.onmicrosoft.com`, operador inicialmente autorizado. Para habilitar otros participantes se añaden sus OID a la lista de la API y se vuelve a desplegar; pertenecer al tenant no concede acceso automáticamente.

Revenue muestra indicadores, tablas y el informe numérico validado. Atención ofrece los tres casos de reserva y permite escribir la petición; muestra condiciones, borrador sujeto a revisión y errores explícitos. Cada prueba permite descargar JSON con los IDs de correlación. La interfaz es adaptable a móvil y emplea logotipos originales y colores ALTIA.

| Configuración publicada | Valor |
|---|---|
| Recurso / región / grupo | `mallorca-demo-portal` / `westeurope` / `rg-databricks` |
| Revisión saludable | `mallorca-demo-portal--0000001` |
| Imagen inmutable | `mallorcamcpgpkxgdo2dxo7s.azurecr.io/demo-portal@sha256:a8242233fd7e7fff70479b2348ffb6c470fe9ed25ba75347e1fed653f12d1b57` |
| CPU, memoria y escala | 0,5 vCPU, 1 GiB, 0–2 réplicas; posible arranque en frío |
| Client ID SPA/API | `25eb0767-4539-4d2d-94bb-6ddf4b7ce071` |
| Scope delegado | `api://25eb0767-4539-4d2d-94bb-6ddf4b7ce071/access_as_user` |
| Identidad administrada | `id-mallorca-portal`, client ID `bd0368ea-e23b-432b-8b84-090f23ac3c9b` |
| API | `GET /api/me`, `POST /api/invoke/revenue`, `POST /api/invoke/atencion` |

El navegador usa MSAL con PKCE y tokens en `sessionStorage`. La API valida firma, vigencia, tenant, audiencia, scope, cliente y usuario. El registro de Entra es del tenant, no un recurso ARM del grupo. La identidad administrada de la API solo tiene `Foundry Agent Consumer` en el proyecto y `AcrPull` en el registro; no accede a Key Vault, SQL ni MCP directamente. Los agentes conservan sus identidades de Databricks. El inventario posterior al portal contiene **15 recursos ARM** en el grupo; el inventario de 13 anterior sigue siendo evidencia del despliegue base.

Cada llamada crea una sesión independiente de Foundry y solicita su parada al terminar, también cuando el agente devuelve un error. La respuesta incluye `session_cleanup`; el cierre es de mejor esfuerzo ante problemas de red. El portal no persiste conversaciones. Limita por réplica una petición activa por usuario, dos totales y seis por minuto y usuario; estos límites no constituyen una cuota distribuida.

Ver [implementación, dependencias y pruebas](../../services/demo-portal/README.md), [infraestructura reproducible](../../deployment/portal/README.md), [guion desde el navegador](../Guion_demos_Azure_Foundry.md) y [arquitectura editable de tres pestañas](../arquitectura/Arquitectura_demo_ALTIA.drawio).

El primer arranque detectó la ausencia de `aiohttp`, requerida por Azure Identity asíncrono. Se corrigió la imagen y se añadió una prueba del ciclo real de arranque. Las **24 pruebas locales del portal** y `pip check` pasan. Se han verificado cuatro escenarios visuales con API/MSAL simulados, incluido móvil y escape de HTML; no se presentan como autenticación real.

El navegador contra la URL publicada carga MSAL y redirige correctamente a Microsoft; sin autenticarse mantiene deshabilitadas las invocaciones. **No se completó el login interactivo/MFA del operador en navegador**: la aceptación autenticada usa su sesión Azure CLI existente, con token válido del portal. Esa comprobación interactiva debe realizarla el presentador antes de la demo. Evidencia: `.local/portal/live-browser-check.json`; captura `.local/portal/live-desktop.png`. El JavaScript publicado coincide por SHA-256 con el archivo local revisado.

La aceptación remota del portal terminó con **14/14 PASS** el 27/11/2026: web, salud y configuración 200; identidad autorizada 200; ausencia de token/token inválido 401; origen ajeno 403; entradas inválidas 400 y agente desconocido 404; Revenue y las reservas flexible/restrictiva 200; reserva inexistente 502 con `MCP_TOOL_ERROR`. Se recalcularon las cifras de Revenue y se validaron las condiciones de Atención. Las cuatro invocaciones devolvieron sesiones distintas y `session_cleanup=stopped`, usando la identidad administrada del portal con el rol Consumer original. [Resumen de aceptación](../../runs/portal-20261127T115718Z/summary.json).

En esta pasada Revenue completó el modelo y aceptó las recomendaciones cualitativas; los borradores de Atención mantuvieron las condiciones recuperadas y exigieron revisión humana. La [revisión de resultados](../../runs/portal-20261127T115718Z/quality-review.json) no acredita todas las respuestas futuras del modelo. Las cuatro solicitudes y sesiones se correlacionaron por ID exacto con los logs del contenedor, todas con `cleanup=stopped`, incluido el error 502: `.local/portal/session-cleanup-verified.json`. Se confirmó que RBAC conserva exactamente Consumer en el proyecto y AcrPull en el registro, sin ampliar permisos. Las evidencias del portal están en `runs/portal-20261127T115718Z/` y los estados Azure, inventario y comprobaciones públicas en `.local/portal/`, carpetas excluidas de Git. No se almacenan tokens en esos archivos.

## Quedan límites explícitos en la verificación

- **Registros internos de Gateway:** el operador no tiene `USE SCHEMA` ni `MANAGE` sobre `system.ai_gateway`; no fue posible consultar `system.ai_gateway.usage` ni concederse ese acceso. Las atribuciones de los 429 anteriores proceden de los mensajes de respuesta y de la configuración efectiva, no de correlación con tablas de sistema. [Evidencia de permisos](../../runs/databricks-observability-permission.json). Un propietario autorizado debe conceder la lectura mínima para completar esa correlación y el análisis de costes.
- **Evaluación generativa gestionada de Foundry:** el intento de generar un dataset falló con HTTP400 porque el proyecto no tiene el deployment evaluador solicitado (`gpt-5.4-mini`). No se informa esa evaluación como superada. Se han utilizado contratos deterministas, llamadas reales y revisión de los resultados; eso no acredita todas las respuestas posibles del modelo.
- **Operación posterior:** se probó recuperación tras reinicio del MCP, pero no rotación de secretos ni rollback de imagen. Tampoco es una prueba de carga sostenida o de disponibilidad a largo plazo. El límite QPS observado exige dimensionamiento adicional si aumenta la concurrencia.

Las **cinco sesiones creadas para estas pruebas** se detuvieron por su ID exacto y se verificaron en estado `idle` (sandbox suspendido); no se detuvieron otras sesiones. [Evidencia de cierre](../../runs/foundry-session-stops-20261127T094057702470Z/verification.json). Los agentes y sus endpoints permanecen disponibles para nuevas invocaciones.

No eliminar `rg-databricks` para retirar esta demo: contiene el workspace existente. Los recursos desplegados permanecen activos; detener las sesiones de ensayo de Foundry no elimina los agentes ni el MCP.
