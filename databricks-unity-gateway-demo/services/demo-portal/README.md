# Portal ALTIA para probar los agentes

[Abrir el portal](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/). Azure Container Apps sirve la web y su API. **La API invoca ambos agentes exclusivamente mediante Unity Gateway**: Revenue se ejecuta dentro de Databricks Apps y Atención permanece en Microsoft Foundry detrás de un adaptador MCP externo. La interfaz utiliza logotipos originales y colores ALTIA, y admite escritorio y móvil.

Pulsar **Conectar cuenta** con el operador autorizado `mvp@antoniosolidqualitylearning.onmicrosoft.com`. Revenue genera indicadores y un informe del escenario sintético; Atención consulta condiciones y prepara un borrador sujeto a revisión humana. El selector incluye reservas flexible, restrictiva e inexistente. Cada respuesta permite descargar evidencia JSON con los identificadores de correlación; los errores no se convierten en resultados ficticios.

## Contrato y seguridad

| Ruta | Acceso / función |
|---|---|
| `/`, `/static/*` | Web y recursos públicos, sin datos de reservas |
| `/healthz`, `/readyz` | Salud del proceso, sin invocar dependencias de pago |
| `/api/config` | Configuración pública de la SPA, sin secretos |
| `/api/me` | Identidad Entra autorizada |
| `/api/invoke/revenue` | POST autenticado con `{}` |
| `/api/invoke/atencion` | POST autenticado con `booking_id` y `request` |

El navegador utiliza MSAL y Authorization Code con PKCE; la caché de tokens está en `sessionStorage`. La API comprueba firma RS256, issuer, audiencia, tenant, vigencia, versión 2, scope, cliente autorizado y OID incluido en la allowlist. No reenvía el token del usuario a Databricks ni a Foundry. Después de autorizar al usuario, utiliza su propio service principal de Databricks, `sp_mallorca_portal_gateway` (`19ae6295-8927-472c-b1af-5f370c6ae65c`), para obtener y renovar en memoria un token OAuth M2M del workspace.

| Ruta de agente fijada en servidor | Herramienta | Destino de ejecución |
|---|---|---|
| `mallorca_hospitality.ai.revenue_agent_mcp` | `ejecutar_revenue` | Databricks App `mcp-mallorca-revenue` |
| `mallorca_hospitality.ai.atencion_agent_mcp` | `consultar_atencion` | Adaptador MCP externo → Atención en Foundry |

El backend conecta con `/ai-gateway/mcp-services/<servicio>` del workspace, descubre la herramienta esperada y ejecuta su contrato. El navegador no puede elegir URLs, servicios, herramientas, credenciales o sesiones. El resultado incluye `gateway.service`, `gateway.route`, metadatos HTTP observados y `runtime`; los identificadores de petición permiten correlacionar los saltos. Los errores `GATEWAY_ACCESS_DENIED` y `GATEWAY_RATE_LIMITED` conservan la distinción entre bloqueo del punto de entrada y error del agente.

En la prueba real de revocación, Gateway devolvió una **denegación MCP `-32007` transportada mediante HTTP 200**. El portal interpreta ese error de protocolo y devuelve HTTP 403 con `GATEWAY_ACCESS_DENIED` y `gateway_mcp_code=-32007`. Un HTTP 200 de transporte MCP no significa por sí solo que la operación se haya autorizado o ejecutado. Esta clasificación tiene una prueba de regresión con protocolo MCP real.

El principal del portal tiene `USE CATALOG`, `USE SCHEMA` y `EXECUTE` únicamente en los dos servicios MCP de agentes. No recibe `CAN USE` sobre la App de Revenue, acceso a los modelos, SQL ni permisos sobre el MCP de condiciones. Azure Container Apps inyecta el secreto M2M mediante una referencia al secreto `portal-gateway-client-secret` de Key Vault; `id-mallorca-portal` solo requiere lectura de ese secreto y `AcrPull`. La arquitectura híbrida retira a esa identidad el rol Consumer de Foundry.

Gateway utiliza identidades distintas para cada destino. La conexión OAuth de Revenue tiene `CAN USE` en la App; el principal de ejecución de la App lee sus dos vistas y ejecuta `revenue_llm`. La conexión de Atención autentica el adaptador MCP externo, cuya identidad administrada invoca Foundry. Atención conserva su identidad para consumir `atencion_llm` y `condiciones_mcp` mediante Gateway. La autorización de Gateway en este portal se demuestra **por identidad de aplicación**, no por usuario final de Entra.

Revenue no crea sesiones Foundry: devuelve `runtime=databricks_apps` y `session_cleanup=not_applicable`. El adaptador de Atención abre una sesión Foundry nueva y solicita `:stop` al terminar, también si el agente devuelve un error. El cierre es de mejor esfuerzo; `stopped`, `stop_requested`, `pending`, `not_created` y `unknown` distinguen sus resultados. Un corte anterior a recibir el ID depende del vencimiento de inactividad de Foundry. Stop libera cómputo, no elimina los registros de la plataforma.

Estos son **agentes expuestos como operaciones MCP**. No se presentan como invocaciones nativas de Agent Services: la documentación actual limita esos objetos beta al registro y gestión de permisos, sin invocación runtime. Ver [limitaciones de Agent Services](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/agent-services#limitations).

El portal no almacena historial de conversaciones. Los resultados permanecen en la pestaña hasta cerrarla o salir; solo se guardan en el equipo si se descargan. Los logs del backend registran IDs, agente, estado y duración, sin prompts, tokens ni cuerpos. Los servicios dependientes conservan su observabilidad habitual. El contenido de agentes se inserta como texto, con CSP y cabeceras de protección.

Los límites en memoria **por réplica** son una consulta activa por usuario, dos en total y seis por minuto y usuario. Con dos réplicas no constituyen una cuota global ni son controles de Unity Gateway. La llamada MCP tiene un plazo total de 240 segundos; no se reintenta automáticamente la generación. El adaptador de Atención aplica sus propios plazos para Foundry y limpieza.

## Entorno y pruebas locales

Desde la raíz, usar el entorno `.venv` existente (Python 3.12) o crearlo si no existe:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r services/demo-portal/requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m unittest discover -s services/demo-portal/tests -v
node --check services/demo-portal/static/app.js
```

Las pruebas inyectan dobles en memoria, generan claves RSA reales para validar JWT y usan ASGI/HTTP simulado. No existe un parámetro HTTP ni una variable para omitir autenticación. Para probar los agentes reales desde un equipo local, usar el portal o la suite remota:

```powershell
.\.venv\Scripts\python.exe tools/test_portal_remote.py
```

La suite requiere la sesión Azure CLI existente del operador. Obtiene el token delegado solo en memoria, ejecuta llamadas reales de pago y guarda respuestas saneadas en `runs/portal-*/`. Comprueba identidad, rechazos, cifras recalculadas, condiciones de dos reservas, error de reserva inexistente, la ruta observada por Gateway, los dos runtimes correctos y las sesiones de Atención independientes con parada confirmada.

La prueba de gobierno `tools/test_gateway_access_remote.py` revoca temporalmente `EXECUTE` al principal del portal sobre uno de los servicios, comprueba el bloqueo y restaura el permiso previo. Requiere permisos administrativos del operador; coordinarla para que no coincida con otras pruebas o una presentación. No utiliza como prueba de gobierno una denegación local del formulario ni un error de credenciales del destino.

## Evidencias de la arquitectura híbrida

Verificación del 27/11/2026: **25 pruebas locales del portal**, **20 del adaptador de Atención** y **8 de Revenue**, todas PASS; 53 en total para los componentes híbridos. La aceptación del portal completó **14/14 comprobaciones remotas**, incluidas las invocaciones reales de los dos runtimes: [resumen](../../runs/portal-20261127T131518Z/summary.json).

La prueba de gobierno de Revenue completó **denegación y recuperación PASS**: se retiró `EXECUTE`, se observó MCP `-32007` y HTTP 403 del portal, se restauró exactamente el permiso anterior y se ejecutó Revenue otra vez con HTTP 200: [evidencia](../../runs/gateway-access-20261127T130822Z/summary.json). Esta prueba utiliza la revisión del portal `mallorca-demo-portal--0000003`, que corrige la clasificación del error MCP. El ensayo inicial que detectó esa diferencia de protocolo también se conserva; no se presenta como superado.

La misma prueba de Atención también pasó, con permisos restaurados y llamada posterior HTTP 200: [evidencia](../../runs/gateway-access-20261127T131129Z/summary.json). Durante la retirada, Revenue conservó el descubrimiento de su herramienta.

Se retiró Consumer de la identidad Azure del portal y la lectura posterior confirma `AcrPull` y acceso al secreto dedicado de Gateway. La prueba directa de la App de Revenue rechaza al principal del portal con HTTP 401, mientras acepta a la identidad de la conexión. Ver las evidencias de infraestructura e identidades en el [informe de despliegue](../../docs/Despliegue_Azure_verificado.md).

MSAL Browser 4.30.0 LTS está incluido en `static/vendor`, con licencia MIT, origen y hash. No se descarga JavaScript de CDN en cada visita. Las tipografías usan alternativas del sistema si Eddi no está instalada; no se redistribuye la fuente corporativa.

## Imagen y despliegue

El contenedor Python corre como usuario 10001 y escucha en 8080. Desde la raíz:

```powershell
az acr build --registry mallorcamcpgpkxgdo2dxo7s --image demo-portal:<ETIQUETA> --file services/demo-portal/Dockerfile services/demo-portal --no-logs
$portalImageDigest = az acr repository show --name mallorcamcpgpkxgdo2dxo7s --image demo-portal:<ETIQUETA> --query digest -o tsv
.\deployment\portal\deploy.ps1 -ImageDigest $portalImageDigest
```

Sustituir `<ETIQUETA>` por una etiqueta nueva. Ver [infraestructura y permisos](../../deployment/portal/README.md) para aprovisionar identidades y [despliegue verificado](../../docs/Despliegue_Azure_verificado.md) para las evidencias. Las redirecciones autorizadas se limitan al portal y `http://localhost:8080/`; el registro Entra no contiene secretos. Para añadir participantes, actualizar la lista de OID en `.local/portal/identity.json` y volver a desplegar con el digest vigente. No basta con pertenecer al tenant.
