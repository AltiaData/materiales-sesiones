# Adaptador MCP de Atención en Azure

Container App `atencion-agent-mcp`, región West Europe, grupo `rg-databricks`, entorno compartido `cae-mallorca-mcp`. La imagen se publica en el ACR existente con referencia por digest. El contenedor ejecuta Python como usuario 10001, usa 0,5 vCPU/1 GiB y escala entre 0 y 2 réplicas.

`foundation.bicep` crea `id-atencion-adapter` y solo concede:

| Rol | Ámbito |
|---|---|
| Foundry Agent Consumer | Proyecto `cog-47pfytwexb54e/mallorca-demo` |
| AcrPull | ACR `mallorcamcpgpkxgdo2dxo7s` |
| Key Vault Secrets User | Secreto individual `atencion-adapter-bearer` |

El secreto se crea en `kv-mcp-gpkxgdo2dxo7s` mediante la identidad del operador existente y se conserva al repetir el despliegue. No se guarda en disco. `app.bicep` utiliza una referencia Key Vault asociada a la identidad administrada. El adaptador no recibe secretos de Databricks.

Desde la raíz del repositorio, con Azure CLI ya autenticado:

```powershell
.\.venv\Scripts\python.exe tools/deploy_atencion_adapter.py --tag 20261127-hybrid-v1
.\.venv\Scripts\python.exe deployment/atencion-agent-mcp/smoke.py --invoke
```

El despliegue guarda los outputs, digest, what-if, estado y comprobación de salud en `.local/hybrid/atencion-adapter/`. El smoke con `--invoke` ejecuta dos casos reales de pago (reserva flexible e inexistente), comprueba la respuesta estructurada y la parada de las sesiones, y guarda únicamente metadatos de correlación. Las pruebas a través de Unity Gateway y el portal se documentan en el informe general del despliegue.

La conexión HTTP de Unity Catalog guarda el bearer del adaptador y el servicio MCP selecciona únicamente `consultar_atencion`. El portal no necesita permiso directo sobre Foundry ni sobre este secreto. La configuración de estos recursos Unity Catalog pertenece al despliegue general híbrido.

## Publicación verificada el 27/11/2026

- Endpoint: `https://atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp`.
- Revisión: `atencion-agent-mcp--0000001`, saludable y en ejecución.
- Imagen: `mallorcamcpgpkxgdo2dxo7s.azurecr.io/atencion-agent-mcp@sha256:a491e1f5353aedaa9fd2785c137bec6f95d97e654a3942f8f09d2f85e7ec0eed`.
- Identidad: client ID `5b09bb68-ba83-44ff-9f3d-589e5e86bf39`, principal ID `71a7a11d-6481-4a15-91a1-c40da4639ffc`.
- 20 pruebas locales PASS y 7 comprobaciones remotas PASS: salud, dos rechazos de bearer, initialize, herramienta única, reserva flexible y reserva inexistente.

La reserva flexible devolvió `status=200`; la inexistente devolvió `status=502` con `MCP_TOOL_ERROR`, ambos transportados como resultados MCP HTTP 200. Las dos invocaciones tuvieron sesiones distintas y `session_cleanup=stopped`. Evidencia: `.local/hybrid/atencion-adapter/smoke-20261127T125742Z.json`, `app-status.json` y `roles.json`. Estas pruebas directas aíslan el adaptador; las pruebas de gobierno extremo a extremo requieren la ruta del portal por Unity Gateway.
