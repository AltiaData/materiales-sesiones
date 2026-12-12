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

**El puerto cambia en cada arranque.** Cada vez que reinicies el servicio, actualiza `LLM_BASE_URL` y `LOCAL_MODEL_BASE_URL` en `.env` (paso 5).

Con el entorno Python ya instalado (paso 4), hay un atajo que hace todo esto y además escribe el puerto en `.env`. La interfaz web y el cuaderno lo usan:

```powershell
python -c "import foundry_local as fl; fl.preparar()"                 # arranca si hace falta, carga los dos modelos y actualiza .env
python -c "import foundry_local as fl; fl.preparar(reiniciar=True)"   # lo mismo, parando antes el servidor (≈ 1 min)
```

Comprobación: `(Invoke-RestMethod http://127.0.0.1:<puerto>/v1/models).data.id` lista todo el catálogo; deben aparecer los dos ids anteriores.

## 4. Entorno Python

Desde la carpeta de la demo:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

El retriever es un TF-IDF escrito en Python puro: la demo **no depende de scikit-learn**, porque Smart App Control de Windows bloqueaba uno de sus binarios. `pywin32` se instala solo en Windows (la caché de DeepEval lo necesita). `ipykernel` es para ejecutar `demo.ipynb` en VS Code. La interfaz web no necesita nada más: usa solo la biblioteca estándar.

## 5. Variables y juez

Toda la configuración vive en un fichero `.env` en la carpeta de la demo. Créalo a partir de la plantilla:

```powershell
Copy-Item .env.example .env
```

Y edítalo con el puerto de `foundry server status` (el mismo en las dos URL):

```dotenv
# Generador (modelo evaluado)
LLM_BASE_URL=http://127.0.0.1:<puerto>/v1
LLM_API_KEY=local                                  # Foundry Local no comprueba la clave
LLM_MODEL=Phi-4-mini-instruct-generic-gpu:5
# Juez de DeepEval (sustituye a «deepeval set-local-model»)
USE_LOCAL_MODEL=YES
LOCAL_MODEL_NAME=qwen2.5-14b-instruct-generic-gpu:4
LOCAL_MODEL_BASE_URL=http://127.0.0.1:<puerto>/v1
LOCAL_MODEL_API_KEY=local                          # cualquier texto, pero tiene que existir
# Perillas de la demo
PROMPT_VERSION=v1
TOP_K=2
LATENCY_P95_MAX=20
DEEPEVAL_TELEMETRY_OPT_OUT=1
DEEPEVAL_DISABLE_TIMEOUTS=1                        # el juez local puede superar los 180 s por caso
```

No hay que cargarlo a mano: `rag_app.py` (con `python-dotenv`) y DeepEval leen `.env` al arrancar. Una variable definida en la sesión (`$env:TOP_K="1"`) tiene prioridad sobre el fichero, que es lo que usan las regresiones en directo.

Ya **no hace falta `deepeval set-local-model`**: las variables `LOCAL_MODEL_*` mandan sobre lo que ese comando guarda en `.deepeval/`. Si lo usas de todos modos, escribe la URL literal: `$env:LLM_BASE_URL` solo lee variables de la sesión de PowerShell, no del `.env`, y si no está definida le pasa una cadena vacía.

No subas el `.env` (está en `.gitignore`).

Las métricas se evalúan **en serie** (`run_async=False` en `test_rag_eval.py`): en paralelo, el servicio de Foundry Local se caía. Si apuntas el juez a la nube, puedes volver al modo paralelo con `$env:DEEPEVAL_RUN_ASYNC = "1"`.

## 6. Prueba de humo

```powershell
python rag_app.py "¿Cuántos días de vacaciones tengo?"   # respuesta con cita [VAC-02], ~2-3 s
pytest tests -q                                           # retriever, sin LLM: 1 passed
python web_app.py                                         # abre http://127.0.0.1:8765 y prueba una pregunta en el Chat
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

### Desde la interfaz web

```powershell
python web_app.py        # http://127.0.0.1:8765
```

1. **Evaluar**: cada tarjeta es una fila de la tabla anterior y muestra su llamada a deepeval, el tiempo aproximado y el resultado esperado. **▶ Lanzar** la ejecuta en segundo plano y enseña la salida en directo. Solo se puede lanzar una evaluación a la vez.
2. Con la casilla **Reiniciar Foundry Local** activada (por defecto), antes de evaluar reinicia el servidor, carga los dos modelos y escribe el puerto nuevo en `.env`. Añade ≈ 1 min y evita la caída de Foundry Local 0.14 tras varios minutos de uso seguido (sección 9). Solo actúa si `LLM_BASE_URL` es local.
3. Al terminar, **ver resultados →** abre la ejecución en **Resultados**: demo, llamada, ruta del JSON y del log, resumen, mapa de calor caso × métrica y, por caso, cada métrica frente a su umbral con la razón del juez.
4. **Chat** sirve para enseñar en segundos lo que la evaluación tarda minutos en medir: el prompt v1 frente al v2 (su texto se ve en el panel) y `TOP_K` 2 frente a 1, con la similitud de la pregunta con cada documento.

Cada ejecución queda en `runs/<fecha>-<demo>.json` y `.log`. Para borrar las de pruebas, borra esos ficheros.

### Desde el cuaderno

[demo.ipynb](demo.ipynb) hace la preparación (Foundry Local, modelos, puerto en `.env`, prueba de humo), prueba el chat y lanza las demos 1 a 5 y la regresión, reiniciando Foundry Local antes de cada una. La suite completa es opcional (`EJECUTAR_SUITE_COMPLETA = True`). Sus ejecuciones también quedan en `runs/` y se ven en la web. Para abrirlo en VS Code, elige el intérprete de `.venv` como kernel. Ejecutado entero tarda unos 25 min.

## 8. Antes de la sesión (checklist)

- [ ] Equipo enchufado, suspensión desactivada, notificaciones en silencio.
- [ ] Foundry Local arrancado, los dos modelos cargados y el puerto en `.env` (`LLM_BASE_URL` y `LOCAL_MODEL_BASE_URL`): `python -c "import foundry_local as fl; fl.preparar()"` o la sección 1 de `demo.ipynb`.
- [ ] Llamada de calentamiento: `python rag_app.py` o una pregunta en el Chat de la web.
- [ ] `demo.ipynb` reejecutado esa mañana y guardado: deja las demos 1 a 5 y la regresión en `runs/`.
- [ ] Suite de calidad completa ejecutada esa mañana (tarjeta «Suite de calidad completa» de la web, ≈ 15 min). Si Foundry Local se cae a mitad, quedan las demos sueltas del cuaderno.
- [ ] `python web_app.py` arrancado, el navegador en http://127.0.0.1:8765 con zoom grande, y la pestaña Resultados con las ejecuciones del día.
- [ ] Casilla «Reiniciar Foundry Local» activada en la pestaña Evaluar (ver STORYTELLING para cuándo quitarla).
- [ ] Terminal con fuente grande y la carpeta abierta en VS Code.
- [ ] Plan B: la pestaña Resultados y `demo.ipynb` con las ejecuciones de la mañana; si tampoco hay web, los resultados de esta guía y del README.

## 9. Problemas conocidos

| Síntoma | Causa | Solución |
|---------|-------|----------|
| El modelo OpenVINO no carga | Error del runtime en Foundry Local 0.14 | Usar las variantes `generic-gpu` por id |
| `foundry service ...` no existe | En 0.14 el comando es `foundry server` | `foundry server start` / `status` |
| Conexión rechazada tras reiniciar | El puerto ha cambiado | Repetir el paso 5 con el puerto nuevo |
| El servicio se cae durante la suite | Métricas en paralelo | Mantener `run_async=False` y no usar `-n` |
| Tras unos 8 min de evaluación seguida: `500 - WebGPU validation failed. [CommandEncoder] is already finished` y después el servicio se cae (`foundrylocald.exe`, `0xc0000409` en `onnxruntime_providers_webgpu.dll`) | El proveedor WebGPU de Foundry Local 0.14 se degrada al alternar generador y juez durante varios minutos, aunque sea en serie | Reiniciar antes de cada demo: `foundry server restart`, cargar los dos modelos y actualizar el puerto. `demo.ipynb` y la web (casilla «Reiniciar Foundry Local») lo hacen solos con `foundry_local.preparar(reiniciar=True)` |
| `TimeoutError: call timed out after 180s` en un caso | El juez local tarda más de 180 s | `DEEPEVAL_DISABLE_TIMEOUTS=1` |
| `Evaluation LLM outputted an invalid JSON` | Limitación del juez de 14B | Se acepta en la demo; en producción, un juez más capaz |
| `DLL load failed… directiva de Control de aplicaciones` | Smart App Control bloquea binarios sin firmar | Ya resuelto: la demo no usa scikit-learn; no desactives Smart App Control |
| `AttributeError: 'NoneType' object has no attribute 'test_cases_lookup_map'` | Falta `pywin32` para la caché de DeepEval | `pip install pywin32` |

## 10. Al terminar

```powershell
# Ctrl+C en la terminal de «python web_app.py» para parar la interfaz web
foundry server stop
foundry cache list                       # modelos descargados
foundry cache remove <id-del-modelo>     # borra uno que ya no uses
```
