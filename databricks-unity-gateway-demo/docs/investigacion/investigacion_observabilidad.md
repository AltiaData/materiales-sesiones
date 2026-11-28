# Unity Gateway: preparación de límites, presupuestos y evidencias

**Recomendación:** demostrar el límite con dos identidades reales y servicios de modelo separados; conservar el HTTP de cada llamada; mostrar uso, coste y MCP como evidencias adicionales con sus respectivas demoras. No presentar un 429 aislado como prueba suficiente de que se aplicó una política concreta ni unir llamadas de modelo y MCP por proximidad temporal. El bloque principal no depende de trazas Beta: estas son una ampliación opcional.

Consulta documental: **23 de noviembre de 2026**, documentación **AWS**. No se ha accedido a un workspace ni se ha desplegado o probado ninguna configuración. Nombres, umbrales e identidades siguientes son una propuesta de laboratorio, pendientes de sustitución y ensayo.

## 1. El guion debe distinguir disponibilidad general, Beta y evidencia observada

| Capacidad | Estado o condición verificada | Consecuencia para la sesión |
|---|---|---|
| Unity Gateway | Disponibilidad general | Verificar región compatible y habilitación de la cuenta. |
| Tabla unificada de trazas | Beta: `Enhanced Unity Gateway` en Previews de cuenta | Debe activarla un account admin; crearla requiere metastore admin y Zerobus Ingest disponible. |
| Enlace de trazas mediante `traceparent` | Beta independiente por workspace, habilitada mediante el equipo de cuenta | No asumir que modelo y MCP comparten `trace_id`. |
| Gasto externo incluido en budgets | Beta: `External Model Spend in Budgets` | Activar y ensayar antes si el destino es un proveedor externo. |
| Campos avanzados del Budget API | El esquema marca Beta `BLOCK_USAGE`, `DAY`, `scope_type`, `principal_overrides`, `resource_type` e `include_external_spend` | No describir todas las variantes de presupuesto como GA sin comprobarlas en la cuenta. |
| `system.access.audit` | Public Preview según su referencia | Evidencia de auditoría complementaria, con acceso y disponibilidad verificados. |

Fuentes: [unified trace table](https://docs.databricks.com/aws/en/ai-gateway/unified-trace-table), [budgets](https://docs.databricks.com/aws/en/ai-gateway/budgets), [Budget API](https://docs.databricks.com/api/budgets/v1/budget), [audit system table](https://docs.databricks.com/aws/en/admin/system-tables/audit-logs).

## 2. Identidades y permisos: ejecutar no exige administrar

### Diseño propuesto

| Elemento | Nombre propuesto | Papel |
|---|---|---|
| Service principal Revenue | `sp_mallorca_revenue` | Credencial exclusiva de Revenue; anotar su application ID y su ID numérico de cuenta. |
| Service principal Atención | `sp_mallorca_atencion` | Credencial distinta; no reutilizar el token de Revenue. |
| Service principal MCP | `sp_mallorca_mcp` | Identidad del componente MCP, separada de los agentes. |
| Servicio Revenue | `mallorca_hospitality.ai.revenue_llm` | Límite Revenue; puede apuntar al mismo modelo destino que Atención. |
| Servicio Atención | `mallorca_hospitality.ai.atencion_llm` | Configuración y acceso propios. La demo demuestra segmentación por servicio e identidad. |
| Servicio MCP | `mallorca_hospitality.ai.condiciones_mcp` | Herramienta de solo lectura con datos sintéticos, registrada en Unity Gateway. |
| Grupo de observadores | `mallorca-demo-observadores` | Presentador y revisores; separado de los dos agentes. |
| Tabla de trazas propuesta | `mallorca_hospitality.observability.unity_gateway_otel_spans` | Opcional: usar el nombre real que cree la UI; no asumir que existe este nombre. |

El nombre de agente enviado en un prompt o en una etiqueta no cambia la identidad autenticada. Registrar qué credencial invoca cada llamada y comprobar posteriormente `requester`/`enduser.id`.

### Privilegios mínimos por operación

| Operación | Privilegios o rol |
|---|---|
| Invocar servicio de modelo | `EXECUTE` sobre el servicio, `USE CATALOG` y `USE SCHEMA` en sus padres; asignación/acceso al workspace. |
| Modificar límites del modelo | Propietario o `MANAGE` sobre el servicio, más uso de catálogo y esquema. |
| Crear servicio de modelo | `CREATE SERVICE` en el esquema, uso de catálogo/esquema y `EXECUTE` del creador sobre los destinos. El servicio usa privilegios del propietario; el invocador no necesita permiso directo sobre el modelo destino. |
| Invocar MCP | `EXECUTE` sobre el MCP, uso de catálogo/esquema y asignación al workspace. Algunas herramientas necesitan permisos adicionales en los recursos subyacentes. El usuario final no necesita `USE CONNECTION`. |
| Registrar MCP externo | Workspace access, uso de catálogo/esquema, `CREATE SERVICE`, y `CREATE CONNECTION` en el esquema o `USE CONNECTION` sobre una conexión existente. |
| Configurar trazas unificadas | Metastore admin, `CREATE TABLE`, `USE CATALOG`, `USE SCHEMA` en el destino y requisitos Beta/Zerobus anteriores. |
| Leer trazas | `SELECT` de la tabla y uso de sus padres. Inicialmente solo su propietario tiene lectura. Conceder únicamente a los observadores necesarios; un filtro de consulta no sustituye una política de acceso. |
| Crear budget | Account admin o workspace admin limitado a los workspaces administrados. |
| Editar budget existente | Admin correspondiente o `roles/budget.manager`; un manager no admin utiliza API, no la UI. `roles/budget.viewer` solo permite lectura. |

Fuentes: [servicios de modelo](https://docs.databricks.com/aws/en/ai-gateway/model-services), [MCP: permisos](https://docs.databricks.com/aws/en/ai-gateway/govern-mcp-service), [registro MCP](https://docs.databricks.com/aws/en/ai-gateway/register-mcp-service), [permisos de budgets](https://docs.databricks.com/aws/en/admin/account-settings/budget-permissions).

Para lectura de tablas de sistema, el acceso por defecto requiere ambos roles account admin y metastore admin. Puede delegarse mediante Unity Catalog. Conceder lectura a las tablas concretas del ensayo en vez de a los agentes:

```sql
GRANT USE CATALOG ON CATALOG system TO `mallorca-demo-observadores`;
GRANT USE SCHEMA ON SCHEMA system.ai_gateway TO `mallorca-demo-observadores`;
GRANT SELECT ON TABLE system.ai_gateway.usage TO `mallorca-demo-observadores`;
GRANT SELECT ON TABLE system.ai_gateway.external_model_spend TO `mallorca-demo-observadores`;
GRANT USE SCHEMA ON SCHEMA system.billing TO `mallorca-demo-observadores`;
GRANT SELECT ON TABLE system.billing.usage TO `mallorca-demo-observadores`;
GRANT SELECT ON TABLE system.billing.list_prices TO `mallorca-demo-observadores`;
GRANT USE SCHEMA ON SCHEMA system.access TO `mallorca-demo-observadores`;
GRANT SELECT ON TABLE system.access.audit TO `mallorca-demo-observadores`;
```

Los grants anteriores los ejecuta una identidad autorizada, solo para tablas habilitadas. Comprobar también acceso al SQL warehouse elegido. Para las trazas, aplicar los tres grants equivalentes sobre el catálogo, esquema y tabla reales. Si se comparte fuera del equipo de ensayo, revisar la política de filtrado de filas antes de conceder lectura. Fuente: [gestión de tablas de sistema](https://docs.databricks.com/aws/en/admin/system-tables/#grant-access-to-system-tables).

## 3. Configurar 3 QPM por identidad sin bloquear al otro agente

### Ruta en UI

1. Abrir Unity Gateway / AI Gateway y el servicio `mallorca_hospitality.ai.revenue_llm`.
2. En su configuración, abrir **Rate limits**, **Set up** o **Edit** según la versión de UI.
3. Añadir un límite personalizado para `sp_mallorca_revenue`: **3 QPM**. Repetir en `mallorca_hospitality.ai.atencion_llm` para `sp_mallorca_atencion`, con **3 QPM** propios.
4. Para este ensayo aislado, dejar sin límite global del servicio y sin TPM; alternativamente, conservar límites globales existentes suficientemente holgados. No reducir un servicio compartido de producción.
5. Guardar, releer la configuración y conservar la captura. Comprobar que no haya límites de grupo o presupuesto que alteren la interpretación.

En cada servicio, un límite global de 3 QPM sería compartido por todos sus invocadores. Los límites individuales tienen prioridad sobre los de grupo; el límite global sigue siendo un máximo adicional. Con dos servicios no afirmar que se ha demostrado aislamiento dentro de un único endpoint: se demuestra segmentación de los dos casos de negocio. MCP admite QPM, no TPM; su límite se aplica a `tools/call`, no debe demostrarse solo con `tools/list`. Fuentes: [rate limits](https://docs.databricks.com/aws/en/ai-gateway/rate-limits), [volumen MCP](https://docs.databricks.com/aws/en/ai-gateway/govern-mcp-service#limit-call-volume).

### Ruta API/CLI con esquema confirmado

Guardar como `limites-revenue.json`, sustituyendo el marcador por el **application ID** de Revenue, no por su nombre visible ni por su ID numérico de cuenta. Crear un segundo archivo `limites-atencion.json` con la misma estructura y el application ID de Atención:

```json
{
  "config": {
    "rate_limits": [
      {
        "key": "RATE_LIMIT_KEY_SERVICE_PRINCIPAL",
        "principal": "<REVENUE_APPLICATION_ID>",
        "renewal_period": "RATE_LIMIT_RENEWAL_PERIOD_MINUTE",
        "requests": 3
      }
    ]
  }
}
```

```powershell
# Leer primero y guardar localmente la configuración anterior.
databricks ai-gateway get-model-service model-services/mallorca_hospitality.ai.revenue_llm --profile MALLORCA_ADMIN

# Elegir UNA de estas dos formas equivalentes para aplicar el cambio.
databricks ai-gateway update-model-service model-services/mallorca_hospitality.ai.revenue_llm config.rate_limits --json '@limites-revenue.json' --profile MALLORCA_ADMIN

databricks api patch '/api/2.1/unity-catalog/model-services/mallorca_hospitality.ai.revenue_llm?update_mask=config.rate_limits' --json '@limites-revenue.json' --profile MALLORCA_ADMIN

# Verificar lo realmente persistido.
databricks ai-gateway get-model-service model-services/mallorca_hospitality.ai.revenue_llm --profile MALLORCA_ADMIN

# Aplicar y verificar Atención de forma independiente.
databricks ai-gateway update-model-service model-services/mallorca_hospitality.ai.atencion_llm config.rate_limits --json '@limites-atencion.json' --profile MALLORCA_ADMIN
databricks ai-gateway get-model-service model-services/mallorca_hospitality.ai.atencion_llm --profile MALLORCA_ADMIN
```

`config.rate_limits` **reemplaza la lista**; incluir en ella cualquier límite que se deba conservar. La API admite `etag` para protección frente a cambios concurrentes. No usar payloads antiguos de serving endpoints (`calls`, `key=user`, etc.): el recurso Unity Catalog actual usa los campos anteriores. Fuente: [Update model service](https://docs.databricks.com/api/ai-gateway/v1/update-model-service).

## 4. El presupuesto monetario se demuestra configurándolo, sin consumirlo a propósito

Propuesta de ejemplo, no estimación de gasto del evento:

| Configuración | Valor de ensayo |
|---|---|
| Resource type | Unity Gateway |
| Workspace | Solo el workspace de demostración |
| Tag de servicio | `event=mallorca_demo` |
| Umbral compartido mensual | 10 USD, `Block usage` |
| Umbral diario por identidad | 1 USD por usuario/principal |
| Override ilustrativo | Atención 2 USD/día; Revenue conserva 1 USD/día |
| Proveedores externos | Solo incluir si la Beta está habilitada y el proveedor está soportado |

La UI se abre por **Unity Gateway > Govern > Budgets > Manage Budgets > Create budget**. El filtro de tags considera tags **del servicio**, no tags de cada petición. Los presupuestos coincidentes se acumulan; el global no queda anulado por el del workspace. El control es aproximado, cercano al tiempo real y no un tope contractual de facturación. Los límites diarios reinician a las 00:00 UTC. Fuente: [presupuestos Unity Gateway](https://docs.databricks.com/aws/en/ai-gateway/budgets).

Para presupuestos compartidos independientes de Revenue y Atención, etiquetar los dos servicios (`team=revenue`, `team=atencion`) y crear budgets filtrados por esos tags. Si se opta por un servicio compartido en otra variante, el aislamiento se configura mediante umbrales por principal, no mediante etiquetas `agent` enviadas por el cliente.

Para automatizar, el recurso de cuenta es `POST /api/2.1/accounts/{account_id}/budgets`, con objeto raíz `budget`. Campos exactos: `resource_type=BUDGET_RESOURCE_TYPE_UNITY_AI_GATEWAY`, `scope_type=ALERT_CONFIGURATION_SCOPE_TYPE_PER_USER` o `..._SHARED`, `quantity_type=LIST_PRICE_DOLLARS_USD`, `action_type=BLOCK_USAGE` (sin `target`). En `principal_overrides`, `principal_id` es el **ID numérico de cuenta**, diferente del application ID del rate limit. CLI: `databricks account budgets create --json '@budget.json' --profile <PERFIL_CUENTA>`. No reutilizar un perfil/token de workspace. [Budget API](https://docs.databricks.com/api/budgets/v1/budget), [autenticación y permisos de budgets](https://docs.databricks.com/aws/en/admin/account-settings/budget-permissions#authenticate-to-your-account).

## 5. Ensayo acotado: hasta 12 llamadas de modelo, sin reintentos ocultos

### Preparación

- Configuración recién guardada y comprobada; dejar estabilizar antes del ensayo. No prometer un tiempo de propagación exacto no documentado.
- Modelo económico y rápido que soporte la API elegida; prompts sintéticos y respuesta muy corta. Confirmar que budget, cuota del workspace y proveedor no están agotados.
- Una credencial por agente. Un proceso que envía secuencialmente, con retry automático desactivado y concurrencia 1.
- Endpoint: `POST https://<workspace>/ai-gateway/mlflow/v1/chat/completions`; body con `model` igual a `mallorca_hospitality.ai.revenue_llm` o `mallorca_hospitality.ai.atencion_llm` según identidad, `messages`, `max_tokens: 32` y `stream: false`.
- Añadir `Databricks-Ai-Gateway-Request-Tags: {"event":"mallorca_demo","run_id":"<UUID_ENSAYO>","agent":"revenue|atencion"}`. Son etiquetas de búsqueda, no autenticación ni trace context.

Fuente de endpoint y payload: [consulta de servicios de modelo](https://docs.databricks.com/aws/en/ai-gateway/query-model-services). Fuente de tags: [atribución de gasto](https://docs.databricks.com/aws/en/ai-gateway/cost-observability#attribute-spend-to-teams-and-projects).

### Secuencia propuesta

`R, R, R, R, A, R, R, R, A, R, R, R` — diez intentos Revenue y dos Atención, máximo doce peticiones de modelo. Detener si se alcanza el límite de duración acordado, por ejemplo 55 segundos, o aparece un fallo de autenticación/configuración. No reiniciar automáticamente la secuencia para perseguir un resultado.

Cada intento conserva: hora UTC inicio/fin, nombre lógico del agente, identidad configurada, URL y servicio, `run_id`, número de intento, HTTP, cuerpo de respuesta y cabeceras de diagnóstico recibidas. Omitir `Authorization`, cookies y secretos. Conservar IDs reales cuando aparezcan; un ID local no equivale a `request_id` de Databricks.

**Resultado esperado, no garantizado:** observar al menos un rechazo de Revenue y un éxito de Atención durante la misma ejecución. El limitador contabiliza después de responder y opera por instancias; admite ráfagas. Por tanto, la cuarta llamada no está garantizada como rechazo y doce intentos pueden ser inconcluyentes. Si la latencia cruza ventanas o no aparece bloqueo, registrar el resultado y usar una evidencia de ensayo previa identificada como tal. No afirmar que la demo en vivo produjo lo que no produjo. [Comportamiento del limitador](https://docs.databricks.com/aws/en/ai-gateway/rate-limits#rate-limiter-behavior).

### Diagnóstico del 429

Un HTTP 429 puede venir del límite configurado o del destino/proveedor. Leer cuerpo y cabeceras; revisar cuotas, budget y configuración vigente. No inventar un código fijo de error: los mensajes varían entre API unificada y nativa. Si la respuesta no identifica la causa y no hay evidencia adicional suficiente, rotular **«429 observado; origen no confirmado»**. `Retry-After`, cuando exista, es útil para operación normal; en este ensayo no debe provocar reintentos automáticos que superen el máximo. Fuente: [throttling y errores de capacidad](https://docs.databricks.com/aws/en/unity-gateway/scaling-throughput#handle-throttling-and-capacity-errors).

## 6. Las fuentes de observabilidad tienen esquemas y tiempos diferentes

| Fuente | Qué aporta | Disponibilidad documentada |
|---|---|---|
| Respuesta del cliente | HTTP, cuerpo y cabeceras de la llamada real | Inmediata al terminar la solicitud. |
| `system.ai_gateway.usage` | Modelo/MCP/proveedor, identidad, tokens, estado, latencia y tags | Habitualmente dentro de una hora; workspaces nuevos pueden tardar más. |
| Usage Dashboard | Análisis de uso, coste y rendimiento | Su refresco programado es cada seis horas; ejecutar/refrescar consulta no elimina la latencia de ingesta. |
| Tabla unificada de trazas elegida en UC | Payloads y spans de modelos y MCP | La mayoría en segundos; tablas nuevas hasta una hora. Entrega best effort; 401/403/429/500 sin garantía. |
| `system.billing.usage` + `system.billing.list_prices` | DBU y estimación USD a precio de lista de modelos Databricks | No se ha verificado aquí un SLA de actualización; no prometer coste instantáneo. |
| `system.ai_gateway.external_model_spend` | Gasto externo estimado en USD | Agregación horaria; no equivale a factura del proveedor ni a un registro por petición. |
| `system.access.audit` | Identidad y eventos de auditoría MCP | No se ha verificado aquí una cadencia máxima; usar datos ya disponibles en el ensayo. |

Fuentes: [usage tracking](https://docs.databricks.com/aws/en/ai-gateway/usage-tracking), [traces](https://docs.databricks.com/aws/en/ai-gateway/unified-trace-table#limitations), [observability](https://docs.databricks.com/aws/en/ai-gateway/observability), [cost observability](https://docs.databricks.com/aws/en/ai-gateway/cost-observability).

## 7. SQL preparado con nombres de columnas oficiales

Son consultas de Databricks SQL, pendientes de ejecutar contra el entorno. Los parámetros `:workspace_id`, `:start_utc`, `:end_utc`, `:run_id`, `:model_service`, `:mcp_service` deben contener valores reales. Sustituir la ruta de ejemplo de trazas. Antes del ensayo ejecutar `DESCRIBE TABLE` en cada tabla utilizada para detectar diferencias de versión/habilitación.

### Uso de modelo: identidad, resultado y tokens

```sql
SELECT event_time, requester, requester_type,
       service_name, service_type, request_id, invocation_id,
       status_code, input_tokens, output_tokens, total_tokens, latency_ms,
       request_tags, routing_information
FROM system.ai_gateway.usage
WHERE workspace_id = :workspace_id
  AND event_time >= CAST(:start_utc AS TIMESTAMP)
  AND event_time < CAST(:end_utc AS TIMESTAMP)
  AND service_type = 'MODEL_SERVICE'
  AND service_name = :model_service
  AND request_tags['run_id'] = :run_id
ORDER BY event_time, request_id, invocation_id;
```

`request_id` e `invocation_id` no son equivalentes: varias invocaciones pueden compartir una petición. No usar `COUNT(*)` sin más como número de solicitudes del cliente. Fuente de campos: [Usage table schema](https://docs.databricks.com/aws/en/ai-gateway/usage-tracking#usage-table-schema).

### MCP: herramienta y operación real

```sql
SELECT event_time, requester, requester_type, service_name,
       request_id, status_code, latency_ms,
       mcp_metadata.tool_name AS tool_name,
       mcp_metadata.server_type AS server_type,
       mcp_metadata.json_rpc_method AS json_rpc_method
FROM system.ai_gateway.usage
WHERE workspace_id = :workspace_id
  AND event_time >= CAST(:start_utc AS TIMESTAMP)
  AND event_time < CAST(:end_utc AS TIMESTAMP)
  AND service_type = 'MCP_SERVICE'
  AND service_name = :mcp_service
ORDER BY event_time;
```

Fuente: [monitorización MCP](https://docs.databricks.com/aws/en/ai-gateway/govern-mcp-service#monitor-usage). El HTTP correcto no basta para declarar éxito de una herramienta: revisar también el resultado JSON-RPC/MCP.

### Trazas: usar acceso VARIANT con corchetes para claves con puntos

```sql
SELECT time, service_name, trace_id, span_id, parent_span_id, kind,
       status.code AS span_status,
       attributes:['enduser.id']::STRING AS requester,
       attributes:['databricks.request_id']::STRING AS request_id,
       attributes:['http.response.status_code']::INT AS http_status,
       attributes:['gen_ai.request.model']::STRING AS requested_model,
       attributes:['mcp.method.name']::STRING AS mcp_method,
       attributes:['gen_ai.tool.name']::STRING AS tool_name,
       attributes:['rpc.response.status_code']::STRING AS rpc_status,
       attributes:['error.type']::STRING AS error_type
FROM mallorca_hospitality.observability.unity_gateway_otel_spans
WHERE time >= CAST(:start_utc AS TIMESTAMP)
  AND time < CAST(:end_utc AS TIMESTAMP)
  AND attributes:['workspace_id']::STRING = :workspace_id
  AND service_name IN (:model_service, :mcp_service)
ORDER BY time, start_time_unix_nano;
```

`attributes` es VARIANT, no MAP. La sintaxis `attributes:['enduser.id']` está documentada; no sustituirla por acceso con backticks. `rpc.response.status_code` es una señal de fallo MCP importante aunque el HTTP sea 200. No mostrar payloads completos en pantalla salvo que se haya verificado que solo contienen datos sintéticos. Fuente: [Unified trace table schema reference](https://docs.databricks.com/aws/en/ai-gateway/unified-trace-table-reference).

### Auditoría MCP: consulta independiente, sin join supuesto

```sql
SELECT event_time, event_id, request_id,
       identity_metadata.run_by AS run_by,
       identity_metadata.run_as AS run_as,
       user_identity,
       request_params['fully_qualified_name'] AS mcp_service,
       request_params['json_rpc_method'] AS json_rpc_method,
       request_params['tool_name'] AS tool_name,
       request_params['is_write'] AS is_write,
       response.statusCode AS http_status
FROM system.access.audit
WHERE workspace_id = :workspace_id
  AND event_date >= CAST(:start_utc AS DATE)
  AND event_time >= CAST(:start_utc AS TIMESTAMP)
  AND event_time < CAST(:end_utc AS TIMESTAMP)
  AND service_name = 'mcpService'
  AND action_name = 'mcpCall'
  AND request_params['fully_qualified_name'] = :mcp_service
ORDER BY event_time;
```

El `service_name` de auditoría es `mcpService`, mientras que el nombre completo del MCP está en `request_params`. No confundirlo con `service_name` de usage/traces. Fuentes: [esquema audit](https://docs.databricks.com/aws/en/admin/system-tables/audit-logs), [eventos Unity Gateway MCP](https://docs.databricks.com/aws/en/admin/account-settings/audit-logs#unity-gateway-mcp-events).

### Gasto Databricks a precio de lista y gasto externo estimado

```sql
SELECT u.identity_metadata.run_by AS requester,
       u.usage_metadata.ai_gateway.endpoint_name AS service_name,
       SUM(u.usage_quantity) AS dbu,
       SUM(u.usage_quantity * p.pricing.effective_list.default) AS usd_list_estimate
FROM system.billing.usage u
JOIN system.billing.list_prices p
  ON u.sku_name = p.sku_name
 AND u.cloud = p.cloud
 AND u.usage_unit = p.usage_unit
 AND u.usage_end_time >= p.price_start_time
 AND (p.price_end_time IS NULL OR u.usage_end_time < p.price_end_time)
WHERE u.workspace_id = :workspace_id
  AND u.usage_date >= CAST(:start_utc AS DATE)
  AND u.usage_date <= CAST(:end_utc AS DATE)
  AND u.billing_origin_product = 'MODEL_SERVING'
  AND u.usage_unit = 'DBU'
  AND p.currency_code = 'USD'
  AND u.usage_metadata.ai_gateway.endpoint_name = :model_service
GROUP BY u.identity_metadata.run_by, u.usage_metadata.ai_gateway.endpoint_name;

SELECT identity_metadata.run_by AS requester,
       usage_metadata.endpoint_name AS provider_service,
       usage_metadata.model AS model,
       SUM(usage_quantity) AS external_usd_estimate
FROM system.ai_gateway.external_model_spend
WHERE workspace_id = :workspace_id
  AND usage_date >= CAST(:start_utc AS DATE)
  AND usage_date <= CAST(:end_utc AS DATE)
  AND usage_unit = 'USD'
  AND custom_tags.endpoint_tags['event'] = 'mallorca_demo'
GROUP BY identity_metadata.run_by, usage_metadata.endpoint_name, usage_metadata.model;
```

Estas consultas muestran agregados del intervalo de fechas, **no el coste exacto de las doce llamadas**. Para externos, `endpoint_name` identifica el model provider service; no asumir que coincide con el servicio de modelo que lo referencia. No hay un `request_id` por registro agregado externo para unirlo uno a uno con usage. Proveedores `Custom` no tienen estimación externa soportada. Fuente: [schema y cálculo de costes](https://docs.databricks.com/aws/en/ai-gateway/cost-observability).

## 8. Paquete E1/E2/E3: qué demuestra cada evidencia

| Evidencia | Captura mínima | Criterio de aceptación |
|---|---|---|
| **E1 — Revenue limitado** | Configuración releída con application ID/3QPM; respuesta cliente 429, hora, servicio, cuerpo y cabeceras sin secretos | El mensaje y el contexto permiten atribuirlo al límite configurado. Si no, etiquetar origen no confirmado. Una fila de usage, si llega, refuerza la evidencia; no exigir trace de 429. |
| **E2 — Atención continúa** | Respuesta 2xx real de Atención en el mismo ensayo, identidad distinta y servicio `atencion_llm`; después fila de usage o trace | Se acredita que esa llamada de Atención funcionó mientras Revenue estaba limitado en `revenue_llm`. No extrapolar disponibilidad de todas las llamadas ni igualdad exacta entre solicitudes y spans. |
| **E3 — Herramienta MCP gobernada** | Cliente MCP contra la URL de Gateway, `tools/call` de una herramienta de lectura, resultado real, identidad y servicio; después usage/audit/trace disponible | Se acredita una invocación MCP por Gateway. Diferenciar éxito HTTP, resultado JSON-RPC y resultado de herramienta. No inferir que nació de E2. |

Para E3 usar `https://<workspace>/ai-gateway/mcp-services/<catalog>.<schema>.<service>` con un cliente MCP que negocie el protocolo; separar sus llamadas de inicialización/listado de la operación `tools/call`. Mantener esta prueba aparte del máximo de doce solicitudes de modelo, con una sola ejecución de herramienta. Las APIs de gestión requieren scope OAuth `unity-catalog`; las llamadas MCP usan `ai-gateway`. Fuente: [MCP API y SDK](https://docs.databricks.com/aws/en/ai-gateway/mcp-service-reference).

### Regla de correlación

- E1 y E2 se agrupan como **ensayo** por `run_id`, hora e identidades; `run_id` no demuestra parentesco causal.
- Modelo y MCP se presentan como evidencias separadas por defecto.
- Solo mostrar una traza extremo a extremo si se ha habilitado el enlace Beta, el cliente propaga W3C `traceparent` y se han comprobado los `trace_id`/`parent_span_id` realmente recibidos. La habilitación de ingesta de spans del cliente y la del enlace son distintas. El gateway no propaga este contexto al proveedor de modelo upstream.
- No imponer por SQL un mismo identificador a filas diferentes para simular una traza. Si existe coincidencia de IDs entre fuentes, comprobar su semántica antes de unirlas.

La página de trazas conserva una comparación que dice que los IDs compartidos están por llegar y, a la vez, documenta el enlace Beta opcional. Por ello la afirmación correcta para la sesión es **«correlación disponible cuando se habilita y valida expresamente»**, no «correlación automática en cualquier workspace». Fuente: [client-side / gateway trace linking](https://docs.databricks.com/aws/en/ai-gateway/unified-trace-table#correlate-client-side-and-gateway-traces).

## 9. Preparación de capturas y cierre del ensayo

1. Guardar una ficha del entorno: nube/región, fecha, nombres reales, destino, versiones de CLI/SDK y previews efectivamente activadas.
2. Guardar configuración previa y posterior de límites, identidad de cada agente y presupuesto. No incluir tokens ni secretos.
3. Ensayar con antelación suficiente para que usage y trazas estén disponibles; capturar E1/E2/E3 con sus horas reales.
4. Capturas de reserva: llevar fecha y rótulo **«ensayo previo»**. No presentarlas como resultado de la ejecución en directo.
5. Tras la demo, restaurar solo los límites modificados, verificar la configuración y detener clientes de ensayo. Decidir conservación de evidencias y trazas; la tabla de trazas no tiene limpieza automática por defecto.

**Pendiente de validar en el workspace:** región y disponibilidad, identities/grants, versión real de esquema, destino/modelo, límites efectivos, estado de previews, comportamiento observado de 429, recepción de los registros y cualquier correlación. Este documento valida la documentación y prepara el ensayo; no acredita que la demo se haya ejecutado.
