# Entorno y ensayo real del 29/11/2026

**Estado operativo actualizado el 30/11/2026, 18:13 CET: servicios arrancados por petición del usuario.** Revenue App está `ACTIVE/RUNNING` y SQL Warehouse `RUNNING`, con parada automática tras 10 minutos de inactividad. Las revisiones del portal, Atención MCP y Booking MCP están activas y sus tres `/healthz` responden HTTP 200. El host Omnigent/Codex WSL está online, sin runners de sesión activos. Las API de sesiones Foundry responden HTTP 200; sus sesiones históricas permanecen inactivas y no se han enviado inferencias. Evidencias locales: `.local/power/start-20261130.json`, `.local/power/state.json` y `.local/codex-routing/wsl-status.txt`. Este arranque sustituye la parada verificada del 29/11/2026; los resultados de inferencia que siguen corresponden a los ensayos anteriores.

**Codex tiene seleccionado `system.ai.qwen35-122b-a10b` como modelo predeterminado**, después de comprobar una petición real Responses con `parallel_tool_calls=true` y una herramienta de tipo función: HTTP 200, respuesta `OK`. Managed Configuration y Smart Routing de la cuenta están activados. La prueba mínima no valida todavía el ejercicio completo de Codex ni una decisión real del router; no se atribuye ahorro a Smart Routing.

## Qwen sustituye a GPT OSS en la configuración publicada

Verificado a las **12:29 CET del 29/11/2026**:

- La configuración administrada de Codex publica únicamente `system.ai.qwen35-122b-a10b` y lo establece como predeterminado. Se verificó mediante lectura de la API después del PATCH; no se alteraron otras secciones de la configuración.
- El modelo ya estaba disponible en Unity Catalog; no hizo falta desplegar infraestructura ni contratar un proveedor. La respuesta real consumió 279 tokens de entrada y 45 de salida. El prompt pidió `OK` sin ejecutar herramientas; la definición de una herramienta y `parallel_tool_calls=true` fueron aceptados.
- Se encontró **Smart Routing desactivado en las previews de la cuenta**, independientemente de la preview del workspace. Se activó y el backend pasó de `smart_routing_sources.external=false` a **`true`**. `oss=true` permanece disponible.
- El selector `/ai-gateway/codex/v1/models` sigue vacío. La configuración conserva el modelo fijo para establecer la referencia; no se activó selección automática en el perfil administrado ni se lanzó otra sesión completa del agente.
- La opción **Integration with ADI Services** no apareció en los ajustes de cuenta ni en los avanzados del workspace revisados. No se afirma que la cuenta no sea elegible; Qwen permitió continuar sin esa integración.

Evidencias locales: `runs/codex_model_selection/`, especialmente `config-after.json`, `qwen-uc-result.json` e `info-after.json`. El nombre que devolvió Foundation Models (`system.ai.databricks-qwen35-122b-a10b`) produjo 404; el nombre correcto se obtuvo de Unity Catalog. Ambos intentos conservan una reserva de 0,05 USD cada uno. El acumulado actual es **3,3011846452 USD reservados** (no gasto facturado); no se liberaron reservas anteriores.

Los apartados siguientes conservan el diagnóstico anterior de GPT OSS y sus resultados, que motivaron este cambio de modelo.

## La nueva prueba identifica una incompatibilidad del modelo

Comprobación final a las **12:19 CET del 29/11/2026**, evidencia local en `runs/codex_managed_retest/final-verification.json`:

| Comprobación | Resultado |
|---|---|
| Preview Managed Configuration | Activada en el workspace; API de configuración HTTP 200 |
| Configuración de Codex | Publicada con GPT OSS 20B y 120B; modelo fijo 20B, Smart Routing desactivado en esta configuración de diagnóstico |
| Autenticación del proceso nativo | Corregida y verificada: `native_auth_valid=true` |
| Responses mínimo con GPT OSS 20B | HTTP 200, `completed`, respuesta `OK`; 105 tokens de entrada y 37 de salida |
| Ejercicio completo con Codex 0.172 | Error `INVALID_PARAMETER_VALUE`: el modelo no admite `parallel_tool_calls` |
| Catálogo del selector de Codex | Sigue devolviendo `models=[]`; el preflight Smart se detiene antes del prompt |
| Sesión nativa final | `550528736310763`, estado `failed`, `runner_online=false`; parada solicitada y aceptada con HTTP 202 |

El recurso es `coding-agent-configs/4b50d874-2e43-43fc-97f4-772badfb1c68`. La configuración inicial con GPT OSS fue sustituida por Qwen; [codex-managed-config.json](../deployment/codex-managed-config.json) refleja ahora esa selección. No había una configuración anterior a la creada para estos ensayos.

El catálogo vacío **no demuestra por sí solo que los modelos no puedan responder**: la petición mínima sí funcionó. Tampoco demuestra compatibilidad con todas las opciones y herramientas del agente. Las [pruebas oficiales de Unity Gateway](https://github.com/databricks/unity-gateway/blob/main/tests/test_e2e.py) excluyen GPT OSS para Codex por este mismo parámetro. La incompatibilidad se reprodujo directamente con 20B; no se repitió el fallo con 120B.

Falta disponer de un modelo compatible con las peticiones completas de Codex, publicarlo en la configuración y después validar una decisión real del router. Los nueve modelos foundation visibles no anuncian `openai/v1/responses`; los modelos de texto modernos anuncian `mlflow/v1/responses`. Los permisos efectivos de GPT OSS incluyen `EXECUTE` heredado de `system.ai`, por lo que añadir ese permiso no resuelve este fallo. Los modelos de ADI son una vía a revisar según la elegibilidad de esta cuenta; no se ha verificado ni modificado su activación. [Disponibilidad de ADI](https://docs.databricks.com/adi).

Las evidencias de la nueva sesión están en `runs/codex_fixed_auth_7730a3349942/`. No se modificaron las dependencias del proveedor para eliminar parámetros del agente ni se continuaron inferencias tras el error.

## Evidencia de consumo

Ejecución `cost_0bd56c47e5cd4530af77c2611fc7d489`, disponible localmente en `runs/`:

| Estrategia de la carga | Respuestas correctas | Coste estimado del modelo, USD |
|---|---:|---:|
| Modelo fijo | 3 de 4 | 0,001194623892 |
| Regla explícita del cliente | 3 de 4 | 0,000800537808 |
| Total | 6 de 8 | 0,001995161700 |

Esta comparación usa selección por reglas del cliente. Los costes se calculan con tokens reportados y tarifas de lista; no incluyen recargos Gateway ni cómputo SQL o Apps. No son una conciliación de factura. El presupuesto consultado `presupuesto-hospitality` sigue en **50 USD/mes**, con consumo mostrado de **0,0 %**: su redondeo y actualización impiden leer ese porcentaje como gasto cero.

La petición mínima adicional tiene un coste estimado de modelo de **0,000022140888 USD**: los nueve resultados completados conocidos suman **0,002017302588 USD**. No incluye recargos ni certifica el coste de las sesiones nativas fallidas, que no reportaron importe. El presupuesto sigue mostrando 0,0 % en la consulta final.

El registro acumulado conserva **3,2011846452 USD reservados**, incluidos los ensayos Codex interrumpidos y la reserva de la petición mínima. Una reserva es margen retenido, no gasto. No reiniciar `.local/gateway-load/ledger.json` para obtener más presupuesto. El generador limita las reservas de campaña a 4 USD, dejando margen respecto a los 5 USD solicitados. Este registro no equivale a una conciliación de factura ni a un límite duro impuesto a todas las llamadas internas del agente.

## Antecedente: el primer ensayo no obtuvo selección automática

Sesión del primer ensayo, ya detenida: `3820367322797567`, evidencia en `runs/codex_native_e0c819e48179/`. Una sesión previa vacía se sustituyó al corregir el paso de credenciales al proceso del agente; no recibió prompt.

- Harness observado: `codex-native`; destino configurado: `/ai-gateway/codex/v1` del workspace.
- Omnigent: preview activada; servidor `0.24.0.dev0`, cliente `0.23.0`.
- Capacidades del servidor: `smart_routing_enabled=true`, fuentes `external=false`, `oss=true`. El router externo de Unity Gateway no estaba disponible.
- `GET /ai-gateway/codex/v1/models`: HTTP 200, `models=[]`.
- Evento `routing_decision`: `applied=false`, modelo `unavailable`, motivo «Routing unavailable (router returned no verdict)».
- El nombre de fallback `gpt-6.1-terra` apareció en la sesión; **no demuestra inferencia completada**. No se observó respuesta del modelo, modificación del ejercicio ni tokens/coste reportados.
- La sesión fue detenida; estado final `idle`, `runner_online=false`. El host queda conectado sin trabajo activo.

Se adjuntaron antes del prompt políticas `cost_budget` (0,25 USD, todos los modelos) y `max_tool_calls_per_session` (6). El supervisor también detiene por error, decisión no aplicada o plazo aproximado de 120 segundos. El coste nativo no pudo conciliarse (`total_cost_usd=null`); no se registra como cero. El cliente nativo puede realizar reintentos internos antes de ser detenido.

Para desbloquear el recorrido, el workspace debe ofrecer modelos compatibles en el endpoint de Codex y un router que devuelva una selección aplicable. No basta con activar la preview. Conservar las evidencias anteriores para revisar disponibilidad/configuración con Databricks; no añadir una API key o suscripción externa para aparentar consumo de Unity Gateway.

## Operar el entorno instalado

Desde `databricks-unity-gateway-demo/`, con la sesión Azure CLI del usuario del workspace:

```powershell
# Entorno Python Windows aislado; instala dependencias y CLI local.
./tools/setup_codex_routing.ps1

# Inspección de presupuesto y backend, sin inferencias.
.local/codex-routing/venv/Scripts/python.exe tools/codex_routing_runtime.py inspect

# Host nativo de Codex en la distribución Ubuntu existente.
.local/codex-routing/venv/Scripts/python.exe tools/codex_routing_wsl.py status
.local/codex-routing/venv/Scripts/python.exe tools/codex_routing_wsl.py check
.local/codex-routing/venv/Scripts/python.exe tools/codex_routing_wsl.py start
# Parada explícita del host de esta demo.
.local/codex-routing/venv/Scripts/python.exe tools/codex_routing_wsl.py stop
```

El runtime Linux está en `/home/adminsql/.local/share/altia-codex-routing`, con `venv`, Node, Codex, Databricks CLI y tmux propios. El script WSL está preparado para este equipo y usuario. Los tokens temporales viajan por stdin y variables del proceso, no se escriben en configuración ni en argumentos; el host los transmite al runner con `OMNIGENT_RUNNER_ENV_PASSTHROUGH=DATABRICKS_TOKEN,DATABRICKS_BEARER`. El segundo nombre permite que el comando de autenticación del proceso Codex reciba la credencial después de filtrar su entorno. `check` prueba ese comando real sin imprimir el token. Tras caducar, detener y arrancar el host renueva la credencial desde Azure CLI. No equivale a un servicio desatendido con renovación indefinida.

Para recrear el entorno WSL, instalar antes `bubblewrap build-essential libevent-dev libncurses-dev bison pkg-config` en Ubuntu y ejecutar `tools/setup_codex_routing_wsl.sh` con Bash desde WSL. El script compila tmux 3.5a porque Ubuntu incluía 3.2a. No se crea ningún repositorio Git dentro de los ejercicios.

El ejecutor de prompts recibe `--run-dir runs/<ensayo>`, exige sesión y reserva ya creadas y guarda las evidencias antes de enviar. **No reutilizar los ensayos anteriores:** su marcador de intento impide repetirlos. Para Smart exige catálogo y fuente de routing disponibles; para modelo fijo exige un modelo explícito publicado y una sesión que coincida con él. La publicación no certifica compatibilidad de parámetros: no repetir el ensayo GPT OSS conocido como incompatible.

Los servicios de la demo general se gestionan con `.venv/Scripts/python.exe tools/demo_power.py Estado`, `Arrancar` y `Detener`. Se corrigió la referencia local a un `.env` de origen inexistente tras unificar el repositorio; los hosts y el warehouse quedan en el `.env` local excluido de Git. El arranque restaura las revisiones guardadas y Revenue; el warehouse permanece parado, ya que la carga de modelos no necesita SQL. Apps y contenedores tienen costes de cómputo independientes del consumo de Unity Gateway.

Estado confirmado a las **11:20 CET**: Revenue `ACTIVE/RUNNING`; revisiones del portal, Atención MCP y Booking MCP activas, con HTTP 200 en sus tres `/healthz`. Host Omnigent WSL online, sin runners de sesión activos. Evidencia local: `.local/power/state.json` y `runs/codex_native_e0c819e48179/services-health.json`.

Validación: **52 tests offline correctos**, compilación de los helpers Python y comprobación de sintaxis Bash. Incluye cuatro pruebas del preflight Smart y tres del modelo fijo explícito. Estas pruebas verifican el supervisor local; el resultado del ensayo real del agente es fallido por la incompatibilidad indicada arriba.
