# Portal ALTIA en Azure

El portal se publica en `rg-databricks` como Azure Container App `mallorca-demo-portal`, reutilizando `cae-mallorca-mcp` y el ACR existente. Su API llama exclusivamente a los dos servicios MCP de Unity Gateway. Revenue se ejecuta en Databricks Apps; Atención en Foundry mediante su adaptador MCP. El portal ya no tiene permiso Consumer ni cliente de invocación directa de Foundry.

| Configuración | Valor |
| --- | --- |
| URL pública | https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io |
| Registro SPA/API Entra | `mallorca-demo-portal` |
| Tenant | `6d20de0d-7ad9-4987-a70d-4f3e06b8194a` |
| Client ID SPA/API | `25eb0767-4539-4d2d-94bb-6ddf4b7ce071` |
| Scope delegado | `api://25eb0767-4539-4d2d-94bb-6ddf4b7ce071/access_as_user` |
| Identidad administrada | `id-mallorca-portal` |
| Client ID identidad administrada | `bd0368ea-e23b-432b-8b84-090f23ac3c9b` |
| Principal ID identidad administrada | `2a0be96b-a8ab-42ce-9943-cec8d0dfc431` |
| Workspace Gateway | https://adb-7405608238709314.14.azuredatabricks.net |
| Principal Databricks del portal | `sp_mallorca_portal_gateway`, client ID `19ae6295-8927-472c-b1af-5f370c6ae65c` |
| Servicios de agentes | `mallorca_hospitality.ai.revenue_agent_mcp`, `mallorca_hospitality.ai.atencion_agent_mcp` |
| Imagen | `mallorcamcpgpkxgdo2dxo7s.azurecr.io/demo-portal@sha256:39e2052ed27e6134d73eb56a40d4f420d2ef91678e8b2b09098564c296df3ec6` |
| Estado publicado | Lectura de Azure en `.local/hybrid/portal-deployed.json` |

## Autenticación y permisos

La SPA usa Authorization Code con PKCE, un registro de un único tenant y ningún secreto. Solo se aceptan las redirecciones HTTPS del portal y `http://localhost:8080/` para desarrollo local. El backend verifica firma, emisor, audiencia, caducidad, scope `access_as_user` y una lista explícita de usuarios. La lista inicial contiene únicamente el operador `d739fce8-b841-4f06-a7a7-d0cf980eab14`. Tener una cuenta en el tenant no basta para invocar el portal.

La identidad administrada tiene exactamente estas asignaciones:

| Rol | Ámbito | Finalidad |
| --- | --- | --- |
| `AcrPull` (`7f951dda-4ed3-4680-a7ca-43fe172d538d`) | ACR `mallorcamcpgpkxgdo2dxo7s` | Descargar la imagen, sin credenciales del registro |
| `Key Vault Secrets User` (`4633458b-17de-408a-b874-0445c86b69e6`) | Secreto `portal-gateway-client-secret` en `kv-mcp-gpkxgdo2dxo7s` | Container Apps resuelve el secreto OAuth dedicado del portal |

El principal Databricks del portal tiene uso del catálogo/esquema y `EXECUTE` sobre los dos servicios MCP. No se le concede `CAN USE` de Revenue App, acceso a las conexiones de destino, SQL o los modelos. Gateway ve esta identidad de aplicación; no se delega la identidad Entra del usuario final. `gateway.py` renueva OAuth M2M y fija las rutas y herramientas; no hay fallback directo a los agentes. La gestión de sesiones Foundry corresponde al adaptador de Atención.

La migración retiró explícitamente la asignación Consumer anterior de la MI del portal. Un despliegue Bicep incremental no borra roles que desaparezcan del template: si se reproduce la migración sobre un entorno antiguo, leer las asignaciones de esa MI y retirar únicamente el rol `eed3b665-ab3a-47b6-8f48-c9382fb1dad6` en el proyecto `mallorca-demo`, después de validar la nueva ruta. No quitar ese rol a la identidad del adaptador.

Se ha preautorizado la propia SPA y el cliente público Azure CLI (`04b07795-8ddb-461a-bbee-02f9e1bf7b46`) exclusivamente para este scope. Esto permite las pruebas con la sesión del operador existente; no concede acceso a Microsoft Graph u otras APIs. El registro no contiene certificados ni contraseñas de aplicación. Los tokens no se guardan en las evidencias.

## Aprovisionamiento reproducible

Ejecutar desde la raíz del repositorio con la sesión de Azure CLI existente y el entorno `.venv` preparado. La cuenta de despliegue necesita permisos para crear aplicaciones de Entra, recursos y asignaciones RBAC. El script de identidad no inicia sesión ni crea secretos.

```powershell
.\.venv\Scripts\python.exe tools/configure_portal_identity.py --allow-cli-test-client
.\.venv\Scripts\python.exe tools/configure_hybrid_gateway.py principals
az deployment group create --resource-group rg-databricks --name mallorca-portal-foundation --template-file deployment/portal/foundation.bicep --query properties.outputs -o json
```

El registro Entra conserva sus identificadores en `.local/portal/identity.json`; el estado público de Gateway está en `.local/hybrid/gateway.json`. Las credenciales OAuth se guardan únicamente en `.local/databricks-secrets/hybrid.json`, carpeta protegida por ACL y excluida de Git. `principals` no renueva secretos existentes automáticamente. Antes de desplegar el portal, publicar Revenue App y el adaptador de Atención y registrar ambos con `configure_hybrid_gateway.py register`; ver el [informe actual](../../docs/Despliegue_Azure_verificado.md).

Construir y publicar la imagen desde `services/demo-portal` siguiendo su README. Resolver el digest del artefacto y desplegar la referencia inmutable:

```powershell
$portalImageDigest = az acr repository show --name mallorcamcpgpkxgdo2dxo7s --image demo-portal:<ETIQUETA> --query digest -o tsv
.\deployment\portal\deploy.ps1 -ImageDigest $portalImageDigest -WhatIfOnly
.\deployment\portal\deploy.ps1 -ImageDigest $portalImageDigest
```

`deploy.ps1` ejecuta what-if, despliega el contenedor, guarda la lectura de estado y espera una respuesta saludable de `/healthz`. El contenedor escucha en 8080, expone solo HTTPS, usa 0,5 vCPU y 1 GiB, y escala entre 0 y 2 réplicas. Las sondas usan `/healthz`. La primera petición tras inactividad puede requerir arranque del contenedor y del agente.

## Verificación

```powershell
Invoke-RestMethod https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/healthz
az containerapp show --resource-group rg-databricks --name mallorca-demo-portal --query '{state:properties.provisioningState,revision:properties.latestReadyRevisionName,image:properties.template.containers[0].image}' -o json
az role assignment list --assignee 2a0be96b-a8ab-42ce-9943-cec8d0dfc431 --all --query '[].{role:roleDefinitionName,scope:scope}' -o json
```

Para las pruebas autenticadas desde Python, obtener en memoria `AzureCliCredential(tenant_id=TENANT).get_token('api://25eb0767-4539-4d2d-94bb-6ddf4b7ce071/.default')`. El token debe tener audiencia igual al client ID, versión `2.0`, scope `access_as_user` y OID del operador. El frontend solicita el scope delegado explícito mediante MSAL.

Las evidencias de identidad Entra permanecen en `.local/portal/`; las de la migración en `.local/hybrid/`. Ambas carpetas están excluidas de Git. Ejecutar `tools/test_portal_remote.py` para validar las dos rutas gobernadas y `tools/test_gateway_access_remote.py --agent revenue` para comprobar la retirada/restauración de `EXECUTE` durante una ventana exclusiva de ensayo. Gateway puede transportar la denegación como MCP `-32007` dentro de HTTP200; el portal la presenta como HTTP403 con el código original.

Las pruebas de infraestructura incluyen salud, frontend/configuración y API sin token. El cliente del portal actual utiliza HTTPX y MCP; no requiere Azure Identity asíncrono para invocar Foundry. La incidencia inicial de `aiohttp` corresponde al despliegue anterior y se conserva en su informe histórico.

La suite final híbrida de la revisión `mallorca-demo-portal--0000003` [portal-20261127T131518Z](../../runs/portal-20261127T131518Z/summary.json) pasó 14/14 comprobaciones: Revenue en Databricks Apps, Atención en Foundry y caso negativo. Solo Atención crea sesiones Foundry. El informe de despliegue recoge la aceptación final y las evidencias de denegación; las pruebas previas del portal directo se conservan como históricas.
