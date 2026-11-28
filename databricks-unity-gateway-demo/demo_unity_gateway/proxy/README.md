# Proxy HTTPS del MCP externo

[booking_mcp.py](../booking_mcp.py) es un backend interno sin autenticación bearer propia. El proxy debe autenticar **cada solicitud** antes de entregarla a `/mcp`; el agente de Atención solo conoce OAuth Databricks y nunca este bearer externo. El ejemplo Caddy es para un ensayo, no una configuración de producción validada.

## Montaje preferido: mismo host o espacio de red

1. Iniciar el backend con `MCP_BIND_HOST=127.0.0.1` (valor predeterminado). No publicar el puerto 8000.
2. En ese mismo host/espacio de red, configurar DNS y certificado público válido de `MCP_PUBLIC_HOST`; Caddy puede gestionar TLS si la infraestructura permite su validación. Exponer solo el proxy HTTPS.
3. Inyectar en el proceso Caddy `MCP_PUBLIC_HOST` y un `MCP_PROVIDER_BEARER` aleatorio dedicado de al menos 32 caracteres Base64 URL-safe. Obtenerlo de un almacén autorizado; no ponerlo en el Caddyfile, `.env` de los agentes, historial de comandos ni materiales del evento.
4. Guardar ese mismo bearer en la conexión HTTP de Unity Gateway. No reutilizar los secretos OAuth del agente ni del principal SQL.
5. Validar localmente el Caddyfile y hacer pruebas negativas y positivas antes de registrar el servicio. El binario Caddy no estaba instalado en el entorno donde se preparó el ejemplo; su configuración aún necesita validación.

Comprobación de arranque en PowerShell **desde la raíz de `databricks-unity-gateway-demo`**, una vez que el servicio/almacén haya inyectado las variables (no contiene ni imprime el token). El archivo de configuración es [Caddyfile.example](Caddyfile.example):

```powershell
if ($env:MCP_PROVIDER_BEARER -notmatch '^[A-Za-z0-9_-]{32,}$') {
    throw 'Falta un bearer dedicado válido; no iniciar el proxy.'
}
if ($env:MCP_PUBLIC_HOST -notmatch '^[A-Za-z0-9.-]+$' -or $env:MCP_PUBLIC_HOST -notmatch '\.') {
    throw 'Falta el nombre DNS público del MCP; no iniciar el proxy.'
}
caddy validate --config .\demo_unity_gateway\proxy\Caddyfile.example --adapter caddyfile
if ($LASTEXITCODE -ne 0) { throw 'La configuración del proxy no se ha validado.' }
caddy run --config .\demo_unity_gateway\proxy\Caddyfile.example --adapter caddyfile
```

El ejemplo deshabilita la API de administración y la persistencia del JSON resuelto, no habilita logs de acceso ni depuración y retira `Authorization` antes de reenviar. No usar `caddy adapt` para imprimir o guardar la configuración resuelta con el bearer. El token permanece en la memoria y el entorno del proceso; aplicar controles del host y rotación. La comparación por cabecera es una protección mínima para el ensayo, no sustituye un proveedor de identidad de producción. [Variables y expansión](https://caddyserver.com/docs/caddyfile/concepts#environment-variables), [opciones globales](https://caddyserver.com/docs/caddyfile/options), [matcher de cabecera](https://caddyserver.com/docs/caddyfile/matchers#header).

## Ruta y cabeceras que deben conservarse

La URL externa exacta es `https://<MCP_PUBLIC_HOST>/mcp`, sin barra final. El proxy conserva método y cuerpo, las cabeceras del protocolo MCP y `Origin` si existe; no redirige `/mcp` ni reescribe la ruta. Normaliza `Host` al valor permitido `127.0.0.1:8000` y mantiene el streaming. El backend conserva la protección frente a DNS rebinding y solo acepta el origen HTTPS público configurado. [Reverse proxy y cabeceras](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Si proxy y backend están en espacios de red distintos, loopback no conecta ambos procesos. Usar una IPv4 privada concreta en `MCP_BIND_HOST` y configurar el upstream/Host del proxy con esa IP y puerto; el script admite loopback o redes RFC1918 y rechaza IP pública y `0.0.0.0`. Restringir el puerto 8000 al proxy mediante reglas de red. Como alternativa, compartir el espacio de red y conservar loopback. No añadir comodines a Host/Origin.

## Validación previa al ensayo

- Sin bearer y con bearer incorrecto: el proxy devuelve 401 sin alcanzar el backend.
- Con bearer correcto: `initialize`, `tools/list` y `tools/call` funcionan; solo aparece `get_booking_conditions` tras registrar y seleccionar la herramienta en Unity Gateway.
- `Host` o `Origin` no autorizados no se aceptan en el backend.
- El puerto 8000 no es accesible desde fuera de la red del proxy.
- Las llamadas normales de Atención usan `https://<workspace>/ai-gateway/mcp-services/...`, nunca el host del proveedor. El principal backend solo puede leer la vista y usar el warehouse.

Los scripts adjuntan `run_id`, `event=mallorca_demo` y `agent=atencion` mediante `Databricks-Ai-Gateway-Request-Tags` a MCP y modelo. El formato del header está documentado; comprobar en el ensayo su persistencia para las filas MCP del workspace y la latencia de observabilidad. No confundir el `run_id` generado por la aplicación con un request ID del servidor. [Seguimiento y request tags](https://docs.databricks.com/aws/en/ai-gateway/usage-tracking).
