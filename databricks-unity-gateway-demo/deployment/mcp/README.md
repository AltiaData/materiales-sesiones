# Despliegue reproducible del MCP

**Desplegado y verificado el 27/11/2026, 09:36 UTC.** La aplicación `booking-mcp` y su entorno están en `Succeeded`; la aplicación está `Running`. Endpoint: `https://booking-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp`. Revisión verificada: `booking-mcp--xz2fra0`.

| Recurso | Nombre |
|---|---|
| Grupo | `rg-databricks` |
| Región | `westeurope` |
| ACR | `mallorcamcpgpkxgdo2dxo7s.azurecr.io` |
| Key Vault compartido | `kv-mcp-gpkxgdo2dxo7s` |
| Container Apps Environment | `cae-mallorca-mcp` |
| Identidad de aplicación | `id-mallorca-mcp` |
| Log Analytics | `log-mallorca-mcp` |

Imagen desplegada: `mallorcamcpgpkxgdo2dxo7s.azurecr.io/booking-mcp@sha256:29db0bf92c4b5954f7716c50864df380ea5b36afd7c46ace6cce0f6ceb0ff16a`. Build ACR `cb1`: `Succeeded`. La consola Windows falló al transmitir logs por codificación CP1252, pero el resultado del build remoto y la imagen se comprobaron por separado antes de desplegar.

La suite local del proxy completó 12 pruebas. La suite remota completó 12 comprobaciones, también después de reiniciar la revisión: HTTPS health/readiness, bearer ausente/incorrecto, Host/Origin rechazados, protocolo MCP, reservas flexible/restrictiva, reserva inexistente y dos consultas concurrentes sin mezclar sus resultados. La prueba dentro del contenedor con su identidad administrada obtuvo HTTP200 al leer los dos secretos MCP y HTTP403 para los secretos Revenue/Atención.

Evidencias locales excluidas de Git: `.local/mcp/build-result.json`, `app-status.json`, `foundation-status.json`, `smoke.json`, `smoke-concurrency.json`, `smoke-after-restart.json` y `vault-isolation.json`. La comprobación directa del proveedor se complementa con las pruebas por Unity Gateway del despliegue general. No se ha ensayado rotación de secretos ni rollback a otra imagen; no se presentan como pruebas superadas.

Los secretos OAuth Databricks creados para este ensayo tienen una vigencia de siete días. Su renovación requiere coordinar la nueva credencial con Key Vault y comprobar el runtime antes de que caduquen.

## Repetir el despliegue

Ejecutar desde la raíz del repositorio con una sesión Azure autorizada en la suscripción del workspace. Destino: `rg-databricks`, `westeurope`. Las plantillas no contienen ni modifican el recurso Databricks.

`foundation.bicep` crea ACR Basic sin credenciales de administrador, Key Vault RBAC, identidad de aplicación, Log Analytics y Container Apps Environment. `secret-access.bicep` limita la lectura de esa identidad a `backend-db-client-secret` y `provider-bearer`; los otros secretos del vault no son accesibles para MCP. La identidad es compartida por la Container App; la separación de variables entre sus contenedores no constituye una barrera frente a una intrusión de uno de ellos.

```powershell
$OperatorObjectId = az ad signed-in-user show --query id -o tsv
az deployment group what-if -g rg-databricks -n mallorca-mcp-foundation --template-file deployment/mcp/foundation.bicep --parameters operatorObjectId=$OperatorObjectId
az deployment group create -g rg-databricks -n mallorca-mcp-foundation --template-file deployment/mcp/foundation.bicep --parameters operatorObjectId=$OperatorObjectId --query properties.outputs -o json > .local/mcp/foundation-outputs.json
```

Leer `registryName` de esos outputs. Ejecutar `python deployment/mcp/stage_context.py` para copiar únicamente fuentes de runtime a `.local/mcp/build-context`; construir con `az acr build --registry <registryName> --image booking-mcp:<version> --file services/booking-mcp/Dockerfile .local/mcp/build-context`. Recuperar el digest mediante `az acr repository show --name <registryName> --image booking-mcp:<version> --query digest -o tsv`. En Windows definir `PYTHONUTF8=1` y `PYTHONIOENCODING=utf-8` antes de usar Azure CLI para evitar errores de consola al transmitir logs Linux.

El archivo local de configuración backend debe contener `BACKEND_DB_HOST`, `BACKEND_DB_CLIENT_ID`, `BACKEND_DB_CLIENT_SECRET` y `BACKEND_SQL_HTTP_PATH`. Guardarlo en una carpeta excluida de Git con permisos del usuario. No usar credenciales temporales de usuario ni valores ficticios.

```powershell
.\.venv\Scripts\python.exe deployment/mcp/prepare_app.py --foundation .local/mcp/foundation-outputs.json --backend-config .local/databricks-secrets/mcp-backend.json --image-digest '<sha256:digest>' --output .local/mcp/app.parameters.json
az deployment group create -g rg-databricks -n mallorca-mcp-secret-access --template-file deployment/mcp/secret-access.bicep --parameters vaultName='<vaultName>'
az deployment group what-if -g rg-databricks -n mallorca-mcp-app --template-file deployment/mcp/app.bicep --parameters '@.local/mcp/app.parameters.json'
az deployment group create -g rg-databricks -n mallorca-mcp-app --template-file deployment/mcp/app.bicep --parameters '@.local/mcp/app.parameters.json' --query properties.outputs -o json
```

El preparador escribe el secreto backend y genera el bearer una única vez en Key Vault, sin imprimirlos. Si recibe `runtime.json` completo, también escribe `revenue-db-client-secret` y `atencion-db-client-secret`, cuyos permisos asigna el despliegue Foundry. La conexión de Unity Gateway debe recuperar el secreto `provider-bearer` por una vía autorizada y usar `https://<mcpHost>/mcp`. El ingreso HTTPS apunta al proxy8080. Las variables por contenedor y las sondas están definidas en `app.bicep`.

Verificar 401 sin bearer o con bearer incorrecto, Host/Origin, protocolo MCP y ambas reservas mediante Gateway. Health/readiness no acreditan permiso SQL. Los secretos referenciados sin versión se actualizan según el mecanismo de Container Apps; coordinar rotación con Gateway y reiniciar/revisar la aplicación para asegurar una versión efectiva común.

`python deployment/mcp/smoke.py --host <mcpHost> --vault <vaultUri> --include-sql --output .local/mcp/smoke.json` verifica directamente el endpoint publicado: TLS, 401, Host/Origin, initialize/list, dos reservas y reserva inexistente. Las pruebas mediante Unity Gateway deben ejecutarse adicionalmente. El bearer se lee en memoria; la evidencia no contiene credenciales ni condiciones de reservas.

Los recursos se despliegan de forma incremental. Para volver a una imagen anterior, redeployar `app.bicep` con su digest previo. No eliminar `rg-databricks`: contiene el workspace y recursos de otros componentes.
