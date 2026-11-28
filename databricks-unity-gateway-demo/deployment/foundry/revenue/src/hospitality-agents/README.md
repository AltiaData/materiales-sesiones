# Adaptadores Foundry para Revenue y Atención

El mismo código se publica como dos Hosted Agents con `MALLORCA_AGENT_ROLE=revenue` y `MALLORCA_AGENT_ROLE=atencion`. Expone el protocolo Invocations 2.0.0 mediante `InvocationAgentServerHost`. Mantiene las funciones y validaciones de `demo_unity_gateway`; no incorpora un bucle de herramientas abierto.

Antes de empaquetar, ejecutar desde la raíz del repositorio:

```powershell
.\.venv\Scripts\python.exe tools/stage_agents.py
```

El script copia cinco módulos permitidos a `_demo/`. Ese directorio está excluido de Git e incluido en el paquete mediante `.agentignore`. No copia `.env`, credenciales, notebooks ni pruebas. Repetir el staging cuando cambien los módulos originales. `uv.lock` fija la resolución para Python 3.12–3.13; el runtime de despliegue propuesto es `python_3_13`.

## Configuración independiente por agente

Ambos servicios requieren `MALLORCA_AGENT_ROLE`, `KEY_VAULT_URL`, `DB_CLIENT_SECRET_NAME`. `MALLORCA_AUTH_MODE` debe omitirse o ser `oauth-m2m`; `azure-cli-user` se rechaza. Solo se admite el catálogo `mallorca_hospitality` de esta demo.

| Agente | Variables adicionales |
|---|---|
| Revenue | `REVENUE_DB_HOST`, `REVENUE_DB_CLIENT_ID`, `REVENUE_SQL_WAREHOUSE_ID`; `REVENUE_MODEL_SERVICE` opcional, predeterminado `mallorca_hospitality.ai.revenue_llm`. |
| Atención | `ATENCION_DB_HOST`, `ATENCION_DB_CLIENT_ID`; `MCP_SERVICE_NAME` y `ATENCION_MODEL_SERVICE` opcionales, predeterminados `mallorca_hospitality.ai.condiciones_mcp` y `mallorca_hospitality.ai.atencion_llm`. |

Foundry reserva todos los nombres con prefijo `AGENT_` y `FOUNDRY_` en el mapa `env`. Por ello se utilizan los nombres anteriores; las claves legacy `AGENT_DB_*` solo existen en un diccionario interno para reutilizar el cliente Databricks. [Referencia azure.yaml](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/azure-yaml-reference#platform-environment-identity-and-endpoints).

El secreto OAuth se obtiene de Key Vault en la primera petición válida y se conserva en memoria por proceso. Esto permite iniciar el servidor mientras se propagan los permisos; las sondas de plataforma no ejecutan SQL ni inferencia. Se utiliza `ManagedIdentityCredential` explícito: el token service de Foundry selecciona la identidad de la instancia del agente, no la identidad del proyecto. No hay fallback a identidades de desarrollo ni de entorno. [Token service de Hosted Agents](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agent-token-service).

Asignar `Key Vault Secrets User` a esa identidad con ámbito ARM del secreto correspondiente (`<vault-resource-id>/secrets/<secret-name>`), no al proyecto completo. `SecretClient` solicita el token de audiencia Key Vault. No se carga configuración local ni se modifica `os.environ` por petición.

Tras rotar el secreto, reiniciar o crear una nueva versión/sesión del agente para refrescar la caché del proceso. Los errores de credencial devuelven `DEPENDENCY_FAILED` sin exponer valores ni mensajes de excepción.

## Contratos de invocación

Revenue acepta exclusivamente un objeto vacío:

```json
{}
```

Atención exige exactamente estas dos propiedades:

```json
{"booking_id":"900020001","request":"Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?"}
```

No se admiten SQL, URLs, servicios, modo offline ni credenciales en la petición. El cuerpo está limitado a 16 KiB. Los errores de entrada devuelven 400, exceso de tamaño 413 y fallos de dependencias 502; no se genera borrador al fallar MCP o sus validaciones. Cada petición tiene un `run_id` propio y las instancias de autenticación se crean por invocación, sin compartir conversaciones.

Revenue devuelve su informe completo; Atención devuelve condiciones, borrador, `human_review_required=true` y eventos HTTP seguros. El `run_id` sigue siendo una etiqueta de aplicación, no un identificador de traza oficial de Azure.

## Pruebas locales

```powershell
# Desde la raíz del repositorio, después del staging
.\.venv\Scripts\python.exe -B -m unittest discover -s deployment/foundry/revenue/src/hospitality-agents/tests -v
```

Las diez pruebas de runtime verifican entradas cerradas, aislamiento por solicitud, ausencia de cambios en el entorno, secreto cacheado y errores redactados. Cuatro pruebas adicionales usan el SDK Foundry real sobre ASGI en memoria: `/readiness`, despacho de `/invocations`, JSON inválido y límite del cuerpo. Para ejecutar las 14, usar el Python del entorno aislado de este directorio:

```powershell
.\deployment\foundry\revenue\src\hospitality-agents\.venv\Scripts\python.exe -B -m unittest discover -s deployment/foundry/revenue/src/hospitality-agents/tests -v
```

Las dependencias remotas se simulan en estas pruebas; las pruebas de publicación y llamadas reales se ejecutan por separado. El SDK 2.1.0 expone `/readiness`; no se debe configurar una sonda `/liveness` que no existe.
