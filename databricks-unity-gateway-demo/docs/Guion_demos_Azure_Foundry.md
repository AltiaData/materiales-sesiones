# Guion de demo: Unity Gateway gobierna agentes en Databricks y Foundry

**Guion completo actualizado el 30/11/2026:** [paso a paso de todas las demos](Paso_a_paso_todas_las_demos.md). Añade consumo, presupuesto, límites y Codex, con comandos y nombres de controles del portal. Este documento conserva el recorrido breve de los agentes y su gobierno.

Recorrido de **20–25 minutos**, preparado para el **1/12/2026**. El mensaje principal es: **el portal consume operaciones de agentes mediante Unity Gateway, aunque sus runtimes estén en plataformas diferentes**. Revenue se ejecuta en Databricks Apps; Atención, en Microsoft Foundry, se expone mediante un adaptador MCP externo. El LLM es una dependencia del recorrido; su ubicación no define la demostración.

Los hoteles y las reservas son ficticios. Las llamadas ejecutan SQL e inferencia reales y generan consumo. Revenue no cambia precios; Atención redacta borradores y no modifica reservas. No presentar capturas antiguas como respuestas de una nueva ejecución.

## El recorrido que se muestra

```mermaid
flowchart LR
    U[Navegador ALTIA con Entra] --> P[API del portal en Azure]
    P --> G[Unity Gateway]
    G --> R[Revenue en Databricks Apps]
    G --> X[Adaptador MCP externo de Atención]
    X --> A[Atención en Foundry]
    R --> G
    A --> G
    G --> L[Servicios LLM]
    G --> M[MCP externo de condiciones]
    R --> S[SQL y Unity Catalog]
    M --> S
```

Las flechas representan solicitudes. Gateway gobierna las operaciones MCP expuestas por los agentes y sus dependencias LLM/MCP; SQL conserva su autorización de Unity Catalog y warehouse. Los Agent Services nativos de Gateway están en beta y no permiten invocación runtime en la documentación actual: esta demo utiliza **servicios MCP y adaptadores explícitos**, no simula esa capacidad. [Limitaciones documentadas](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/agent-services#limitations).

## Preparar las pantallas y el acceso

Abrir estas pantallas antes de empezar:

1. [Portal ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/).
2. [Workspace wsmvp](https://adb-7405608238709314.14.azuredatabricks.net): Catalog Explorer, catálogo `mallorca_hospitality`, esquema `ai`.
3. Databricks Apps: aplicación `mcp-mallorca-revenue` y su estado de ejecución.
4. Microsoft Foundry: proyecto `mallorca-demo`, agente `atencion`.
5. [Draw.io editable](arquitectura/Arquitectura_demo_ALTIA.drawio) o sus [vistas previas](arquitectura/README.md).

En el portal, pulsar **Conectar cuenta** con `mvp@antoniosolidqualitylearning.onmicrosoft.com`. Es el operador inicialmente autorizado; otros participantes necesitan su OID en la lista del backend. Completar cualquier MFA antes de la presentación. El presentador no necesita Azure CLI para utilizar la web; la terminal solo se necesita para el ensayo automático o la demostración administrativa de permisos.

| Objeto en Unity Catalog | Qué enseñar |
|---|---|
| `revenue_agent_mcp` | Entrada gobernada a la operación `ejecutar_revenue`; destino Databricks Apps. |
| `atencion_agent_mcp` | Entrada gobernada a `consultar_atencion`; destino adaptador MCP externo que invoca Foundry. |
| `revenue_agent_http` | Conexión OAuth M2M de Gateway a la App. No mostrar credenciales. |
| `atencion_agent_http` | Conexión autenticada al adaptador externo. No mostrar credenciales. |
| `revenue_llm`, `atencion_llm` | Servicios de modelo que consumen los agentes, con permisos independientes. |
| `condiciones_mcp`, `booking_mcp_http` | Herramienta externa de condiciones y su conexión HTTP. |

Explicar que el usuario se autentica en el portal mediante Entra, pero Gateway autoriza a la **identidad de aplicación del portal** (`sp_mallorca_portal_gateway`). Esta demo no transmite automáticamente el usuario de Entra como identidad individual de Databricks.

Los secretos manuales de la demo tienen vencimiento. Los originales de Revenue/Atención/backend caducan el **4/12/2026**, aproximadamente a las **10:11–10:13 de Madrid**; las nuevas credenciales de portal y conexión tienen su expiración en `.local/hybrid/gateway.json`. Para una presentación posterior, verificar y rotar las credenciales afectadas siguiendo el informe de despliegue. No mostrar archivos del directorio privado `.local/databricks-secrets`.

## 0–4 minutos: mostrar el punto de control común

Enseñar el diagrama y los dos servicios MCP de agentes en Catalog Explorer.

Texto sugerido:

> «La aplicación solo conoce operaciones publicadas en Unity Gateway. Una ejecuta un agente dentro de Databricks; otra llega a un agente en Foundry mediante un adaptador MCP. El lugar de ejecución cambia, pero el acceso desde la aplicación se concede y se revoca aquí».

Mostrar los permisos del principal del portal: `USE CATALOG`, `USE SCHEMA` y `EXECUTE` en los dos servicios MCP. No tiene acceso directo a los modelos ni SQL, no tiene `CAN USE` en la App de Revenue y su identidad Azure no conserva Consumer en Foundry. La conexión Gateway→App y el adaptador de Atención tienen identidades propias para alcanzar sus destinos.

## 4–10 minutos: ejecutar Revenue dentro de Databricks

En el portal, entrar en **Revenue** y pulsar **Generar informe**. Esperar sin repetir la petición; el arranque del cómputo o del warehouse puede aumentar la latencia.

Mostrar los indicadores y las tablas. El escenario compara el **16–22** con el **23–29 de noviembre de 2026**:

- Reservas captadas: **220 → 224**, +4 (+1,82 %).
- Valor reservado: **132.000 → 134.400 EUR**; no equivale a ingreso realizado.
- Hotel Bahía: reservas totales **100 → 95**; Directo **40 → 50** y OTA **60 → 45**.
- Hotel Bahía: ingresos realizados **112.000 → 98.000 EUR**, ocupación **80 % → 70 %**, ADR **200 → 200 EUR** y RevPAR **160 → 140 EUR**.

Estas cifras son referencias del escenario instalado, no resultados que deban mostrarse si la nueva consulta falla. La aplicación recalcula y valida sus comparaciones; la narrativa del modelo puede descartarse sin perder las cifras verificadas.

Abrir la evidencia de la ejecución y descargar el JSON. Mostrar:

- `gateway.route = unity_gateway_mcp`.
- `gateway.service = mallorca_hospitality.ai.revenue_agent_mcp`.
- `runtime = databricks_apps`.
- Identificadores de petición, ejecución y statements SQL.
- `session_cleanup = not_applicable`: Revenue ya no utiliza una sesión de Foundry.

Texto sugerido:

> «Gateway ha admitido la operación y la App de Databricks la ha ejecutado con su propia identidad. Esa identidad solo puede leer las vistas necesarias y usar su servicio de modelo. La autorización de entrada y la autorización sobre los datos son controles distintos».

## 10–17 minutos: ejecutar Atención fuera de Databricks

Entrar en **Atención** y recorrer estos casos, uno cada vez:

| Caso | Entrada | Resultado que contrastar |
|---|---|---|
| Flexible | Reserva `900020001`; retrasar dos días la llegada. | Permite solicitar cambios; comisión indicada 0 EUR. Disponibilidad y diferencia de tarifa pendientes, sin confirmar modificación. |
| Restrictiva | Reserva `900020002`; cambiar fechas. | No reembolsable, no permite modificaciones. Cualquier excepción requiere revisión del hotel. |
| Inexistente | Reserva `999999999`. | Error `MCP_TOOL_ERROR`, sin condiciones inventadas ni borrador válido. |

Enseñar `gateway.service = mallorca_hospitality.ai.atencion_agent_mcp`, `runtime = microsoft_foundry`, el ID de sesión y su resultado de parada. Cada llamada abre una sesión independiente y solicita su parada al terminar; la limpieza es de mejor esfuerzo y debe leerse en la respuesta.

Texto sugerido:

> «El portal tampoco llama directamente a Foundry. Gateway autoriza una herramienta MCP, el adaptador invoca el agente y este recupera las condiciones mediante otro servicio MCP gobernado. El borrador necesita revisión humana; no se ha modificado ninguna reserva».

## 17–22 minutos: demostrar una denegación real de Gateway

El objetivo es observar una solicitud admitida antes del cambio, rechazada por Gateway al retirar `EXECUTE` y admitida otra vez tras restaurarlo. La prueba afecta temporalmente a la identidad del portal para todos sus usuarios; coordinarla y no ejecutarla concurrentemente con otras demos.

Desde la raíz del repositorio, con `.venv` y la sesión administrativa existente:

```powershell
Set-Location -LiteralPath 'C:\repos-altiadata\materiales-sesiones\databricks-unity-gateway-demo'
.\.venv\Scripts\python.exe tools/test_gateway_access_remote.py
```

La herramienta comprueba el estado previo, revoca el permiso del servicio seleccionado, prueba la denegación, restaura el permiso y verifica recuperación. Revisar su resultado y la evidencia guardada. No cerrar la terminal en mitad de la prueba. Si informa que no pudo restaurar, detener la presentación y recuperar exactamente el permiso anterior antes de continuar.

Texto sugerido:

> «El endpoint del agente sigue existiendo y su código no ha cambiado. Hemos retirado el permiso en el punto de entrada gobernado y la aplicación ya no puede consumir esa operación. Al restituirlo, vuelve a estar disponible».

Una denegación del formulario, un token caducado o un fallo del destino no sirven como evidencia de este control. El resultado debe identificar `GATEWAY_ACCESS_DENIED` y la restauración debe quedar comprobada. Los límites locales del portal tampoco se presentan como cuotas de Unity Gateway.

En el ensayo real, Gateway devolvió **MCP `-32007` sobre HTTP 200**. El portal reconoce esa denegación y la presenta como **HTTP 403**, con `GATEWAY_ACCESS_DENIED` y `gateway_mcp_code=-32007`. Al mostrar trazas, distinguir el estado del transporte MCP del resultado de la operación: HTTP 200 en ese salto no acredita una ejecución autorizada.

La [prueba de Revenue del 27/11/2026](../runs/gateway-access-20261127T130822Z/summary.json) verificó bloqueo, restitución exacta de `EXECUTE` y nueva ejecución HTTP 200 con el portal corregido. Utilizar esa evidencia para preparar el recorrido; cada nueva demostración debe conservar su propio resultado.

El [ensayo equivalente de Atención](../runs/gateway-access-20261127T131129Z/summary.json) también pasó y dejó los permisos restaurados. Para reproducirlo, ejecutar `tools/test_gateway_access_remote.py --agent atencion` en una ventana separada; durante su retirada, Revenue mantuvo disponible el descubrimiento de su herramienta.

## 22–25 minutos: mostrar evidencias y límites de la demostración

Enseñar las tres vistas del draw.io: recorrido, identidades y acceso del portal. Descargar una respuesta y señalar `request_id`, metadatos de Gateway, `run_id` del agente y, para Atención, IDs de Foundry. No asumir que son el mismo identificador en todas las plataformas.

El ensayo anterior no pudo consultar `system.ai_gateway.usage` por falta de permisos del operador. Si el permiso sigue pendiente, mostrar las respuestas y correlaciones disponibles; no atribuir un coste medido a tablas que no se han podido consultar. La evaluación generativa gestionada tampoco equivale a la validación de contratos y de estas respuestas concretas.

Cerrar con el alcance observado: dos runtimes, una entrada común de gobierno, separación de identidades y prueba de permiso denegado/restaurado. Cerrar la sesión del portal. No detener ni eliminar recursos compartidos del workspace para acabar la presentación.

## Ensayo automático antes de presentar

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe tools/test_portal_remote.py
```

La aceptación del portal llama a la aplicación publicada con un token delegado del operador; la aplicación obtiene su token M2M y utiliza Gateway. Valida ambos runtimes, cifras recalculadas, condiciones, caso negativo y sesiones de Atención. Los resultados de cada ejecución se guardan en `runs/portal-*/summary.json`; las respuestas se mantienen en la misma carpeta. La suite no sustituye el login interactivo/MFA del presentador.

El [ensayo híbrido del 27/11/2026](../runs/portal-20261127T131518Z/summary.json) pasó **14/14 comprobaciones remotas**. Los componentes híbridos tienen **53 pruebas locales PASS**: 25 portal, 20 adaptador de Atención y 8 Revenue. Estos controles no equivalen a una prueba de carga sostenida ni garantizan todas las respuestas futuras de los modelos.

Los scripts de invocación directa de Foundry o de la App siguen siendo diagnósticos del destino. No son el recorrido principal y no acreditan el paso por Unity Gateway. La versión antigua de Revenue en Foundry, si se conserva para recuperación, no forma parte del flujo publicado del portal híbrido.

Ver [despliegue y evidencias](Despliegue_Azure_verificado.md), [README](../README.md), [portal](../services/demo-portal/README.md), [Revenue en Databricks](../services/revenue-databricks/README.md) y [arquitectura](arquitectura/README.md).
