# Demo: Codex con Smart Routing y consumo en Unity Gateway

La demo fija **Codex CLI + Gemma + Unity Gateway** está validada: una respuesta completa y diez comprobaciones correctas. **Smart Routing manteniendo Codex** tiene ejercicios y validación automatizada, pero el backend del workspace rechaza sus candidatos. Sigue el [guion único](Paso_a_paso_todas_las_demos.md#9-demo-7-codex-real-y-smart-routing-preparado) para presentar los dos recorridos.

**Comprobación real del 1/12/2026:** `routes:validate` devuelve `is_supported=false` e `insufficient_eligible_options`. Qwen, Gemma y GPT OSS 20B/120B tienen `model_not_supported` para `codex`; las opciones anunciadas usan `claude_code`. Las previews activadas no resuelven esta incompatibilidad. El ejecutor ahora comprueba directamente la elegibilidad del router. Véase [evidencia y configuración actual](Ejecucion_real_Codex.md).

**Comprobación posterior de la sesión real de Omnigent, 1/12 a las 06:39 CET:** la sesión `2606472743463560` ya figura como `failed`. La carpeta `02_occupancy_smart` está correctamente seleccionada. Tanto la decisión de sesión como la de turno tienen `model=unavailable`, `applied=false` y ningún veredicto del router. Después, el cliente intentó `gpt-6.1-terra` y recibió HTTP 403: el identificador `databricks-gpt-6-1-terra` ya no está disponible y el servidor exige servicios de modelo de Unity Catalog. Aunque el cliente clasifica el fallo como `codex_reauth_required`, el mensaje concreto identifica un modelo retirado, no demuestra credenciales caducadas.

La decisión de turno es `26c65e67-84ef-4918-a84b-7b7209412187`. Evidencia local saneada: `.local/codex-routing/session-routing-failure.json`. Los nueve servicios consultados en `system.ai` no anuncian `codex/v1/responses` entre sus API compatibles; no se ha probado que sus rutas de chat/Responses genéricas sean intercambiables con el cliente nativo de Omnigent. La demo fija validada con Gemma utiliza el adaptador acotado del repositorio. No basta con seleccionar Gemma directamente en Omnigent para reproducir ese resultado.

Antes de otro ensayo nativo hay que corregir dos condiciones: obtener una selección válida del router para Codex y que el modelo seleccionado o predeterminado sea un servicio UC compatible y accesible. Si la configuración publicada no permite conseguirlo, revisar con Databricks el catálogo y la integración del router de este workspace, adjuntando la sesión y la decisión anteriores. No repetir prompts ni aumentar permisos generales para intentar resolver el identificador retirado. Esta inspección no envió inferencias nuevas; la sesión manual del usuario no pasó por el limitador local de la demo fija.

**Cambio aplicado posteriormente:** el host ahora fija `system.ai.qwen35-122b-a10b` como predeterminado y bloquea modelos fuera de esa lista, incluido `gpt-6.1-terra`. El arranque y `check` verifican esa política sin inferencia. Esto resuelve la referencia retirada, no la compatibilidad completa del cliente nativo. Tras reiniciar, Omnigent sigue ofreciendo entradas internas GPT en el selector y devuelve `smart_routing=null`; las entradas antiguas quedan rechazadas por la política del host. El router sigue sin candidatos Codex. Consulta la [corrección y sus límites](Ejecucion_real_Codex.md) antes de otra sesión. No es una demo Smart operativa.

**Compatibilidad revisada el 29/11/2026:** Smart Routing para `ug codex` está pausado. La documentación de Databricks mantiene el recorrido de Omnigent con Codex: elegir **Codex** como harness y **Smart Routing** en su selector de modelo. No selecciones Smart Routing como harness, porque eso permite cambiar también de agente. [Selección de modelos y Smart Routing](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/coding-agent-model-selection), [cambio del 5 de noviembre](https://learn.microsoft.com/en-us/azure/databricks/release-notes/unity-gateway/).

## Preparar los cuatro ejercicios sin consumo

Desde `databricks-unity-gateway-demo/`:

```powershell
python .\tools\prepare_codex_routing_demo.py plan
python .\tools\prepare_codex_routing_demo.py check
python .\tools\prepare_codex_routing_demo.py prepare
```

`check` solo localiza ejecutables en PATH: no confirma versiones, autenticación, permisos ni que el router esté activo. `prepare` imprime la carpeta nueva de trabajo:

```text
runs/codex_routing_<id>/
  GUIA.md
  manifest.json
  observations.csv
  01_occupancy_fixed/     # Codex, modelo fijo
  02_occupancy_smart/     # Codex, Smart Routing
  03_allocation_smart/    # Codex, Smart Routing
  04_allocation_fixed/    # Codex, mismo modelo fijo de la primera sesión
```

Cada ejercicio contiene `hotel.py`, `checks.py`, `PROMPT.txt` y `AGENTS.md`. Las dos variantes de cada tarea parten de los mismos archivos y prompt. Las carpetas nuevas evitan reutilizar soluciones; **no son sandboxes**. No se crea ningún `.git` ni subrepositorio. Las evidencias quedan fuera de Git mediante la exclusión existente de `runs/`.

Para usar una carpeta preparada desde el host WSL, convierte la ruta sin pasar las barras de Windows por el shell Linux. Si ya tienes `$DemoExercise`, conserva su valor:

```powershell
if (-not (Test-Path -LiteralPath $DemoExercise -PathType Container)) {
    throw 'No existe la carpeta del ejercicio'
}
$DemoPathForWsl = $DemoExercise.Replace('\', '/')
$DemoConvertedPath = & wsl -d Ubuntu --exec wslpath -u $DemoPathForWsl
if ($LASTEXITCODE -ne 0 -or -not $DemoConvertedPath) {
    throw 'No se pudo convertir la ruta a WSL'
}
$DemoLinuxPath = ([string]$DemoConvertedPath).Trim()
& wsl -d Ubuntu --exec test -d $DemoLinuxPath
if ($LASTEXITCODE -ne 0) { throw 'WSL no encuentra la carpeta' }
$DemoLinuxPath
Get-Content -LiteralPath (Join-Path $DemoExercise 'PROMPT.txt') -Encoding UTF8
```

Copia `$DemoLinuxPath` en la carpeta de trabajo de Omnigent. `-Encoding UTF8` evita los acentos incorrectos al leer el prompt desde Windows PowerShell. Esta comprobación no envía inferencias.

Los ejercicios están incompletos deliberadamente: sus pruebas deben fallar antes de que Codex los resuelva. No interpretes esos fallos iniciales como una avería de la demo.

| Ejercicio | Qué se pide a Codex | Criterio visible |
|---|---|---|
| Ocupación | Corregir la media de porcentajes y validar entradas | 60/80 y 10/20 dan 70 %, no 62,5 % |
| Asignación de habitaciones | Maximizar ingreso con un grupo indivisible, ventas directas y comisión OTA | Con 10 habitaciones: grupo 6, directas 4, OTA 0; neto 1.360 USD |

El segundo ejercicio exige considerar combinaciones: vender primero ocho habitaciones directas produce 1.348,80 USD, inferior al óptimo. No se utilizan reservas ni datos reales.

## Conectar Codex a Omnigent en Windows

Requiere la preview **Omnigent** del workspace, **Enhanced Unity Gateway** de la cuenta, región compatible y permisos `EXECUTE` sobre los modelos candidatos. Usa modelos facturados a Databricks para la comparación de consumo de Unity Gateway; una suscripción ChatGPT no es equivalente a esa facturación. Verifica disponibilidad de Smart Routing en el workspace antes de presentar.

En este equipo ya se ha instalado un entorno aislado Windows y otro en WSL Ubuntu, con Omnigent 0.23.0, Codex 0.172.0, Python 3.12, Node 24.16.0, Databricks CLI 1.28.0 y tmux 3.5a. Usa los comandos del [ensayo real](Ejecucion_real_Codex.md) para operarlo. Para una instalación nueva y genérica, la guía oficial pide Python 3.12+, Node.js 22 LTS o posterior, Git y Databricks CLI:

```powershell
# Preparación del entorno: no ejecuta las tareas del modelo.
winget install Databricks.DatabricksCLI
# Abre una terminal nueva si la instalación actualiza PATH.
databricks --version
uv tool install --python 3.12 "omnigent[databricks]"
omni --version
omni setup
```

En el asistente elige **Codex**, y como proveedor **Databricks**, con este workspace:

```text
https://adb-7405608238709314.14.azuredatabricks.net
```

Comprueba que Codex queda configurado con ese proveedor. El asistente puede ofrecer instalar o actualizar su CLI. No elijas una suscripción o API key de otro proveedor para este recorrido. La configuración es específica de cada harness.

```powershell
omni login https://adb-7405608238709314.14.azuredatabricks.net
omni host --server https://adb-7405608238709314.14.azuredatabricks.net
```

Abre [Omnigent del workspace](https://adb-7405608238709314.14.azuredatabricks.net/omnigent). En **New session**, selecciona el equipo registrado, la carpeta concreta del ejercicio y **Codex**. Para las sesiones `smart`, abre el engranaje del harness y elige **Smart Routing** como modelo. Para `fixed`, selecciona explícitamente un modelo disponible y usa el mismo en ambas tareas. No presupongas que fijar un nombre de modelo desactiva una configuración automática: confirma la selección en la interfaz.

En Windows nativo, usa esta interfaz web: los wrappers de terminal basados en tmux no están disponibles. El host debe permanecer encendido y conectado durante la demo. [Inicio rápido de Databricks](https://learn.microsoft.com/en-us/azure/databricks/omnigent/quickstart), [requisitos y registro del host](https://developers.databricks.com/docs/omnigent/quickstart).

En un host macOS/Linux compatible, la alternativa de terminal documentada para el recorrido automático es, desde la carpeta del ejercicio:

```bash
omni codex --smart-routing --server https://adb-7405608238709314.14.azuredatabricks.net
```

No uses `ug codex --enable-smart-routing` para esta demo. Si la instalación no ofrece la combinación Codex + Smart Routing, detén el recorrido y comprueba versión, previews y disponibilidad; una sesión con modelo fijo no demuestra enrutamiento inteligente.

## El límite de 5 USD requiere separar preparación y ejecución

**Los tres comandos del preparador hacen cero llamadas de inferencia.** El ejecutor separado `run_prepared_codex_session.py` exige una sesión previamente preparada, reserva persistida de 1 USD y políticas de servidor de 0,25 USD y seis llamadas a herramientas. Para Smart comprueba Omnigent y `routes:validate` con candidatos Codex; para modelo fijo verifica su publicación y la configuración de la sesión. Se niega a repetir un envío ya intentado. El registro de reservas no intercepta las llamadas internas de Codex/Omnigent; las políticas pueden actuar en límites de turno y no certifican una factura máxima.

La campaña conserva 4,0660238352 USD reservados, con tope preventivo de 4,10 USD. No cabe la reserva de 1 USD de este ejecutor nativo. La demo fija nueva utiliza un transporte independiente de una sola petición; ese transporte no controla un agente autónomo de Omnigent.

El presupuesto consultado en esta cuenta, `presupuesto-hospitality`, tiene un umbral compartido de **50 USD/mes**, con email y bloqueo. No impone el límite de 5 USD solicitado para la prueba. Los detalles y las reservas del generador están en [Carga controlada](Carga_controlada_Unity_Gateway.md).

Para un ensayo nativo, prepara previamente un presupuesto de Unity Gateway con **bloqueo**, de ámbito aislado para la identidad de la demo, y un umbral pequeño —por ejemplo, 1 USD para todo el ensayo—. Verifica que realmente aplica al usuario, workspace y modelos elegidos, y consulta el consumo previo. Ese importe debe salir del margen restante de los 5 USD de la campaña, contando también cualquier carga anterior; no son cinco dólares adicionales. No cambies el presupuesto compartido de 50 USD para conseguir una barra más visible.

Databricks advierte que el bloqueo se basa en estimaciones, puede retrasarse y no cancela solicitudes activas. Por ello **tampoco un presupuesto de 1 USD garantiza una factura absoluta inferior a 5 USD**. Si el máximo de 5 USD es una condición estricta, conserva este recorrido en preparación offline hasta disponer de un límite efectivo validado para todas las llamadas del agente. Esta demo no instala ni certifica dicho límite. [Limitaciones de presupuestos](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/budgets#limitations).

Los prompts reducen trabajo a una corrección, una ejecución de pruebas y un resumen corto, con un máximo solicitado de un subagente Codex sin delegación recursiva. No habilites aprobación global ni añadas MCP, búsquedas web o ciclos de reparación para esta demostración. Son restricciones del ejercicio, no garantías técnicas de gasto.

## Guion para presentar y recoger evidencias

1. **Antes de enviar prompts:** abre Usage Dashboard y el presupuesto aplicable; anota usuario, periodo y consumo previo. Muestra que el harness seleccionado es Codex. Verifica el proveedor Databricks y el estado de Smart Routing.
2. **Sesión nueva por fila:** sigue el orden de `manifest.json`; usa su carpeta y pega el contenido íntegro de `PROMPT.txt`. No continúes una conversación anterior ni ejecutes dos sesiones en paralelo. El cambio de orden entre tareas reduce parte del sesgo de calentamiento, pero cuatro sesiones no constituyen un benchmark.
3. **Resultado de programación:** conserva el diff de `hotel.py` y la salida de `python checks.py`. Registra si todas las comprobaciones pasan. Si el agente falla, termina esa sesión y registra el fallo; no ocultes el coste con reintentos.
4. **Decisión de enrutamiento:** registra el modelo real y, si existen, los modelos de los subagentes mostrados por la sesión o trazas. No uses como evidencia que el modelo diga «soy X». Comprueba que el harness sigue siendo Codex. Un modelo distinto no demuestra por sí solo que Smart Routing estuviera activo.
5. **Consumo:** identifica las sesiones en Unity Gateway → Gobernar → Traces / Usage Dashboard y copia sus IDs, ventana UTC, modelos, tokens y costes a `observations.csv`. Identifica la fuente de cada coste; no mezcles estimaciones del cliente con costes de Gateway. La plantilla deja esas celdas vacías hasta observar datos reales.
6. **Comparativa:** compara fijo frente a smart dentro de cada tarea, con igual alcance de costes y calidad suficiente. Calcula `ahorro USD = coste fijo - coste smart` y, solo si el coste fijo es positivo, `ahorro % = 100 * ahorro USD / coste fijo`. Un valor negativo significa mayor coste con routing. Incluye sobrecoste del router/subagentes cuando la fuente permita atribuirlo; si no, indica la limitación.
7. **Presupuesto:** muestra el consumo observado frente al umbral aplicable y su hora de actualización. No atribuyas todo el cambio a la demo si hubo otro tráfico. Si los datos aún no han llegado, conserva IDs y completa después; no generes más carga para forzar visibilidad. [Seguimiento de uso](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/usage-tracking).

El router puede elegir el mismo modelo para ambas tareas o no reducir el coste. El resultado válido de la demo es enseñar una decisión automática verificable, su calidad y su consumo observado, no prometer ahorro ni un modelo específico. La comparación con selección fija sigue siendo útil cuando el router toma la misma decisión.

Al terminar, cierra las sesiones y detén el host registrado:

```powershell
omni host stop --server https://adb-7405608238709314.14.azuredatabricks.net
```

No lo detengas si ese host mantiene otras sesiones que necesites conservar.

## Comprobaciones locales de la preparación

```powershell
python -m unittest discover -s tools/tests -p test_prepare_codex_routing_demo.py -v
```

Comprueban que las variantes parten del mismo ejercicio, que se conservan los originales, que no hay sobrescrituras ni subrepos y que las observaciones permanecen vacías. También validan los criterios numéricos con soluciones de referencia locales. No prueban el servicio remoto ni generan consumo.
