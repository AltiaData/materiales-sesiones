# Atención externa en Foundry, invocada mediante MCP

Adaptador MCP Streamable HTTP de la operación `consultar_atencion(booking_id, request, request_id)`. El agente sigue ejecutándose en Microsoft Foundry. Unity Gateway registra este servidor como el servicio MCP `mallorca_hospitality.ai.atencion_agent_mcp`; el portal consume ese servicio gobernado.

El adaptador admite exclusivamente Atención y devuelve un objeto estructurado con `status`, `body`, `request_id`, `runtime=microsoft_foundry`, `elapsed_ms`, `invocation_id`, `session_id` y `session_cleanup`. Un error funcional del agente conserva su código en `status`/`body`; el transporte MCP puede responder HTTP 200 porque transporta un resultado de herramienta válido.

El host público es `https://atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp`. `/healthz` y `/readyz` son públicas. Todas las rutas MCP exigen un bearer dedicado, Host correcto y Origin autorizado cuando se envía. El bearer se referencia desde Key Vault y nunca se incluye en código, imagen o evidencias. Se limita la entrada a 16 KiB y las consultas concurrentes a dos por réplica.

La identidad administrada `id-atencion-adapter` obtiene tokens de Foundry. Cada llamada crea una sesión nueva; al terminar solicita `:stop`, también si el agente devuelve error. La parada es de mejor esfuerzo y su estado queda explícito. Si ocurre un timeout antes de poder devolver el identificador, `session_cleanup=unknown` evita afirmar que no se creó una sesión; Foundry deberá aplicar su expiración por inactividad si no se pudo detener. No se comparten sesiones, no se reenvía el token del usuario y no se aceptan endpoints ni nombres de agente aportados por el cliente. Los logs registran IDs y estados, sin prompts ni credenciales.

## Validación local

```powershell
.\.venv\Scripts\python.exe -m pip install -r services/atencion-agent-mcp/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s services/atencion-agent-mcp/tests -q
```

20 pruebas cubren protocolo MCP real sobre ASGI, autenticación, Host/Origin, tamaño, contrato, errores, aislamiento de sesión y parada, además del arranque real del cliente asíncrono Azure Identity. Las dependencias incluyen explícitamente `aiohttp`.

Ver [infraestructura y despliegue](../../deployment/atencion-agent-mcp/README.md).
