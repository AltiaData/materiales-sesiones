# Booking MCP en Azure Container Apps

Una Container App usa dos contenedores de la misma imagen, que comparten red:

| Contenedor | Comando | Puerto |
|---|---|---|
| backend | `python /app/backend.py` | `127.0.0.1:8000`, sin ingreso |
| proxy | `python /app/proxy.py` | `0.0.0.0:8080`, ingreso HTTPS Azure |

Construir desde la raíz con `services/booking-mcp/Dockerfile`. El backend conserva el código original y lee solo variables inyectadas; no carga `.env`. El proxy exige un bearer ASCII de al menos 32 caracteres, comprueba Host, conserva Origin para FastMCP y elimina Authorization antes de llamar a loopback. No registra solicitudes ni secretos. Solo `/mcp` acepta operaciones MCP; `/healthz` indica liveness y `/readyz` comprueba el socket del backend sin consultar datos ni modelos. El proxy reenvía las respuestas en streaming con timeout de lectura de 120 segundos.

Configurar ingreso externo con `targetPort=8080`, TLS obligatorio y `allowInsecure=false`. No publicar 8000 ni otros puertos. Configurar liveness GET `/healthz` y readiness/startup GET `/readyz` en el proxy. No configurar una sonda externa al puerto 8000: el backend solo escucha en loopback y su disponibilidad se comprueba mediante `/readyz`. La identidad de cada contenedor y sus secretos deben limitarse a su función.

Variables backend: `MALLORCA_AUTH_MODE=oauth-m2m`, `BACKEND_DB_HOST`, `BACKEND_DB_CLIENT_ID`, `BACKEND_DB_CLIENT_SECRET`, `BACKEND_SQL_HTTP_PATH`, `BOOKING_CATALOG=mallorca_hospitality`, `MCP_PUBLIC_HOST`, `MCP_BIND_HOST=127.0.0.1`.

Variables proxy: `MCP_PUBLIC_HOST` (FQDN del ingreso, sin esquema) y `MCP_PROVIDER_BEARER` mediante referencia a secreto de Container Apps/Key Vault. El proxy no necesita las credenciales Databricks. Configurar el mismo bearer en la conexión de Unity Gateway; no habilitar autenticación Entra integrada como sustituto de este bearer opaco.

El FQDN puede obtenerse creando primero la Container App sin tráfico de aplicación habilitado y luego configurando ambos contenedores, o mediante un dominio personalizado conocido. No dejar una revisión sin autenticación. Fijar el digest de imagen en cada revisión desplegada. La etiqueta base `python:3.12-slim` se resuelve durante la compilación; registrar su digest y las dependencias Linux resueltas en la evidencia de build.

Pruebas locales desde la raíz:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s services/booking-mcp/tests -v
```

Estas pruebas no acreditan TLS Azure, credenciales reales, conectividad Gateway→MCP ni permisos SQL; deben completarse tras desplegar.
