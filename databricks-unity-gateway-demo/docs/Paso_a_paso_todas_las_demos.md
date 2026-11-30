# Guion completo: agentes, gobierno, consumo y Codex en Unity Gateway

Guía del presentador para el entorno **wsmvp**, revisada el **30/11/2026**. El recorrido principal muestra dos agentes con runtimes diferentes, una entrada gobernada común y evidencias de ejecución. El bloque de Codex muestra la configuración y los ejercicios preparados; **el ejercicio completo con Qwen y el enrutamiento automático todavía no están validados**.

Esta guía cubre las demos de `databricks-unity-gateway-demo`, que son las de esta sesión. Los comandos se ejecutan desde esa carpeta dentro del repositorio único. Preparar esta guía no ha ejecutado nuevas inferencias ni cambiado permisos.

**Este es el único guion vigente.** El [inventario y plan de limpieza](Inventario_y_limpieza.md) distingue los agentes actuales del Revenue antiguo de Foundry y detalla qué conservar o eliminar. El código y los diagramas se mantienen; los documentos anteriores se apartaron del árbol activo.

## 1. Elige el recorrido antes de compartir pantalla

| Orden | Demo | Tiempo orientativo | Pantalla principal | Estado observado |
|---|---|---:|---|---|
| 1 | Arquitectura y datos autorizados | 5 min | Diagrama + Databricks | Desplegado |
| 2 | Revenue: análisis dentro de Databricks | 7 min | Portal ALTIA | Ensayo remoto correcto el 27/11 |
| 3 | Atención: flexible, restrictiva y error | 10 min | Portal ALTIA | Ensayo remoto correcto el 27/11 |
| 4 | Revocar y restaurar acceso | 7 min | Unity Catalog + portal + terminal | Ambos agentes probados el 27/11 |
| 5 | Carga pequeña y comparación de consumo | 8 min | Terminal + Unity Gateway | Ocho inferencias completadas el 29/11 |
| 6 | Presupuesto, uso y trazabilidad | 7 min | Dashboard de Databricks | Presupuesto y tablero creados; revisar datos disponibles |
| 7 | Codex: modelo fijo y preparación de Smart Routing | 6 min | Omnigent + terminal | Qwen responde a prueba mínima; recorrido completo pendiente |
| 8 | Límites por identidad, extensión técnica | 6 min | Gateway + terminal | Requiere configurar y ensayar el límite; no prometer 429 |
| Cierre | Detener cómputo | 3 min | Terminal | Procedimiento de parada/restauración disponible |

Para 25 minutos, usa arquitectura, Revenue, los dos casos válidos de Atención y gobierno. Para una sesión de aproximadamente una hora, añade el caso negativo, consumo, presupuesto y la preparación de Codex. La extensión de límites puede quedarse para preguntas.

**Tres superficies distintas:** el **portal ALTIA** solo contiene Revenue y Atención; el **portal Databricks** contiene servicios, permisos, presupuesto y dashboard; **Omnigent** contiene las sesiones de Codex. No hay una pestaña de presupuesto o Smart Routing en el portal ALTIA.

## 2. Preparación: terminal, pantallas y servicios

### 2.1. Abre PowerShell en la carpeta correcta

```powershell
Set-Location -LiteralPath 'C:\repos-altiadata\materiales-sesiones\databricks-unity-gateway-demo'
$DemoPython = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$CodexPython = Join-Path (Get-Location) '.local\codex-routing\venv\Scripts\python.exe'
$DemoStamp = Get-Date -Format 'yyyyMMdd-HHmmss'

& $DemoPython -m pip check
az account show --query '{subscription:name, tenant:tenantId, user:user.name}' -o json
& $DemoPython .\tools\demo_power.py Estado
```

La sesión Azure CLI debe corresponder al operador autorizado. Si ha caducado, inicia sesión **antes** de compartir pantalla:

```powershell
az login --tenant 6d20de0d-7ad9-4987-a70d-4f3e06b8194a
```

Los entornos ya están instalados. No reinstales dependencias durante la presentación. No proyectes `.env`, archivos de secretos, tokens ni respuestas completas de comandos de credenciales. Las credenciales originales de varios componentes vencen el **4/12/2026**; para fechas posteriores hay que revisar su vigencia.

### 2.2. Comprueba o restaura los servicios

En la comprobación del 30/11 a las 18:13 CET: Revenue y warehouse estaban activos, los tres contenedores respondían HTTP 200 y el host de Codex estaba online. Es evidencia fechada: `Estado` vuelve a consultar la infraestructura.

Si se detuvieron con el controlador de la demo:

```powershell
& $DemoPython .\tools\demo_power.py Arrancar
& $CodexPython .\tools\codex_routing_wsl.py start
& $CodexPython .\tools\codex_routing_wsl.py check
```

`Arrancar` restaura el estado guardado, no enciende indiscriminadamente todos los recursos. Si el warehouse ya estaba parado antes de aquella parada, seguirá parado. Para encender expresamente el warehouse de esta demo:

```powershell
& $DemoPython -c "import sys; sys.path.insert(0, 'tools'); from demo_power import Cloud; Cloud().warehouse(True); print('SQL Warehouse iniciado')"
```

Espera a que termine `Arrancar` antes de ejecutar ese comando. El warehouse tiene parada automática a los 10 minutos de inactividad. Revenue puede iniciarlo al consultar, con más latencia en la primera llamada.

```powershell
$DemoHealthUrls = @(
  'https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/healthz',
  'https://atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/healthz',
  'https://booking-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/healthz'
)
foreach ($DemoHealthUrl in $DemoHealthUrls) {
  $DemoHealthResponse = Invoke-WebRequest -Uri $DemoHealthUrl -TimeoutSec 60
  [pscustomobject]@{Url=$DemoHealthUrl; HTTP=$DemoHealthResponse.StatusCode}
}
```

Los endpoints de salud comprueban el proceso; no demuestran una inferencia o una consulta SQL correcta. No reanudes sesiones históricas de Foundry: las nuevas peticiones de Atención crean su propia sesión. La consulta del 30/11 a las 19:18 CET encontró 38 registros de sesión `idle`: 34 de Atención y 4 del Revenue antiguo; no implica que se hayan eliminado.

### 2.3. Deja abiertas estas pestañas

| Pestaña | Dirección o navegación | Uso |
|---|---|---|
| Portal ALTIA | [Laboratorio de agentes](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/) | Revenue y Atención |
| Unity Gateway | [Gateway de wsmvp](https://adb-7405608238709314.14.azuredatabricks.net/ml/ai-gateway?o=7405608238709314) | Modelos, MCP, gobierno y consumo |
| Unity Catalog | [Catalog Explorer](https://adb-7405608238709314.14.azuredatabricks.net/explore/data?o=7405608238709314) → `mallorca_hospitality` | Vistas y permisos |
| Databricks Apps | Workspace → Compute/Apps → `mcp-mallorca-revenue` | Runtime de Revenue |
| Microsoft Foundry | [Foundry](https://ai.azure.com/) → proyecto `mallorca-demo` → agente `atencion` | Runtime de Atención |
| Omnigent | [Omnigent de wsmvp](https://adb-7405608238709314.14.azuredatabricks.net/omnigent?o=7405608238709314) | Host y sesiones de Codex |
| Arquitectura | [Vista del recorrido](arquitectura/Arquitectura_demo_ALTIA_01.png) y [diagrama editable](arquitectura/Arquitectura_demo_ALTIA.drawio) | Explicar identidades y saltos |

En el portal ALTIA pulsa **Conectar cuenta**, usa `mvp@antoniosolidqualitylearning.onmicrosoft.com` y completa MFA antes del directo. Una cuenta distinta necesita autorización explícita en el backend del portal.

## 3. Demo 1: una entrada común para dos runtimes

**Mensaje:** «La aplicación consume operaciones publicadas en Unity Gateway. Revenue se ejecuta en Databricks Apps y Atención en Foundry; el acceso de la aplicación se controla desde Unity Catalog».

1. En el diagrama señala `Portal → Gateway → Revenue` y `Portal → Gateway → adaptador → Atención`.
2. En el portal ALTIA, muestra la banda **GOBIERNO DE LA CAPA DE IA**. Cambia entre **Revenue** y **Atención** y señala cómo cambia el runtime del destino.
3. En Catalog Explorer abre `mallorca_hospitality.ai` y localiza estos objetos:

| Objeto | Qué representa |
|---|---|
| `revenue_agent_mcp` | Operación `ejecutar_revenue`, alojada en Databricks Apps |
| `atencion_agent_mcp` | Operación `consultar_atencion`, adaptador hacia Foundry |
| `revenue_llm`, `atencion_llm` | Modelos consumidos por los agentes |
| `condiciones_mcp` | Herramienta `get_booking_conditions` |
| `revenue_agent_http`, `atencion_agent_http`, `booking_mcp_http` | Conexiones a los destinos; muestra nombres y tipo, nunca secretos |

4. Abre permisos de `revenue_agent_mcp`. Señala `EXECUTE` del principal `sp_mallorca_portal_gateway`, application ID `19ae6295-8927-472c-b1af-5f370c6ae65c`.
5. Explica que Gateway ve esa identidad de aplicación. El usuario humano entra por Entra, pero esta demo no hace delegación individual de su identidad a Databricks.

**Código que enseñar:** [gateway.py](../services/demo-portal/gateway.py), que fija servicio y herramienta por agente; [app.py de Revenue](../services/revenue-databricks/app.py); [foundry.py del adaptador](../services/atencion-agent-mcp/foundry.py), que invoca Foundry y solicita el cierre de la sesión.

### Datos del escenario: consulta opcional de solo lectura

En Databricks → SQL Editor, selecciona `Serverless Starter Warehouse` y ejecuta:

```sql
SELECT semana, hotel, canal, reservas, valor_reservado_eur
FROM mallorca_hospitality.demo_public.booking_weekly
WHERE semana >= DATE '2026-11-16' AND semana < DATE '2026-11-30'
ORDER BY semana, hotel, canal;
```

Muestra las 12 filas esperadas: dos semanas × tres hoteles × dos canales. Es una consulta SQL real, con coste de cómputo. Los datos ya están instalados: **no vuelvas a ejecutar el notebook 00 para presentar**. Los notebooks 00–02 son preparación del entorno; el [anexo de datos](Anexo_carga_datos_demo_Mallorca.md) explica la carga.

## 4. Demo 2: Revenue con cifras verificadas

### En el portal ALTIA

1. Pulsa **Revenue** en la barra izquierda.
2. Muestra **Tres hoteles · Mallorca** y **16–22 vs. 23–29 nov. 2026**. El escenario tiene fechas fijas; no representa la semana actual automáticamente.
3. Pulsa **Generar informe** una sola vez. Espera a **Consulta completada**; la primera petición puede necesitar arranque del warehouse.
4. Recorre las tarjetas y las tablas en este orden:

| Elemento visible | Resultado de referencia | Explicación |
|---|---|---|
| Reservas captadas | 220 → 224 | +4, aproximadamente +1,82 % |
| Valor reservado | 132.000 → 134.400 EUR | Captación de reservas, no ingresos realizados |
| Captación por hotel y canal | Bahía: Directo 40 → 50; OTA 60 → 45 | El cambio total oculta movimientos por canal |
| Rendimiento realizado | Bahía: ingresos 112.000 → 98.000 EUR | Es una magnitud distinta de la captación |
| Ocupación, ADR y RevPAR | Bahía: 80 % → 70 %; 200 → 200 EUR; 160 → 140 EUR | El ADR se mantiene; ocupación y RevPAR caen |
| Comprobaciones propuestas | Viñetas cualitativas, revisión humana | No son causas demostradas ni cambios automáticos de precios |

5. Despliega **Ver trazabilidad de esta ejecución**. Señala **Plataforma: Databricks Apps**, **Entrada gobernada: Unity Gateway · MCP**, servicio, herramienta, solicitud y los IDs SQL.
6. Pulsa **Descargar evidencia JSON**. Conserva el archivo en la carpeta de evidencias de la sesión.

**Qué decir:** «Las cifras se calculan y validan antes de pedir texto al modelo. El modelo propone comprobaciones, no decide qué cifras son ciertas».

En el JSON identifica `runtime=databricks_apps`, `gateway.service=mallorca_hospitality.ai.revenue_agent_mcp`, `gateway.route=unity_gateway_mcp` y `session_cleanup=not_applicable`.

**Código que enseñar:** [revenue_demo.py](../demo_unity_gateway/revenue_demo.py): `queries`, `BOOKING_COLUMNS`, `PERFORMANCE_COLUMNS` y `SYSTEM_MESSAGE`. Las consultas son fijas y la narrativa tiene restricciones explícitas.

### Alternativa técnica local, fuera del portal

```powershell
# Inspección offline: no consulta el workspace ni genera texto de un modelo.
& $DemoPython .\demo_unity_gateway\revenue_demo.py --offline

# OPCIONAL: nueva consulta SQL e inferencia reales con la identidad local Revenue.
& $DemoPython .\demo_unity_gateway\revenue_demo.py --output ".\runs\revenue-$DemoStamp.json"
```

El cliente local prueba SQL y modelo a través de sus rutas configuradas. **No sustituye la prueba del salto Portal → servicio MCP de Revenue**. No lo ejecutes además de la web salvo que quieras enseñar esa diferencia y aceptar el consumo adicional.

**Si falla:** no repitas clics. Si solo falla la narrativa, el portal puede conservar el informe numérico y avisar de generación no completada; describe ese resultado como parcial. No leas las cifras de referencia como si fueran la respuesta de una llamada fallida.

## 5. Demo 3: Atención usa condiciones recuperadas por MCP

### Caso A: reserva flexible

1. Pulsa **Atención**.
2. En **Reserva de prueba**, elige **Flexible · MBM-ATT-0001** (`900020001`).
3. En **Petición del huésped**, utiliza:

```text
Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?
```

4. Pulsa **Consultar condiciones** una sola vez.
5. Muestra primero **Condiciones recuperadas**: modificaciones permitidas según condiciones y comisión indicada de 0; después el **Borrador de respuesta**.
6. Señala **Revisión obligatoria**, **Disponibilidad comprobada: No**, **Precio final calculado: No** y **Reserva modificada: No**.
7. Abre **Ver trazabilidad de esta ejecución**. Debe identificar **Microsoft Foundry**, `mallorca_hospitality.ai.atencion_agent_mcp`, `consultar_atencion`, sesión y cierre.
8. Pulsa **Descargar JSON** antes de pasar al siguiente caso: el portal no conserva un historial de respuestas anteriores.

**Qué decir:** «Permitir solicitar un cambio no significa que haya disponibilidad ni que se conozca la diferencia final de tarifa. El agente recupera condiciones y redacta un borrador».

### Caso B: reserva restrictiva

1. Selecciona **Restrictiva · MBM-ATT-0002** (`900020002`). El selector actualiza la pregunta.
2. Comprueba este texto y pulsa **Consultar condiciones**:

```text
Quiero cambiar las fechas de mi estancia. ¿Puedo hacerlo?
```

3. Muestra **No reembolsable: Sí** y **Modificaciones: No permitidas**.
4. Contrasta el borrador con esas condiciones. Una excepción debe remitirse al hotel, no prometerse.
5. Descarga el JSON y muestra que el ID de sesión difiere del caso anterior.

### Caso C: reserva inexistente

1. Selecciona **Reserva inexistente · caso negativo** (`999999999`).
2. Pulsa **Consultar condiciones**.
3. Enseña el aviso: **«No se han recuperado condiciones válidas para esta reserva. No se ha generado un borrador.»**
4. El criterio correcto es el error `MCP_TOOL_ERROR`; no debe aparecer un borrador válido con condiciones inventadas. El resultado anterior se oculta al iniciar la nueva consulta.

Para examinar el error HTTP, abre herramientas de desarrollo → Network/Red → la solicitud `invoke/atencion` → **Response/Respuesta**. Muestra solo el cuerpo y el código de estado; **no proyectes los headers de autorización**. El ensayo histórico devolvió HTTP 502 con ese error de herramienta; no lo confundas con una denegación de permiso.

**Código que enseñar:** [foundry.py](../services/atencion-agent-mcp/foundry.py), [atencion_demo.py](../demo_unity_gateway/atencion_demo.py) y [booking_mcp.py](../demo_unity_gateway/booking_mcp.py). Localiza consulta MCP, validación de condiciones, petición de borrador y limpieza de sesión.

### Diagnóstico opcional desde terminal

```powershell
# Plan local sin inferencia.
& $DemoPython .\demo_unity_gateway\check_booking_mcp.py --offline

# REAL: consulta la herramienta por Gateway; no pide un borrador al modelo.
& $DemoPython .\demo_unity_gateway\check_booking_mcp.py --booking-id 900020001

# REAL: cliente local completo; es una ejecución adicional, distinta de la del portal.
& $DemoPython .\demo_unity_gateway\atencion_demo.py --booking-id 900020001 --request 'Quiero retrasar dos días mi llegada. ¿Qué condiciones se aplican?'
```

**Si falla el cierre:** `stopped` confirma la parada; `pending` o `unknown` requieren comprobación. No anuncies que se ha liberado cómputo sin esa evidencia.

## 6. Demo 4: un permiso de Gateway cambia el resultado del portal

Hazla sin peticiones concurrentes. La retirada afecta a la identidad de aplicación del portal y, por tanto, a todos sus usuarios para ese servicio. No modifiques permisos de otras identidades ni de las conexiones al destino.

### Opción recomendada: ensayo automatizado con restauración

```powershell
& $DemoPython .\tools\test_gateway_access_remote.py --agent revenue
if ($LASTEXITCODE -ne 0) { throw 'Revisar evidencia y restauración de permisos antes de continuar.' }

$DemoAccessRun = Get-ChildItem .\runs -Directory -Filter 'gateway-access-*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-Content (Join-Path $DemoAccessRun.FullName 'summary.json')
```

El script comprueba descubrimiento inicial, retira `EXECUTE`, valida el rechazo del portal, restaura el permiso en `finally` y ejecuta una llamada real para comprobar recuperación. La última llamada consume SQL/modelo en Revenue.

Muestra en la terminal `passed=true`, `denied_http=403`, `restored_http=200` y `permissions_restored=true`. En el resumen muestra `other_service_discovery=200`: la otra operación seguía accesible.

Después vuelve al portal y muestra Revenue disponible. **El script no pausa durante la retirada**: no intentes sincronizar un clic manual con esa ventana. Su evidencia de rechazo está en `summary.json`; una nueva pulsación de **Generar informe** será otra llamada, ya con permisos restaurados.

Para repetir el mismo control con Atención, en otra ejecución exclusiva:

```powershell
& $DemoPython .\tools\test_gateway_access_remote.py --agent atencion
```

### Variante visual: ver el rechazo directamente en el portal

Usa esta variante **en lugar del ensayo automatizado**, no simultáneamente.

1. Confirma una ejecución previa correcta de Revenue en el portal.
2. En Catalog Explorer → `mallorca_hospitality.ai.revenue_agent_mcp` → **Permissions/Permisos**, captura el estado de `sp_mallorca_portal_gateway` (`19ae6295-8927-472c-b1af-5f370c6ae65c`). Debe existir el `EXECUTE` explícito esperado.
3. Retira únicamente ese `EXECUTE` sobre ese servicio MCP. No retires uso de catálogo/esquema ni cambies el propietario.
4. Espera la propagación; vuelve al portal y pulsa **Generar informe** una vez.
5. Muestra el aviso **«Unity Gateway ha denegado el acceso a este agente…»**. En la respuesta identifica `GATEWAY_ACCESS_DENIED` y HTTP 403.
6. **Restaura inmediatamente el mismo `EXECUTE`**, incluso si el rechazo no se ha observado. Comprueba la lectura de permisos.
7. Vuelve a generar Revenue para acreditar recuperación y descarga esa evidencia.

Si se pierde la pantalla de permisos, este comando restaura exclusivamente el permiso que acabas de retirar en esta variante:

```powershell
& $DemoPython -c "import sys; sys.path.insert(0,'tools'); from deploy_databricks_demo import client; from databricks.sdk.service import catalog as c; w=client(); w.grants.update('mcp_service','mallorca_hospitality.ai.revenue_agent_mcp',changes=[c.PermissionsChange(principal='19ae6295-8927-472c-b1af-5f370c6ae65c',add=[c.Privilege.EXECUTE])]); print(w.grants.get('mcp_service','mallorca_hospitality.ai.revenue_agent_mcp').as_dict())"
```

**Qué explicar:** la denegación histórica fue MCP `-32007` dentro de HTTP 200 en el salto Gateway; el portal la transforma en HTTP 403. HTTP 200 de transporte MCP no demuestra una operación autorizada. Una denegación de Entra, un token caducado o un error del destino no son esta prueba.

**Código que enseñar:** [test_gateway_access_remote.py](../tools/test_gateway_access_remote.py), especialmente la retirada, `finally` y lectura posterior; [gateway.py](../services/demo-portal/gateway.py), donde se clasifica el error MCP.

## 7. Demo 5: generar consumo acotado y comparar dos estrategias

Este bloque se muestra en terminal y Databricks, no en el portal ALTIA. Compara **modelo fijo** con **reglas del cliente**; no es Smart Routing nativo.

### Comprueba el margen de la campaña

```powershell
$DemoLedger = Get-Content .\.local\gateway-load\ledger.json -Raw | ConvertFrom-Json
$DemoReserved = [decimal]::Parse($DemoLedger.reserved_usd, [Globalization.CultureInfo]::InvariantCulture)
[pscustomobject]@{
  ReservadoUSD = $DemoReserved
  MargenHasta4USD = [decimal]4 - $DemoReserved
  IntentosRegistrados = $DemoLedger.attempts
}
```

Último registro leído: **3,3011846452 USD reservados**, margen **0,6988153548 USD** hasta el límite local de 4 USD. Son reservas preventivas, no facturación. No borres el ledger: los intentos fallidos también conservan su reserva.

Las pulsaciones del portal, los scripts de aceptación y las pruebas de límites **no están interceptados por este ledger**. No presentes el límite del generador como un límite global de toda la sesión. Mantén el objetivo de la campaña inferior a 5 USD y evita repetir pruebas de pago sin necesidad; los cargos de Apps, SQL y alojamiento son adicionales.

### Ejecuta una única tanda pequeña

```powershell
# No hace llamadas de red ni inferencia.
& $DemoPython .\tools\generate_gateway_load.py plan --pairs 4 --max-usd 0.20

# Refresca presupuesto, rutas y tarifa; puede usar SQL si el warehouse ya está encendido.
& $DemoPython .\tools\generate_gateway_load.py inspect
if ($LASTEXITCODE -ne 0) { throw 'No ejecutar carga: inspect no ha terminado correctamente.' }

# REAL: hasta 4 pares / 8 peticiones; conserva las reservas de toda la campaña.
& $DemoPython .\tools\generate_gateway_load.py run --pairs 4 --max-usd 0.20
```

No uses aquí el `run` por defecto de 2 USD: supera el margen de reservas restante. Si `inspect` o `run` se detienen, conserva el motivo; no cambies el registro para forzar la ejecución.

### Muestra el resultado

```powershell
$DemoCostRun = Get-ChildItem .\runs -Directory -Filter 'cost_*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-Content (Join-Path $DemoCostRun.FullName 'report.md')
Import-Csv (Join-Path $DemoCostRun.FullName 'requests.csv') |
  Select-Object pair_id,strategy,service,input_tokens,output_tokens,model_cost_estimate_usd,answer_correct |
  Format-Table -AutoSize
Get-Content (Join-Path $DemoCostRun.FullName 'summary.json')
```

Verifica que la carpeta corresponde a la ejecución recién impresa, especialmente si el proceso terminó antes de crear una nueva. En `report.md` compara **pares completos**, aciertos, tokens y coste estimado. `fixed` usa Llama 4 Maverick; `rule_routed` usa Gemma para tareas sencillas y Llama para la compleja. Una respuesta más barata pero incorrecta no acredita una mejora equivalente de calidad.

**Código que enseñar:** [generate_gateway_load.py](../tools/generate_gateway_load.py): `task_pair`, `Ledger.reserve`, envío sin reintentos y `report`. Señala la reserva **antes** de la llamada y el `run_id` de correlación.

Como respaldo identificado explícitamente como histórico, la tanda `cost_0bd56c47e5cd4530af77c2611fc7d489` completó ocho inferencias el 29/11: 6/8 aciertos numéricos y unos 0,001995 USD estimados de modelo. No es factura ni evidencia de ahorro del router nativo.

## 8. Demo 6: comparar consumo y presupuesto en Databricks

1. Abre Unity Gateway → **Gobernar/Govern → Usage Dashboard**. El tablero ya fue creado: no necesitas otro.
2. Selecciona periodo que incluya la ejecución, workspace `wsmvp` y el usuario de Azure CLI para la carga. Las llamadas del portal utilizan identidades de aplicación distintas.
3. En **Overview**, muestra solicitudes, tokens y usuarios. En **Spend**, contrasta modelos y gasto. En **Coding Agents**, muestra solo sesiones y consumo que efectivamente aparezcan.
4. Abre **Gobernar → Presupuestos**; si tu versión lleva a la consola de cuenta, busca allí `presupuesto-hospitality`.
5. Señala **ámbito**, **periodo**, **umbral compartido de 50 USD/mes** y las acciones de email/bloqueo. Son los valores consultados; si cambiaron, presenta los actuales.
6. Contrasta el gasto publicado con el umbral. El presupuesto no tiene por qué moverse visiblemente tras una carga de céntimos: el 0,0 % observado no equivale a gasto cero.
7. Vuelve a `report.md` y separa claramente reserva local, estimación por tokens y gasto publicado por Databricks. No atribuyas todo el gasto compartido a tu `run_id`.

**Qué decir:** «El presupuesto gobierna consumo de su ámbito. El informe del script permite aislar nuestro experimento. Son vistas complementarias y tienen tiempos de actualización distintos».

### SQL de evidencia, cuando haya permisos y datos

```powershell
Get-Content (Join-Path $DemoCostRun.FullName 'verify_usage.sql')
```

Copia ese SQL, que ya incorpora el `run_id` real, en SQL Editor. Selecciona el warehouse y ejecútalo una vez. Muestra estrategia, destino, solicitudes, tokens y latencia. No sustituyas la consulta por una sin filtro que mezcle toda la cuenta.

El notebook [03_observar_uso_y_costes.ipynb](../notebooks/03_observar_uso_y_costes.ipynb) amplía la observación de modelos y MCP. Revisa sus parámetros de workspace e intervalo UTC antes de ejecutarlo. En un ensayo anterior el operador no tenía acceso a `system.ai_gateway.usage`: disponer del tablero no demuestra acceso directo a la tabla. Si la consulta se deniega, muestra el tablero y los JSON disponibles, sin inventar filas.

Los registros suelen incorporarse dentro de una hora; el dashboard puede tener caché. Prepara datos anteriores para no depender de su llegada durante el directo. El presupuesto y las tablas analíticas no comparten necesariamente el mismo ritmo de actualización. [Uso y dashboard](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/usage-tracking), [presupuestos](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/budgets).

## 9. Demo 7: Codex con Qwen y preparación de Smart Routing

### Lo que puedes mostrar como observado

| Componente | Estado demostrado |
|---|---|
| Managed Configuration | Activada en el workspace |
| Smart Routing de cuenta | Activado; backend con fuentes `external=true` y `oss=true` |
| Modelo predeterminado publicado para Codex | `system.ai.qwen35-122b-a10b` |
| Petición mínima con Qwen | HTTP 200 y `OK`, aceptando `parallel_tool_calls=true` y definición de una herramienta |
| Ejercicio completo con Codex/Qwen | Pendiente |
| Decisión real del router | Pendiente; el selector de modelos seguía vacío |

La configuración publicada mantiene **modelo fijo**, con `smart_routing.enabled=false`. Activar la capacidad de cuenta no activa automáticamente el routing de esta configuración. No anuncies una comparación real de costes de Codex que aún no existe.

### Preparación offline para mostrar código y criterios de éxito

```powershell
& $DemoPython .\tools\prepare_codex_routing_demo.py plan
& $DemoPython .\tools\prepare_codex_routing_demo.py prepare

$DemoCodexRun = Get-ChildItem .\runs -Directory -Filter 'codex_routing_*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-Content (Join-Path $DemoCodexRun.FullName 'GUIA.md')
Get-Content .\deployment\codex-managed-config.json
& $CodexPython .\tools\codex_routing_wsl.py check
```

`prepare` genera cuatro copias independientes y no envía prompts. La comprobación del host debe indicar `native_auth_valid=true`; no se imprime el token.

```powershell
$DemoOccupancy = Join-Path $DemoCodexRun.FullName '01_occupancy_fixed'
Get-Content (Join-Path $DemoOccupancy 'hotel.py')
Get-Content (Join-Path $DemoOccupancy 'PROMPT.txt')
& $DemoPython (Join-Path $DemoOccupancy 'checks.py')

$DemoAllocation = Join-Path $DemoCodexRun.FullName '03_allocation_smart'
Get-Content (Join-Path $DemoAllocation 'PROMPT.txt')
& $DemoPython (Join-Path $DemoAllocation 'checks.py')
```

**Estas pruebas deben fallar inicialmente:** los ejercicios están incompletos a propósito. Ocupación pide que 60/80 y 10/20 produzcan 70 %, no una media de 62,5 %. Asignación pide un óptimo de 1.360 USD para diez habitaciones: grupo de seis y cuatro ventas directas.

### Qué enseñar en Omnigent

1. Abre la pestaña Omnigent y muestra el host WSL online.
2. Explica que **Codex es el agente/harness** y Qwen es el modelo servido por Databricks.
3. Muestra la configuración publicada y la evidencia local `runs/codex_model_selection/qwen-uc-result.json` si existe. Son resultados históricos identificados como tales.
4. Muestra la diferencia entre seleccionar un modelo fijo y seleccionar Smart Routing como modelo para Codex. Si el selector está vacío, muestra el bloqueo y termina el bloque aquí.
5. Enseña `observations.csv`: la comparación futura exige modelo observado, tokens, coste, fuente del coste y resultado de pruebas, no solo una etiqueta del selector.

**No iniciar ahora el ensayo autónomo dentro de la campaña actual:** el ejecutor protegido exige una reserva nueva de 1 USD y el margen local observado es solo 0,6988153548 USD antes de cualquier nueva carga. No se reinicia el ledger para obtener más margen. Además falta validar el selector y el recorrido completo.

Cuando se resuelvan esos requisitos, el orden preparado es ocupación fija, ocupación Smart, asignación Smart y asignación fija. Cada brazo necesita una sesión nueva y su propia carpeta, accesible desde el host WSL. Las carpetas Windows se ven bajo `/mnt/c/repos-altiadata/...`; no introduzcas una ruta `C:\...` como ruta Linux. Usa el contenido exacto de `PROMPT.txt`, verifica los tests y detén cada sesión al terminar. Las políticas deben adjuntarse **antes** de enviar el prompt.

No uses `ug codex --enable-smart-routing`: la [documentación vigente](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/coding-agent-model-selection) mantiene pausado Smart Routing para Codex en esa CLI. El entorno de esta demo usa [Omnigent](https://learn.microsoft.com/en-us/azure/databricks/omnigent/quickstart). Detalles: [Smart Routing Codex](Smart_Routing_Codex.md) y [ensayo real](Ejecucion_real_Codex.md).

## 10. Demo 8 opcional: limitar una identidad y mantener otra operativa

Este bloque usa los clientes locales y los servicios LLM, no el límite de seis consultas por minuto del portal. No lo combines con la prueba de permisos ni con otra carga.

1. En Unity Gateway → modelo `mallorca_hospitality.ai.revenue_llm` → **Rate limits**, guarda el estado anterior.
2. Identifica el service principal **Revenue del cliente local**. Es distinto del principal del portal y puede ser distinto de la identidad de ejecución de la App. Consulta solo su ID, sin imprimir secretos:

```powershell
& $DemoPython -c "import sys,os,json; sys.path.insert(0,'demo_unity_gateway'); from auth_runtime import load_demo_environment; load_demo_environment(); print(json.dumps({k:os.environ.get(k) for k in ('REVENUE_DB_CLIENT_ID','AGENT_DB_CLIENT_ID')},indent=2))"
```

3. Configura temporalmente **3 solicitudes por minuto** para el principal Revenue. Revisa que Atención tenga un ámbito independiente adecuado para el ensayo; conserva cualquier otra regla existente.
4. Muestra la configuración guardada y ejecuta primero el plan:

```powershell
& $DemoPython .\demo_unity_gateway\prueba_limites.py --offline

# REAL, OPCIONAL: como máximo 12 solicitudes pequeñas, sin reintentos automáticos.
& $DemoPython .\demo_unity_gateway\prueba_limites.py --output ".\runs\limites-$DemoStamp.json"
Get-Content ".\runs\limites-$DemoStamp.json"
```

5. Busca `revenue_429_observed=true` y `attention_succeeded_after_rejection=true`. Un 429 aislado puede proceder del proveedor: contrástalo con la regla y los registros. El script no demuestra por sí solo la causa (`cause_verified=false`).
6. Si no aparece la secuencia dentro del ensayo acotado, conserva el resultado como no demostrado y no repitas cargas para forzarlo.
7. Restaura exactamente los límites anteriores y verifica su lectura, también si la prueba falla.

**Qué mostrar en el portal ALTIA:** únicamente explicar que sus límites locales son otro control. No prometas que Revenue web se bloqueará por una regla aplicada a la identidad del cliente local. Consulta la [guía técnica de límites](Guia_despliegue_Databricks_Unity_Gateway.md) para el contrato de configuración.

## 11. Ensayo previo, respaldo y cierre

### Ensayo del portal, separado de la presentación

```powershell
# REAL: ejecuta varias llamadas a ambos agentes y casos negativos.
& $DemoPython .\tools\test_portal_remote.py
if ($LASTEXITCODE -ne 0) { throw 'La aceptación remota no ha pasado; revisar antes del directo.' }

$DemoPortalRun = Get-ChildItem .\runs -Directory -Filter 'portal-*' |
  Sort-Object LastWriteTime -Descending | Select-Object -First 1
Get-Content (Join-Path $DemoPortalRun.FullName 'summary.json')
```

El ensayo histórico del 27/11 completó 14/14 comprobaciones. Una ejecución nueva debe leerse por su propio resultado. No lances toda la suite entre cada demo: genera consumo adicional y no es necesario para mostrar las pantallas.

### Qué guardar antes de cerrar pestañas

| Evidencia | Ubicación |
|---|---|
| Respuesta Revenue y los dos casos válidos de Atención | Descargas JSON del portal |
| Denegación y recuperación de permisos | `runs/gateway-access-*/summary.json` y `restored-response.json` |
| Comparación de carga y presupuesto | `runs/cost_*/report.md`, `requests.csv`, `comparison.json`, `summary.json` |
| SQL filtrado por ejecución | `runs/cost_*/verify_usage.sql` |
| Estado real de Codex | `docs/Ejecucion_real_Codex.md` y las carpetas locales `runs/codex_*` |
| Estado de infraestructura | `.local/power/state.json` y comprobaciones de arranque fechadas |

Las carpetas `.local` y `runs` no se distribuyen al clonar. Si falta una evidencia histórica, no la reconstruyas con cifras inventadas; usa un resultado nuevo autorizado o explica la limitación.

### Recuperación rápida durante el directo

| Síntoma | Acción concreta |
|---|---|
| Botón deshabilitado | Conectar cuenta y terminar MFA; comprobar autorización del operador |
| Primera petición lenta | Esperar el arranque; no pulsar varias veces |
| `GATEWAY_ACCESS_DENIED` fuera de la demo de permisos | Verificar la restitución de `EXECUTE` del servicio afectado |
| `GATEWAY_AUTH_UNAVAILABLE` | Revisar vigencia de la credencial del portal fuera de la pantalla compartida |
| `MCP_TOOL_ERROR` con la reserva inexistente | Es el resultado esperado; no pedir al modelo que lo rellene |
| Presupuesto no cambia | Revisar periodo, ámbito, redondeo y retraso de datos; no aumentar gasto para mover la barra |
| Consulta a `system.ai_gateway.usage` denegada | Mostrar tablero o evidencias disponibles; no afirmar lectura de la tabla |
| Smart Routing sin modelos o sin decisión | Mantener el bloque como preparación; no presentar selección fija como automática |

Si una pantalla no se recupera en unos 30 segundos, pasa a una evidencia previa con fecha visible. Distingue siempre «este ensayo» de «la ejecución que acabamos de hacer».

### Detén los servicios cuando termine la sesión

```powershell
& $DemoPython .\tools\demo_power.py Detener --include-warehouse
& $CodexPython .\tools\codex_routing_wsl.py stop
& $DemoPython .\tools\demo_power.py Estado
```

El primer comando detiene Revenue, desactiva las revisiones de los tres contenedores e incluye el warehouse. Conserva `.local/power/state.json` para restaurar. No elimina datos ni configuraciones. Las sesiones de Atención solicitan su parada al terminar; si alguna respuesta indica cierre pendiente, revisa las sesiones Foundry:

```powershell
Push-Location .\deployment\foundry\revenue
try {
  azd ai agent sessions list --agent-name atencion --limit 100 --output table
  # Solo si queda una sesión del ensayo pendiente: sustituye el ID de ejemplo.
  # azd ai agent sessions stop <ID_DE_LA_SESION> --agent-name atencion --no-prompt
} finally {
  Pop-Location
}
```

Cerrar el navegador no detiene el cómputo. Tras la parada pueden persistir cargos de almacenamiento y recursos auxiliares. Ver [procedimiento de parada y restauración](Parar_y_arrancar_demo.md).
