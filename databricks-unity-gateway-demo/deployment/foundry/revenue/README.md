# Agentes Mallorca publicados en Microsoft Foundry

**Arquitectura vigente del 27/11/2026:** solo Atención participa desde Foundry, mediante el [adaptador MCP](../../../services/atencion-agent-mcp/README.md). Revenue se ejecuta ahora en [Databricks Apps](../../../services/revenue-databricks/README.md). La definición de Revenue de este proyecto se conserva para recuperación y no pertenece al recorrido activo. Los comandos que despliegan ambos agentes corresponden al despliegue inicial; consultar el [estado verificado](../../../docs/Despliegue_Azure_verificado.md).

Este proyecto azd contiene los servicios `revenue` y `atencion`, que reutilizan el código de `demo_unity_gateway` y llaman a Databricks mediante identidades OAuth M2M independientes. La infraestructura usa el grupo existente `rg-databricks` y referencia su recurso de grupo sin modificarlo.

- Cuenta Foundry: `cog-47pfytwexb54e`.
- Proyecto: `mallorca-demo`, West Europe.
- Protocolo: Invocations 2.0.0; código Python 3.13 con dependencias fijadas en `uv.lock`.
- Secretos: Key Vault `kv-mcp-gpkxgdo2dxo7s`; cada identidad de agente solo recibe permiso sobre su secreto individual.
- Los Model Services y el MCP siguen pasando por Unity Gateway. No se configura un modelo Foundry de inferencia o evaluación en este proyecto.

## Preparar y desplegar una nueva versión

Desde la raíz del repositorio, actualizar el paquete de los cinco módulos compartidos y la configuración no secreta:

```powershell
.\.venv\Scripts\python.exe tools/stage_agents.py
.\.venv\Scripts\python.exe tools/configure_foundry_environment.py --vault-url https://kv-mcp-gpkxgdo2dxo7s.vault.azure.net
Set-Location deployment/foundry/revenue
azd provision --preview --no-prompt
# Solo si cambia la infraestructura:
azd provision --no-prompt
azd deploy revenue --no-prompt
azd deploy atencion --no-prompt
```

`configure_foundry_environment.py` lee los IDs públicos de `.local/databricks-secrets/runtime.json`; los valores de los secretos no se copian a azd. En otro equipo, establecer las cinco coordenadas no secretas mediante `azd env set` según `azure.yaml`, y usar un acceso autorizado al proyecto y al vault existente.

El entorno azd local se llama `mallorca-demo`. Sus archivos `.azure/` no se versionan. En este equipo azd usa la sesión Azure CLI autorizada mediante `auth.useAzCliAuth=true`; no se distribuye ninguna sesión de usuario a los agentes.

La plantilla Bicep fue generada con `microsoft.foundry 1.2.0` y adaptada para usar el grupo existente. `infra/agent-secrets.bicep` se aplica por separado después de obtener `instance_identity.principal_id` de cada agente mediante la API Foundry; esos IDs no son las identidades de Databricks ni la identidad del proyecto.

## Invocar y probar

Los contratos están en [src/hospitality-agents/README.md](src/hospitality-agents/README.md): Revenue acepta `{}`; Atención exige `booking_id` y `request`. Las respuestas nunca modifican precios ni reservas.

Desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe tools/test_foundry_remote.py --timeout 240
```

El script genera evidencias locales fechadas en `runs/`. Prueba ambos endpoints sin autenticación, los tres recorridos positivos, reserva inexistente y entradas inválidas. Abre una sesión nueva por agente para validar la versión seleccionada actualmente, evitando reutilizar sesiones de versiones anteriores.

Para repetir la prueba acotada de límites, reservar una ventana sin otras inferencias de la demo y ejecutar desde la raíz:

```powershell
.\.venv\Scripts\python.exe tools/test_gateway_limits_remote.py --tenant-id 6d20de0d-7ad9-4987-a70d-4f3e06b8194a
```

La herramienta aplica temporalmente 3/30 solicitudes por minuto, conserva el resto de reglas y restaura la configuración original con `etag`. Un 429 del proveedor no demuestra un límite de Gateway: revisar su mensaje y la evidencia. Los [resultados del despliegue](../../../docs/Despliegue_Azure_verificado.md) distinguen ambas causas y la limitación de acceso a los registros de sistema.

Las sesiones Foundry se suspenden al vencer su tiempo de inactividad. Una actualización de endpoint no cambia la versión de una sesión ya creada; para revisar una versión nueva, crear una sesión nueva. Tras rotar un secreto OAuth, iniciar procesos/sesiones nuevos para refrescar la caché de Key Vault.

## Alcance del ciclo de vida

Este grupo también contiene Databricks y MCP. El procedimiento de retirada debe seleccionar únicamente los recursos de la demo que se quieran retirar; eliminar el grupo completo afectaría al workspace. Las versiones anteriores de los agentes se conservan para restaurar un selector concreto del endpoint cuando sea necesario.

Referencia del runtime y del scaffolding: [Microsoft Foundry samples](https://github.com/microsoft-foundry/foundry-samples/tree/main/samples/python/hosted-agents/bring-your-own/invocations/toolbox). La aplicación final conserva la ejecución determinista de esta demo y no incorpora las herramientas web del ejemplo.
