# Publicar los agentes en Foundry y el MCP en Azure Container Apps

Fecha de revisión: 27/11/2026. **Documento histórico de la propuesta previa al despliegue.** El estado inicial y las acciones pendientes descritas a continuación corresponden a ese momento. Tras la autorización posterior, se han publicado los recursos; consultar el [informe de despliegue y pruebas](Despliegue_Azure_verificado.md) para el estado vigente.

**Recomendación:** publicar Revenue y Atención como dos Hosted Agents de Microsoft Foundry y `booking_mcp.py` como servicio en Azure Container Apps, con los recursos de aplicación en **`rg-databricks`**, donde reside el workspace **`wsmvp`**. Conservar SQL y Unity Catalog para los datos, y Unity Gateway para las llamadas a modelos y al MCP. Esta opción mantiene las validaciones deterministas y la demostración de aislamiento y límites del repositorio.

## El grupo de destino está identificado

Las consultas de solo lectura `az resource list` y `az resource show` han identificado:

| Dato | Resultado observado |
|---|---|
| Workspace | `wsmvp` |
| Grupo del recurso workspace | `rg-databricks` |
| Región | `westeurope` |
| Grupo administrado por Databricks | `databricks-rg-wsmvp-fid6xttujtkx4` |
| Recursos enumerados en `rg-databricks` | Únicamente `Microsoft.Databricks/workspaces/wsmvp` |
| Correspondencia con configuración local | Los tres hosts configurados coinciden con el workspace consultado |

El grupo administrado queda fuera del despliegue: Azure Databricks protege su infraestructura y no permite modificarla libremente. Los recursos nuevos deben estar en el grupo del workspace que administra el cliente. [Documentación de Databricks](https://learn.microsoft.com/en-us/azure/databricks/scenarios/quickstart-create-databricks-workspace-vnet-injection).

La respuesta ARM devolvió `publicNetworkAccess=null`; eso no acredita conectividad pública ni privada. Tampoco se han actualizado las comprobaciones de catálogo, servicios o permisos registradas el 23/11/2026. La enumeración solo cubre el grupo indicado y la visibilidad de la sesión actual.

Compartir grupo de recursos organiza ciclo de vida, permisos y costes; no crea conectividad ni concede permisos de Unity Catalog. Foundry y Container Apps también usan infraestructura administrada: el requisito se aplica a los recursos de aplicación que desplegamos, no a todos los recursos internos del proveedor.

## El código permite conservar la lógica y añadir alojamiento

| Evidencia del repositorio | Implicación para la migración |
|---|---|
| `revenue_demo.py::build_report` ejecuta dos SQL fijos, llama a `validate_scenario` y después al modelo | Mantener este orden dentro del agente; no sustituir las comprobaciones por instrucciones al LLM. |
| `atencion_demo.py::run_attention` recupera y valida condiciones antes de `generate_draft` | El agente publicado debe fallar antes de inferir si falta la reserva o el contrato no es válido. |
| `gateway_client.py::chat` y `atencion_demo.py::generate_draft` usan `/ai-gateway/mlflow/v1/chat/completions` | Hospedar en Foundry no exige cambiar automáticamente el proveedor de inferencia. |
| `check_booking_mcp.py::fetch_booking_conditions` usa `/ai-gateway/mcp-services/<servicio>` | Conservar ese salto para mantener gobierno y evidencia MCP de Unity Gateway. |
| `booking_mcp.py::create_server` usa FastMCP, `stateless_http=True` y `json_response=True` | El transporte ya es apropiado para un servicio remoto; falta empaquetado y operación. |
| `BackendSettings.from_env` rechaza `0.0.0.0` y solo acepta loopback o IPv4 privada | El ingreso directo habitual de un contenedor requiere cambiar esa validación, o conservar loopback con proxy en la misma réplica. |
| El backend no verifica bearer; `proxy/Caddyfile.example` lo comprueba y reenvía a loopback | No publicar el puerto 8000 directamente. El ejemplo Caddy actual tampoco es una configuración preparada para el ingreso TLS de Container Apps. |
| `auth_runtime.py` admite `oauth-m2m` y `azure-cli-user` | Mantener M2M en servicios; la sesión Azure CLI del desarrollador no sirve como identidad desplegada. |
| No hay Dockerfiles, manifiestos Foundry, Bicep ni pipeline | La publicación requiere esos componentes; instalar dependencias no la resuelve. |

Las pruebas actuales cubren contratos, protocolo MCP en memoria, consultas, autenticación simulada y límites. Son una base de regresión útil; no prueban el alojamiento remoto.

## La arquitectura propuesta mantiene Unity Gateway en los dos recorridos

```mermaid
flowchart LR
    U[Cliente autenticado con Entra ID]
    subgraph RG[rg-databricks]
        subgraph F[Microsoft Foundry]
            R[Hosted Agent Revenue]
            A[Hosted Agent Atención]
        end
        subgraph DB[Workspace wsmvp]
            G[Unity Gateway]
            S[SQL Warehouse y Unity Catalog]
        end
        subgraph CA[Azure Container Apps]
            P[Ingreso HTTPS y proxy autenticado]
            M[Booking MCP en loopback]
        end
        K[Key Vault]
        C[Container Registry]
        O[Application Insights y Log Analytics]
    end
    U --> R
    U --> A
    R -->|SQL fijo| S
    R -->|Modelo| G
    A -->|Modelo y MCP| G
    G -->|MCP con bearer dedicado| P
    P --> M
    M -->|SQL parametrizado| S
    K -.-> R
    K -.-> A
    K -.-> P
    K -.-> M
    C -.-> F
    C -.-> CA
    F -.-> O
    CA -.-> O
```

Los Hosted Agents admiten código propio y endpoints de invocación; la documentación incluye West Europe entre las regiones disponibles. Se propone usar el contrato `Invocations` para mantener entradas JSON explícitas y ejecución de un solo turno. La capacidad efectiva y el acceso de la suscripción deben comprobarse antes de provisionar. [Hosted Agents](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/hosted-agents).

Propuesta de recursos, con nombres definitivos sujetos a disponibilidad:

| Recurso en `rg-databricks` | Función propuesta |
|---|---|
| Foundry account y proyecto `mallorca-demo` | Alojar las versiones de Revenue y Atención. |
| Dos agentes, `revenue` y `atencion` | Código y configuración independientes, con acceso separado a secretos y servicios Databricks. Son entidades del proyecto, no dos Container Apps. |
| Azure Container Registry | Imágenes de agentes, MCP y proxy fijadas por digest; acceso sin usuario administrador. |
| Container Apps Environment y aplicación `booking-mcp` | Backend MCP y proxy en una misma réplica; TLS en el ingreso de Azure. |
| Key Vault | Secretos M2M de cada rol y bearer Gateway→MCP. |
| Application Insights y Log Analytics | Errores, latencias, correlación y operación Azure. |
| Identidades y recursos de red necesarios | Acceso mínimo a imágenes, secretos y servicios; subredes propias si se adopta red privada. |

Mantener los Model Services actuales en la primera fase. Si se exige además que la inferencia se ejecute en Foundry, validar un despliegue de modelo Foundry como destino compatible de esos servicios. Eso requiere una prueba específica del proveedor, API, autenticación y límites; no se da por configurado.

Llamar al modelo directamente desde Foundry o conectar Atención directamente al MCP es otra arquitectura posible, pero cambia la evidencia de esta demo: esas llamadas dejan de atravesar Unity Gateway. En ese caso deben revisarse `prueba_limites.py`, el notebook 03 y las afirmaciones sobre gobierno y costes. Un Prompt Agent con MCP directo supondría también rediseñar la validación previa a inferencia; no es la migración recomendada de estos scripts.

## Publicar el MCP exige autenticar y comprobar cada salto de red

Para la primera versión se propone conservar el backend en `127.0.0.1:8000` y añadir un proxy como segundo contenedor de la misma Container App:

1. Azure termina TLS y entrega tráfico al puerto 8080 del proxy. Solo ese puerto se publica.
2. El proxy escucha por HTTP interno, exige un bearer no vacío, restringe la ruta `/mcp` y devuelve 401 ante credenciales ausentes o incorrectas.
3. Reenvía a loopback, elimina `Authorization` y fija un `Host` permitido por FastMCP. Mantiene `Origin` y la protección contra DNS rebinding; no introduce comodines.
4. `/healthz` y las sondas comprueban disponibilidad local sin consultar reservas, SQL ni modelos. Incorporar startup/readiness/liveness y pruebas de terminación del proceso.
5. Inyectar el bearer desde Key Vault y preparar su rotación coordinada con la conexión de Unity Gateway. No incluir secretos en imágenes ni manifiestos.

Esta topología evita relajar la validación actual de `MCP_BIND_HOST`. La alternativa de middleware ASGI permitiría ingreso directo y `0.0.0.0`, pero exige implementar y probar esa autenticación antes de abrir el puerto.

Container Apps ofrece autenticación integrada con Entra ID. Un bearer opaco dedicado no es un token Entra y no funcionará automáticamente con esa modalidad. Para adoptarla hay que demostrar que la conexión Gateway→MCP obtiene y renueva tokens con la audiencia correcta. [Autenticación MCP en Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/mcp-authentication).

Comenzar con endpoint HTTPS accesible desde Unity Gateway y autenticación obligatoria, sujeto a la política del entorno. No asumir que la VNet del workspace da acceso al MCP: las llamadas externas de Unity Gateway salen del plano serverless. Con egreso restringido hay que autorizar el FQDN. Si se exige MCP privado, resolver y probar la ruta privada admitida por ese plano antes de desactivar el acceso público. [Red MCP de Databricks](https://learn.microsoft.com/en-us/azure/databricks/agents/mcp-tools/networking).

La conectividad privada Foundry→MCP documentada por Microsoft corresponde a otro salto y no resuelve por sí sola Gateway→MCP. [Endpoints MCP privados en Foundry](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/model-context-protocol).

## Las identidades deben seguir separadas

| Tramo | Diseño inicial | Comprobación necesaria |
|---|---|---|
| Cliente→Foundry | Autenticación Entra y permisos de invocación | Rechazar clientes sin permiso. |
| Revenue→Databricks | Principal M2M Revenue, scopes `sql` y `ai-gateway` | Solo vistas Revenue, warehouse y `revenue_llm`. |
| Atención→Databricks | Principal M2M Atención, scope `ai-gateway` | `atencion_llm` y `condiciones_mcp`; SQL directo denegado. |
| Gateway→MCP | Bearer dedicado de la conexión HTTP | No reutilizar secretos OAuth ni propagar credenciales al backend. |
| MCP→SQL | Principal M2M Backend, scope `sql` | Solo `booking_conditions` y warehouse; otros datos denegados. |
| Servicios→Key Vault/ACR | Identidad de Azure adecuada al runtime | Lectura limitada a los secretos o imágenes correspondientes. |

Distinguir identidad de agente e identidad del proyecto Foundry; no dar a todos los agentes acceso al conjunto de secretos del proyecto. Verificar la credencial disponible en el runtime antes de implementar lectura de Key Vault. En Container Apps, usar identidad administrada para referencias de secretos.

Una identidad Azure no obtiene permisos Databricks por compartir grupo. Migrar posteriormente a federación o identidad administrada exige soporte del flujo elegido, alta/asignación en Databricks y pruebas de renovación y permisos. No sustituir mecánicamente M2M por `DefaultAzureCredential`.

El escenario usa reservas sintéticas y no autoriza huéspedes reales. Antes de exponerlo a usuarios finales se necesita relacionar usuario y reserva; conocer un `booking_id` no debe conferir acceso.

## Los cambios pueden dividirse en entregas verificables

Las rutas nuevas de esta tabla son propuestas; todavía no se han generado sus implementaciones.

| Prioridad | Archivos o componentes | Cambio y aceptación |
|---|---|---|
| P0 | `infra/main.bicep`, módulos y parámetros | Despliegue de ámbito resource group, referencia `existing` a `wsmvp`, validación del RG destino y `what-if` sin reemplazar Databricks. Separar región Foundry de región del workspace si fuera necesario. |
| P0 | `services/booking-mcp/Dockerfile`, configuración del proxy, `.dockerignore` | Imagen Linux Python 3.12, usuario sin privilegios, backend loopback, proxy 8080 y secretos inyectados. Excluir `.env`, `.venv`, `runs` y evidencias del contexto. |
| P0 | `agents/revenue/`, `agents/atencion/`, `azure.yaml` | Adaptadores Hosted Agent y contratos de entrada/salida; configurar explícitamente el RG existente para evitar que el scaffolding cree otro. |
| P0 | `revenue_demo.py`, `atencion_demo.py` y módulo común | Reutilizar funciones sin ejecutar `argparse` ni depender de `print`; devolver JSON tipado y errores controlados. Conservar clientes locales. |
| P0 | `auth_runtime.py` y configuración de runtime | Cargar exclusivamente variables/secretos del servicio en Azure, sin buscar `.env` del portátil. Separar configuración por agente; rechazar modo usuario en despliegue. |
| P1 | Requisitos por servicio y locks Linux | Separar SDK/runtime Foundry, backend SQL/MCP y desarrollo. Fijar versiones tras validar el ejemplo oficial; no reutilizar el lock Windows en Linux. |
| P1 | Telemetría y notebook 03 | Correlacionar `run_id` con trace/span IDs y request IDs observados; no registrar bearer, secretos ni cuerpos de reservas. Mantener la contabilidad Azure separada de Databricks. |
| P1 | Pipeline CI/CD | Tests locales, build Linux, comprobación de imágenes, Bicep `what-if`, despliegue por versiones y smoke tests. Autenticación federada de CI en vez de credenciales persistentes. |
| P1 | Pruebas remotas y documentación | Casos positivos/negativos, aislamiento de permisos, rotación, timeouts, límites y rollback. |

Propuesta de contratos: Revenue recibe una solicitud acotada al escenario y devuelve informe, evidencia SQL y resultado del modelo. Atención recibe `booking_id` y `request`, valida longitud/formato y devuelve condiciones y borrador. No admitir SQL arbitrario, URL MCP, nombre libre de servicio ni credenciales en las entradas del usuario. No mutar `os.environ` por solicitud; las invocaciones concurrentes deben tener contexto independiente.

Secuencia recomendada:

1. Confirmar permisos de despliegue y asignación de roles, capacidad Foundry, políticas, red y destinos de modelo en West Europe. Actualizar la herramienta local `azd` antes de generar manifiestos con el esquema actual.
2. Preparar IaC y publicar MCP; verificar TLS, autenticación y protocolo antes de registrarlo en Gateway.
3. Crear/actualizar la conexión HTTP y `mallorca_hospitality.ai.condiciones_mcp` mediante mecanismos soportados de Unity Gateway. Exponer solo `get_booking_conditions`; no inventar SQL `CREATE MCP SERVICE`. [Registro MCP](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/register-mcp-service).
4. Desplegar los dos adaptadores Foundry; probarlos primero con respuestas controladas y después con las identidades M2M reales.
5. Ejecutar los recorridos, verificar observabilidad y conservar evidencias. Promover por versión y digest; restaurar la versión anterior del agente y la revisión anterior de Container Apps si falla la aceptación. Mantener la URL MCP estable.

## La aceptación debe demostrar publicación y comportamiento

- Inventario ARM: recursos de aplicación en `rg-databricks`, workspace intacto y ausencia de cambios en su grupo administrado.
- Endpoints Foundry invocables desde otro equipo autorizado, con el portátil de desarrollo apagado.
- MCP rechaza bearer ausente/erróneo y completa `initialize`, `tools/list` y `tools/call` mediante Unity Gateway; se prueba también Host/Origin inválido.
- Revenue conserva 12 y 6 agregados y totales previstos; datos incorrectos impiden inferencia.
- Atención responde a las reservas flexible y restrictiva; un ID inexistente o contrato inválido impide inferencia. No confirma cambios de reserva.
- Las tres identidades pasan pruebas de acceso permitido y denegado. Revenue limitado no bloquea Atención; atribuir el 429 con registros y configuración.
- Trazas correlacionadas sin secretos; rotación y vuelta a versión anterior verificadas; reinicio y concurrencia no mezclan solicitudes.

Para contener coste, se propone una réplica MCP durante el ensayo y revisar su escalado después, limitar concurrencia de agentes y retención de logs. Estimar por separado alojamiento Foundry, Container Apps, ACR, Key Vault, telemetría, SQL Warehouse e inferencia. Los límites de Unity Gateway no acotan todo el gasto Azure. No se ha calculado un presupuesto sin capacidad, carga y tarifas concretas.

## El entorno local queda listo para desarrollar la migración

Se ha creado `.venv` en la raíz con Python 3.12 y `requirements-dev.txt`, que incluye `requirements.txt` y `nbformat`. Está excluido de Git. El entorno externo anterior y los archivos `.env` se conservan.

```powershell
# Desde la raíz del repositorio
$DemoPython = Join-Path (Get-Location) '.venv\Scripts\python.exe'
& $DemoPython -m pip check
.\demo_unity_gateway\Ejecutar-demo.ps1 -PythonExecutable $DemoPython -Accion Offline
& $DemoPython -B -m unittest discover -s .\demo_unity_gateway\tests -v
```

La instalación utiliza las versiones directas del proyecto. Las 101 pruebas locales han pasado. Se observó un aviso de Pydantic Settings sobre la referencia de tipo `lifespan` de FastMCP, sin fallos de las pruebas de protocolo; revisar compatibilidad al fijar las imágenes Linux.

La comprobación de dependencias de la skill Foundry instaló extensiones locales de `azd`. Detectó `azd 1.33.0` y eligió `microsoft.foundry 1.0.0-beta.2`, porque la versión 1.2.0 de esa extensión exige `azd >=1.37.0`. Esto no equivale a tener preparada la cadena de despliegue actual: actualizar y revalidar `azd`/extensiones antes de implementar. No se han instalado SDK Foundry adicionales en `.venv`: sus versiones deben fijarse con el adaptador elegido, evitando modificar las dependencias verificadas de la demo sin necesidad.

**Siguiente entrega:** implementar P0 y verificar una publicación completa con MCP autenticado y dos agentes Foundry, conservando los criterios anteriores.
