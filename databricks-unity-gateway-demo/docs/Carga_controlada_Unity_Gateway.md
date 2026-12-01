# Carga real con reserva de coste y comparativa de modelos

Para presentar la demo completa, utiliza el [paso a paso con comandos y pantallas](Paso_a_paso_todas_las_demos.md). El ledger observado el 1/12 conserva 4,0660238352 USD reservados, con 0,0339761648 USD hasta el tope preventivo de 4,10 USD. Los ejemplos de tandas grandes ya no caben: presenta las evidencias existentes y comprueba el ledger antes de cualquier envío.

`tools/generate_gateway_load.py` genera actividad real de inferencia en Unity Gateway para mostrar peticiones, tokens, latencia y consumo frente al presupuesto. Por defecto solo muestra el plan, sin red ni gasto de inferencia. El modo `run` es el que envía peticiones.

La comparación utiliza las mismas tareas sintéticas de hotelería en dos estrategias:

| Estrategia | Selección del modelo |
|---|---|
| `fixed` | Llama 4 Maverick para todas las tareas |
| `rule_routed` | Gemma 3 12B para las tareas sencillas y Llama 4 Maverick para la tarea de varios pasos |

La segunda estrategia es una **regla explícita del cliente**, no Smart Routing nativo de Databricks. Se alterna el orden de ejecución; solo se comparan pares completos. Se comprueba la respuesta numérica esperada para no presentar ahorro ignorando errores de la respuesta. Esta comprobación no equivale a evaluar toda la calidad de las explicaciones ni a un benchmark representativo.

## El presupuesto existente y el límite de la carga tienen alcances distintos

Consulta autenticada realizada el **29/11/2026** en `wsmvp`:

| Configuración observada | Valor |
|---|---|
| Presupuesto | `presupuesto-hospitality` |
| Ámbito | Unity Gateway, workspace `7405608238709314`, sin filtro por tags |
| Umbral compartido mensual | 50 USD; email y bloqueo |
| Umbral por usuario diario | 20 USD |
| Umbral por usuario mensual | 40 USD |
| Consumo compartido publicado por la API | 0,0 %, redondeado hacia abajo a una décima |

La API no devolvió acciones en los dos umbrales por usuario. El 0,0 % **no demuestra gasto cero**: con un umbral de 50 USD representa un intervalo publicado desde 0 hasta menos de 0,05 USD, antes de considerar el retraso de actualización. El script vuelve a consultar el presupuesto antes de ejecutar y durante la carga; este cuadro es una observación histórica, no configuración impuesta.

El límite mensual de 50 USD no protege una prueba de 5 USD. El script impone un límite adicional de **reserva conservadora**, con estas reglas:

- Límite por ejecución: 2 USD por defecto; nunca admite más de 4,10 USD.
- Límite acumulado: 4,10 USD (0,90 USD de margen bajo los 5 USD solicitados) entre ejecuciones, persistido en `.local/gateway-load/ledger.json`. No se reinicia al volver a ejecutar el comando.
- El plan por defecto pide 60 pares, 120 llamadas, con una reserva aproximada de **1,518 USD** y un máximo de 384 tokens de salida por llamada.
- Reserva antes de enviar: dos veces el coste acotado del modelo, usando un techo de 0,10 USD/DBU, más **0,01 USD por llamada de margen para Gateway**. Ese margen no es una tarifa oficial ni consumo observado.
- La entrada está limitada a los prompts ASCII incorporados y se reserva por bytes más 1.024 tokens de margen de formato. No admite prompts arbitrarios, herramientas, conversación acumulada ni agentes autónomos.
- Una petición cada vez, sin reintentos ni redirecciones. Se detiene ante errores HTTP, timeout, ausencia de uso, tokens fuera del límite o cambio de rutas. Una petición fallida conserva su reserva porque podría haberse ejecutado en el servidor.
- Solo admite los dos destinos pay-per-token revisados, sin rutas alternativas ni configuración adicional no revisada. Recomprueba sus rutas antes de cada par.
- Un bloqueo de archivo impide dos ejecuciones simultáneas desde esta instalación. Un cierre abrupto conserva el registro y deja el bloqueo para revisión manual.

**No es posible garantizar un máximo absoluto de factura con un presupuesto de Unity Gateway.** Databricks documenta que el bloqueo usa una estimación aproximada, puede retrasarse y no interrumpe solicitudes activas. El script deja 1 USD de margen respecto a los 5 USD solicitados, reduce mucho el consumo previsto y detiene nuevas llamadas según su reserva, pero no controla cambios de tarifa, otros usuarios, otras herramientas o cargos externos. No borres ni cambies de instalación el registro acumulado para eludir el límite. [Limitaciones oficiales](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/budgets#limitations).

## Preparar y ejecutar

Desde la carpeta `databricks-unity-gateway-demo`:

```powershell
# Solo plan: no autentica ni invoca modelos.
python .\tools\generate_gateway_load.py plan

# Usa las dependencias de demo_unity_gateway/requirements.txt en el entorno existente.
# Si la sesión ha caducado, autentica al usuario del workspace:
az login --tenant 6d20de0d-7ad9-4987-a70d-4f3e06b8194a

# Refresca presupuesto, rutas y precio. No invoca modelos.
.\.venv\Scripts\python.exe .\tools\generate_gateway_load.py inspect

# Carga completa por defecto: hasta 120 llamadas, reserva máxima de 2 USD.
.\.venv\Scripts\python.exe .\tools\generate_gateway_load.py run
```

En este equipo, los identificadores consultados se guardan en `.local/gateway-load/settings.json`, excluido de Git. En otra instalación, el primer `inspect` necesita `--account-id <ID_CUENTA>` y `--budget-id <ID_PRESUPUESTO>`. Los parámetros de tenant son configurables con `--tenant-id`; el host, workspace, warehouse y modelos están deliberadamente fijados a esta demo y no son un lanzador genérico de carga.

Para un ensayo mínimo, usa `run --pairs 2 --max-usd 0.10`. Esas reservas también cuentan contra los 4,10 USD acumulados. Si necesitas más actividad, revisa primero `plan --pairs 100 --max-usd 3` y ejecuta esos mismos argumentos con `run`, siempre que quede reserva acumulada suficiente. No ejecutes primero una tanda grande y luego otra esperando que el límite se reinicie.

`inspect` consulta la tarifa en `system.billing.list_prices` mediante el warehouse existente **solo si ya está encendido**. No arranca compute. Esa consulta y el dashboard tienen su propio coste SQL, separado del coste de inferencia y Gateway. El snapshot caduca tras 24 horas; las tasas DBU de los modelos requieren nueva revisión transcurridos 30 días desde el 29/11/2026.

Para interrumpir la carga, pulsa Ctrl+C. La petición que ya esté en el servidor puede terminar y facturarse. Después de un cierre forzado, comprueba que no queda ningún proceso de carga antes de eliminar únicamente `.local/gateway-load/load.lock`; conserva `ledger.json` y las evidencias. Un registro corrupto o un error de autenticación bloquea la ejecución.

## Qué mostrar en la sesión

1. Abre **Unity Gateway → Gobernar → Usage Dashboard** y **presupuesto-hospitality**. Anota el periodo, el usuario y el consumo anterior.
2. Muestra `plan`: modelos, número máximo de llamadas, tokens y reserva. Explica que una reserva de 1,518 USD no significa que se vaya a gastar ese importe; el coste del modelo será normalmente mucho menor.
3. Ejecuta `run`. Cada línea muestra tarea, estrategia, servicio, acierto y reserva acumulada. La carga usa la identidad del usuario de Azure CLI, no los service principals de los agentes hoteleros.
4. Abre `runs/cost_<id>/report.md`: compara tokens y coste estimado del modelo para pares completos, junto con los aciertos. `requests.csv` permite inspeccionar cada llamada; `summary.json` recoge la razón de parada y el presupuesto antes y después.
5. Consulta `runs/cost_<id>/verify_usage.sql` para filtrar exclusivamente esta ejecución mediante `request_tags['run_id']`. También se envían `strategy`, `complexity` y `pair_id`. Estos tags identifican solicitudes; **no cambian el presupuesto al que se imputa el consumo**.
6. Refresca el dashboard y el presupuesto cuando los datos hayan llegado. Con un presupuesto mensual de 50 USD y una carga pequeña, la barra puede variar muy poco o conservar el mismo porcentaje redondeado. Muestra también importes, peticiones y tokens; no aumentes la carga para forzar una barra llamativa.

Los registros de `system.ai_gateway.usage` suelen llegar dentro de una hora y el dashboard puede tener resultados en caché. La actualización programada del panel es cada seis horas; refrescarlo no acelera la ingestión de tablas. Los datos de facturación pueden tardar varias horas. [Seguimiento de uso](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/usage-tracking), [estado del presupuesto](https://docs.databricks.com/api/budgets/v1/budget-spend-status).

El script diferencia tres magnitudes: **reserva de seguridad**, **estimación del modelo a partir de tokens reportados**, y **porcentaje compartido publicado por el presupuesto**. No atribuye todo el cambio del presupuesto a este script si hay otras actividades concurrentes. `system.billing.usage` es la referencia del consumo facturado por Databricks, valorado con la tarifa correspondiente al periodo.

## Relación con el vídeo de Smart Routing

La referencia es [Automatically Route Every Task to the Right Model with Unity Gateway](https://www.youtube.com/watch?v=CNwE8Sh8xbA), de Databricks. La comparación controlada de este script ilustra el efecto de seleccionar un modelo más económico para trabajo sencillo, pero no demuestra el comportamiento del router nativo ni reproduce sus cifras de ahorro.

La [demo de Smart Routing con Codex](Smart_Routing_Codex.md) añade el recorrido nativo mediante **Omnigent**, manteniendo Codex como harness y eligiendo Smart Routing como modelo. Incluye dos ejercicios, copias independientes para comparar con modelo fijo y una plantilla de evidencias. Prepara el material sin inferencias con `python tools/prepare_codex_routing_demo.py prepare`.

La documentación vigente indica que Smart Routing para `ug codex` está pausado; el recorrido de Omnigent es distinto. [Selección de modelos y Smart Routing](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/coding-agent-model-selection).

El preparador no arranca sesiones automáticamente. Las sesiones abiertas manualmente en Omnigent **no están interceptadas por el ledger del generador**. El ejecutor protegido `run_prepared_codex_session.py` exige una reserva previa en el mismo ledger, pero este registro tampoco intercepta cada llamada interna del agente. Los ensayos protegidos realizados conservaron sus reservas dentro de la campaña. El guion explica las políticas de sesión y por qué no se puede prometer un máximo absoluto de factura para un agente autónomo.

## Tarifas y validación

Las tasas publicadas por millón de tokens son 7,143 DBU de entrada y 21,429 de salida para Llama 4 Maverick; 2,143 y 7,143 para Gemma 3 12B. Se multiplican por el precio efectivo USD/DBU obtenido del workspace. La facturación reciente observada de esta demo usa `PREMIUM_SERVERLESS_REAL_TIME_INFERENCE_EU_WEST`; el script exige esa SKU y no sustituye una tarifa faltante por otra. [Tarifas oficiales y fórmula](https://www.databricks.com/product/pricing/foundation-model-serving).

```powershell
python -m unittest discover -s tools/tests -p test_generate_gateway_load.py -v
```

Las pruebas son offline y comprueban persistencia de reservas antes de enviar, límites acumulados, concurrencia, parada sin reintentos, respuesta sin métricas, rutas no admitidas, redondeo del presupuesto y emparejamiento de resultados. Los dobles de API no generan actividad ni demuestran una inferencia autenticada.
