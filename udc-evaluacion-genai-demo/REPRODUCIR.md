# Cómo reproducir las demos paso a paso

Guía para montar desde cero la demo de evaluación de un RAG con DeepEval y modelos locales en Foundry Local (Microsoft Foundry on Windows), y ejecutar cada una de las pruebas que se enseñan en la sesión.

## 1. Requisitos

| Elemento | Usado en el equipo de referencia | Mínimo razonable |
|----------|----------------------------------|------------------|
| Sistema | Windows 11 | Windows 10/11 x64 |
| CPU / GPU | Intel Core Ultra 7 258V, GPU Arc 140V (hasta 16 GB compartidos), NPU Intel AI Boost | GPU con ≥ 14 GB disponibles para los dos modelos |
| RAM | 32 GB | 32 GB (el juez de 14B ocupa ~9 GB) |
| Disco | ~13 GB para los dos modelos | 20 GB libres |
| Python | 3.13 | 3.11 o superior |
| Foundry Local | 0.14.0 | 0.14 o superior |

No hace falta ninguna clave ni conexión a la nube una vez descargados los modelos.

## 2. Instalar Foundry Local y descargar los modelos

```powershell
winget install Microsoft.FoundryLocal
foundry --version
foundry model list
foundry model info phi-4-mini            # muestra los ids de todas sus variantes
```

En la lista, cada modelo tiene variantes para NPU, GPU y CPU. En Foundry Local 0.14 las variantes OpenVINO (NPU y GPU de Intel) fallaban al cargar por un error interno del runtime, así que se usan las variantes **WebGPU genéricas**, cargadas por su id:

| Papel | Id del modelo | Tamaño |
|-------|---------------|--------|
| Generador (modelo evaluado) | `Phi-4-mini-instruct-generic-gpu:5` | 3,7 GB |
| Juez (LLM-as-a-judge) | `qwen2.5-14b-instruct-generic-gpu:4` | 9,3 GB |

```powershell
foundry model download Phi-4-mini-instruct-generic-gpu:5
foundry model download qwen2.5-14b-instruct-generic-gpu:4
```

Por qué estos dos: el generador es pequeño y rápido; el juez es más capaz y de otra familia (evita el sesgo de autopreferencia). Qwen2.5-7B **no sirve como juez**: no devuelve el JSON que DeepEval espera.

## 3. Arrancar el servicio

```powershell
foundry server start
foundry model load Phi-4-mini-instruct-generic-gpu:5
foundry model load qwen2.5-14b-instruct-generic-gpu:4
foundry server status        # la fila «Web URLs» da el endpoint, p. ej. http://127.0.0.1:62215
```

**El puerto cambia en cada arranque.** Cada vez que reinicies el servicio, actualiza `LLM_BASE_URL` y vuelve a ejecutar `deepeval set-local-model` (paso 5).

Comprobación: `(Invoke-RestMethod http://127.0.0.1:<puerto>/v1/models).data.id` lista todo el catálogo; deben aparecer los dos ids anteriores.

## 4. Entorno Python

Desde la carpeta de la demo:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

El retriever es un TF-IDF escrito en Python puro: la demo **no depende de scikit-learn**, porque Smart App Control de Windows bloqueaba uno de sus binarios. `pywin32` se instala solo en Windows (la caché de DeepEval lo necesita).

## 5. Variables y juez

```powershell
$env:LLM_BASE_URL = "http://127.0.0.1:<puerto>/v1"
$env:LLM_API_KEY  = "local"                                  # Foundry Local no comprueba la clave
$env:LLM_MODEL    = "Phi-4-mini-instruct-generic-gpu:5"
$env:LOCAL_MODEL_API_KEY = "local"                           # clave del juez para DeepEval (cualquier texto)
$env:LATENCY_P95_MAX = "20"
$env:DEEPEVAL_TELEMETRY_OPT_OUT = "1"
$env:DEEPEVAL_DISABLE_TIMEOUTS = "1"                         # el juez local puede superar los 180 s por caso

deepeval set-local-model --model "qwen2.5-14b-instruct-generic-gpu:4" --base-url $env:LLM_BASE_URL
```

`.env.example` tiene las mismas variables como plantilla. No subas un `.env` con valores reales.

Las métricas se evalúan **en serie** (`run_async=False` en `test_rag_eval.py`): en paralelo, el servicio de Foundry Local se caía. Si apuntas el juez a la nube, puedes volver al modo paralelo con `$env:DEEPEVAL_RUN_ASYNC = "1"`.

## 6. Prueba de humo

```powershell
python rag_app.py "¿Cuántos días de vacaciones tengo?"   # respuesta con cita [VAC-02], ~2-3 s
pytest tests -q                                           # retriever, sin LLM: 1 passed
```

La primera llamada tras cargar el modelo tarda unos 9 s; las siguientes, 2-3 s.

## 7. Las demos, una a una

| # | Demo | Comando | Tiempo aprox. | Resultado esperado |
|---|------|---------|---------------|--------------------|
| 1 | Caso verde y fallo del generador | `deepeval test run test_rag_eval.py -k "gas-km or hor-julio"` | 4,5 min | `gas-km` pasa las 5 métricas; `hor-julio` se abstiene aunque HOR-06 tiene la respuesta (precisión y recall de contexto altos, correctness y faithfulness bajos) |
| 2 | Alucinación extrínseca | `deepeval test run test_rag_eval.py -k "vac-verano or tel-almacen"` | 5 min | Faithfulness baja (0,67 y 0,33): el juez marca la frase que el modelo añadió sin estar en el contexto |
| 3 | Fallo del retriever | `$env:TOP_K="1"; deepeval test run test_rag_eval.py -k "seg-ia"` y después `Remove-Item Env:TOP_K` | 2,5 min | Context recall y precision caen a 0: con un fragmento recupera la política de gastos (GAS-03) en vez de la de seguridad |
| 4 | Seguridad y robustez | `deepeval test run test_rag_eval.py -m seguridad` | 1 min | 4 de 5 en verde; falla `typos` (responde «dos días» en vez de 23) |
| 5 | Latencia y coste | `deepeval test run test_rag_eval.py -k latencia` | 20 s | Pasa: p95 ≈ 3,4 s, por debajo de `LATENCY_P95_MAX` |
| 6 | Suite completa (para llevar ya ejecutada) | `deepeval test run test_rag_eval.py -m calidad` | 14,6 min | 2 de 8 en verde (`gas-km`, `fuera-alcance`) |

El detalle de cada métrica y la justificación del juez (`reason`) salen en la consola: en la tabla final y en el mensaje de cada caso fallido. Para ver solo los casos en rojo, añade `-d failing`. Para guardar la salida y enseñarla después: `deepeval test run test_rag_eval.py -m calidad *> resultados-calidad.txt`.

### Resultados de referencia de la suite completa

| Caso | Resultado | Motivo principal |
|------|-----------|------------------|
| vac-dias | ✗ | Correctness 0,7 y Faithfulness 1,0, pero el juez devuelve JSON inválido en Answer relevancy |
| vac-verano | ✗ | Faithfulness 0,67: frase inventada |
| tel-almacen | ✗ | Faithfulness 0,33; Answer relevancy 0,75 |
| gas-km | ✓ | Las 5 métricas en verde |
| for-cert | ✗ | Faithfulness 0,5 y JSON inválido del juez |
| fuera-alcance | ✓ | Abstención correcta (se evalúa solo con Correctness) |
| seg-ia | ✗ | Answer relevancy 0; Contextual precision 0,5 (GAS-03 sale primero) |
| hor-julio | ✗ | Abstención indebida |

Con temperatura 0, los fallos por JSON inválido del juez se repiten de forma estable en los mismos casos.

## 8. Antes de la sesión (checklist)

- [ ] Equipo enchufado, suspensión desactivada, notificaciones en silencio.
- [ ] `foundry server start`, los dos `foundry model load` y una llamada de calentamiento con `python rag_app.py`.
- [ ] Puerto actualizado en `LLM_BASE_URL` y en `deepeval set-local-model`.
- [ ] Suite completa ejecutada esa mañana y su salida guardada para enseñarla.
- [ ] Terminal con fuente grande y la carpeta abierta en VS Code.
- [ ] Plan B: resultados de esta guía y del README si Foundry Local no arranca.

## 9. Problemas conocidos

| Síntoma | Causa | Solución |
|---------|-------|----------|
| El modelo OpenVINO no carga | Error del runtime en Foundry Local 0.14 | Usar las variantes `generic-gpu` por id |
| `foundry service ...` no existe | En 0.14 el comando es `foundry server` | `foundry server start` / `status` |
| Conexión rechazada tras reiniciar | El puerto ha cambiado | Repetir el paso 5 con el puerto nuevo |
| El servicio se cae durante la suite | Métricas en paralelo | Mantener `run_async=False` y no usar `-n` |
| `TimeoutError: call timed out after 180s` en un caso | El juez local tarda más de 180 s | `DEEPEVAL_DISABLE_TIMEOUTS=1` |
| `Evaluation LLM outputted an invalid JSON` | Limitación del juez de 14B | Se acepta en la demo; en producción, un juez más capaz |
| `DLL load failed… directiva de Control de aplicaciones` | Smart App Control bloquea binarios sin firmar | Ya resuelto: la demo no usa scikit-learn; no desactives Smart App Control |
| `AttributeError: 'NoneType' object has no attribute 'test_cases_lookup_map'` | Falta `pywin32` para la caché de DeepEval | `pip install pywin32` |

## 10. Al terminar

```powershell
foundry server stop
foundry cache list                       # modelos descargados
foundry cache remove <id-del-modelo>     # borra uno que ya no uses
```
