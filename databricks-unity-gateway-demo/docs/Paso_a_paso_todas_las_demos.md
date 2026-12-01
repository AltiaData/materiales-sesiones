# Guion completo: agentes, gobierno, consumo y Codex en Unity Gateway

Guía del presentador para el entorno **wsmvp**, revisada el **1/12/2026**. El recorrido principal muestra dos agentes con runtimes diferentes, una entrada gobernada común y evidencias de ejecución. Codex ya genera código real con Gemma a través de Unity Gateway y supera diez comprobaciones. Smart Routing queda preparado y bloqueado por incompatibilidad de las rutas con Codex.

Esta guía cubre las demos de `databricks-unity-gateway-demo`, que son las de esta sesión. Los comandos se ejecutan desde esa carpeta dentro del repositorio único. El bloque de Codex incluye una prueba real y la publicación de Gemma para ese cliente; sus reservas figuran en el ledger compartido.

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
| 7 | Codex real y Smart Routing preparado | 6 min | Terminal + Databricks | Codex/Gemma: 10 comprobaciones; router nativo bloqueado |
| 8 | Límites por identidad, extensión técnica | 6 min | Gateway + terminal | Requiere configurar y ensayar el límite; no prometer 429 |
| Cierre | Detener cómputo | 3 min | Terminal | Procedimiento de parada/restauración disponible |

Para 25 minutos, usa arquitectura, Revenue, los dos casos válidos de Atención y gobierno. Para una sesión de aproximadamente una hora, añade el caso negativo, consumo, presupuesto y la preparación de Codex. La extensión de límites puede quedarse para preguntas.

**Superficies de la demo:** el **portal ALTIA** solo contiene Revenue y Atención; el **portal Databricks** contiene servicios, permisos, presupuesto y dashboard; **Codex CLI** ejecuta la demo fija local; **Omnigent** es el recorrido preparado para Smart Routing. No hay una pestaña de presupuesto o Smart Routing en el portal ALTIA.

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

Último registro leído el 1/12: **4,0660238352 USD reservados**, margen **0,0339761648 USD** hasta el límite preventivo de 4,10 USD. La tanda de 0,20 USD anterior ya no cabe; usa las evidencias existentes. Son reservas preventivas, no facturación. No borres el ledger: los intentos fallidos también conservan su reserva.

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

## 9. Demo 7: Codex real y Smart Routing preparado

### Demo A: Codex genera código a través de Unity Gateway

**Validado el 1/12/2026 a las 00:02 CET:** Codex CLI, modelo `system.ai.gemma-3-12b`, HTTP 200, salida completa y diez comprobaciones correctas. El cliente es Codex; Gemma es el modelo. Es una generación de código de un turno, sin herramientas ni subagentes.

```powershell
$DemoPython = Join-Path (Get-Location) '.venv\Scripts\python.exe'
& $DemoPython .\tools\demo_codex_gateway.py plan

# Ejecución real: una petición, con reserva persistente antes del envío.
& $DemoPython .\tools\demo_codex_gateway.py fixed
```

La tarea calcula ocupación ponderada: 60/80 y 10/20 deben dar **70 %**. Comprueba también longitudes, negativos, sobreocupación y disponibilidad cero. El código generado se revisa con una lista limitada de sintaxis y funciones antes de comprobarlo; no se ejecutan importaciones, acceso a archivos ni herramientas propuestas por el modelo.

Para presentar sin consumir más, reproduce la evidencia ya validada:

```powershell
$DemoCodexEvidence = '.\runs\demo_codex_fixed_4da1e3b9c450'
Get-Content (Join-Path $DemoCodexEvidence 'answer.txt')
& $DemoPython .\tools\demo_codex_gateway.py review --run-dir $DemoCodexEvidence
Get-Content (Join-Path $DemoCodexEvidence 'codex-events.jsonl')
```

Resultado observado: **459 tokens de entrada + 146 de salida = 605 tokens**; coste estimado de modelo **0,00017022726 USD**, excluyendo recargos Gateway y SQL. La reserva de esa ejecución fue **0,0131618568 USD**; no es una factura.

Configuración: `CODEX_HOME` propio por ejecución, proveedor local de transporte con destino fijo al Gateway, credencial Azure solo en memoria, servidor ligado a `127.0.0.1` y autenticado, una petición máxima, 1.024 tokens de salida, sin reintentos de inferencia. El transporte adapta roles consecutivos de Codex a la plantilla de Gemma, conserva las instrucciones y omite parámetros de herramientas incompatibles. Reenvía las cabeceras reales de Codex; no fabrica sesiones ni registros del dashboard. El proceso de transporte termina al cerrar la prueba.

### Qué mostrar en el portal para Coding Agents

1. Unity Gateway → **Agent Integrations / Codex**: están publicados Qwen y Gemma. El ejecutor selecciona **Gemma explícitamente**; el valor predeterminado compartido sigue siendo Qwen.
2. **Gobernar → Usage Dashboard → Coding Agents**: actualiza los datos, elige hoy o últimos 14 días y deja Model, User y Service en All.
3. La sesión exitosa es `01a22eb1-a2db-76b1-a9a2-e6ab839a3cc1`; el `run_id` es `demo_codex_fixed_4da1e3b9c450`. Úsalos para correlacionar con `summary.json`.
4. **Spend** y presupuesto `presupuesto-hospitality`: muestra gasto y tokens por separado. El presupuesto compartido es de 50 USD/mes; no representa el límite local de la demo.

**La recepción de estas sesiones en las tablas del dashboard sigue pendiente de comprobación.** Las peticiones contienen identificadores reales; eso no acredita todavía su clasificación por Databricks. Antes de estas demos, las 409 solicitudes observadas tenían `coding_agent=NULL` y ninguna sesión de cliente. No se ha arrancado el SQL Warehouse, que estaba detenido, para verificar la ingestión.

Tras refrescar, si sigue vacío, ejecuta esta consulta en el SQL Editor (consume cómputo SQL):

```sql
SELECT event_time, request_id, destination_name,
       session_metadata.coding_agent AS coding_agent,
       session_metadata.client_session_id AS client_session_id,
       input_tokens, output_tokens, request_tags
FROM system.ai_gateway.usage
WHERE workspace_id = '7405608238709314'
  AND event_time >= TIMESTAMP '2026-11-30 22:45:00'
  AND (request_tags['run_id'] = 'demo_codex_fixed_4da1e3b9c450'
       OR session_metadata.client_session_id = '01a22eb1-a2db-76b1-a9a2-e6ab839a3cc1')
ORDER BY event_time DESC;
```

El dashboard filtra sesiones con `client_session_id` no nulo. No basta con generar llamadas genéricas de chat. Si aparece la petición sin metadatos de sesión, revisa la clasificación del Gateway; no generes más carga para intentar corregirlo.

### Demo B: Smart Routing manteniendo Codex

```powershell
& $DemoPython .\tools\demo_codex_gateway.py smart
```

Este comando prepara cuatro ejercicios independientes y valida las rutas con el backend real **sin ejecutar inferencias**. Devuelve código 2 cuando el router rechaza la combinación. La carpeta se imprime en `exercises`; contiene `manifest.json`, `observations.csv` y código/prompts/pruebas para ocupación y asignación de habitaciones, tanto en modo fijo como Smart.

**Estado comprobado el 1/12:** `routes:validate` devuelve `is_supported=false`, `insufficient_eligible_options`; Qwen, Gemma y ambos GPT OSS devuelven `model_not_supported` con harness `codex`. Las opciones anunciadas por este backend son para `claude_code`. No se cambia a Claude Code ni se presenta una regla local como Smart Routing nativo.

Para mostrar el bloqueo y el material preparado:

```powershell
$DemoSmartEvidence = '.\runs\demo_codex_smart_e6fb51837563'
Get-Content (Join-Path $DemoSmartEvidence 'summary.json')
Get-Content (Join-Path $DemoSmartEvidence 'route-validation.json')
Get-Content (Join-Path $DemoSmartEvidence 'exercises\codex_routing_21bd53e4a480\manifest.json')
```

En **Omnigent → New session**, el recorrido previsto es harness **Codex**, engranaje → modelo **Smart Routing**, carpeta de un ejercicio nuevo. La tarea sencilla corrige la ocupación; la compleja asigna diez habitaciones para conseguir 1.360 USD netos. El criterio de éxito exige una decisión de ruta aplicada y las pruebas del ejercicio correctas, con modelo, tokens y coste observados.

**El ensayo manual posterior tampoco completó ese recorrido:** sesión `2606472743463560`, consultada el 1/12 a las 06:39 CET, estado `failed`. Omnigent registró `applied=false` y `router returned no verdict`; después intentó `gpt-6.1-terra` y el Gateway devolvió 403 porque el identificador antiguo ya no está disponible. La carpeta está bien seleccionada. No repetir el prompt: hace falta resolver la selección de rutas y el modelo UC compatible. La [referencia técnica](Smart_Routing_Codex.md) conserva los identificadores y el diagnóstico. El resultado correcto de Gemma en la demo fija depende de su adaptador; no acredita el funcionamiento de Gemma directamente en Omnigent.

**Corrección del host aplicada a las 06:51 CET:** se fijó el predeterminado UC `system.ai.qwen35-122b-a10b` y una lista permitida que bloquea `gpt-6.1-terra`. Se reinició el host y se verificó la resolución y autenticación sin inferencias. El runner de la sesión fallida se detuvo. Smart Routing continúa sin rutas Codex y la API específica del host devuelve `smart_routing=null`; por tanto este bloque sigue siendo una demostración del diagnóstico y la preparación. El cambio no valida una ejecución nativa de Qwen ni autoriza a presentar Smart Routing como operativo.

**Falta disponibilidad de rutas compatibles con Codex en el router de este workspace.** Las previews activadas y un catálogo publicado no resuelven ese rechazo. Conserva `route-validation.json` para revisar la disponibilidad con Databricks. Cuando cambie, vuelve a validar y prepara una reserva independiente antes de lanzar Omnigent. El ejecutor antiguo exige 1 USD adicional y políticas de sesión; ese margen no está disponible en esta campaña. El comando `smart` nunca lanza un agente autónomo automáticamente, incluso si la validación pasa.

La documentación mantiene pausado Smart Routing para `ug codex` y describe el recorrido alternativo con Omnigent. [Compatibilidad oficial](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/coding-agent-model-selection).

### Coste acumulado y cierre

El ledger conserva **4,0660238352 USD de reservas**, incluyendo todos los intentos fallidos; el tope preventivo es **4,10 USD**, con **0,90 USD de margen bajo los 5 USD del usuario**. Los costes estimados no sustituyen la factura. Los controles solo cubren las llamadas que pasan por estos ejecutores; no el cómputo de Apps/SQL ni actividad ajena a la campaña. No borres el ledger ni generes carga adicional para hacer crecer la barra.

El último presupuesto consultado publicaba 0,1 % de 50 USD: intervalo redondeado de **0,05 a menos de 0,10 USD**, sujeto a retraso. El transporte local de Codex se cierra al terminar y esta demo no crea despliegues con cómputo permanente. Usa [la referencia técnica](Smart_Routing_Codex.md) para mantenimiento y [las evidencias del ensayo](Ejecucion_real_Codex.md) para revisar el resultado.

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
