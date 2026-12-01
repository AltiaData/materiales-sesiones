# Codex funciona con Gemma; Smart Routing sigue bloqueado

**Corrección del host aplicada el 1/12/2026, 06:51 CET:** el proveedor `demo` queda vinculado explícitamente al harness `codex-native`, con predeterminado `system.ai.qwen35-122b-a10b` y lista permitida limitada a ese identificador UC. Se reinició el host aislado. `codex_routing_wsl.py check` confirma `native_auth_valid=true`, `resolved_default_model=system.ai.qwen35-122b-a10b` y `retired_model_blocked=true`. La configuración anterior queda respaldada en `~/.local/share/altia-codex-routing/config/config.before-uc-binding.yaml` dentro de WSL. El arranque conserva esta corrección mediante `tools/codex_inference_binding.py`.

Esta comprobación **corrige la elección del identificador antiguo, pero no certifica una ejecución nativa de Qwen**. La demo funcional de Gemma descrita abajo sigue usando su adaptador independiente. No se hicieron inferencias nuevas para aplicar o comprobar la corrección.

**Smart Routing no quedó resuelto:** después del reinicio, la API específica del host sigue devolviendo `smart_routing=null` y el router de Unity Gateway no anuncia rutas para `codex`. El selector del host continúa devolviendo entradas GPT del catálogo interno de Codex; la nueva lista permitida rechaza esos identificadores aunque aparezcan en la interfaz. Evidencia: `.local/codex-routing/correction-verification.json`. Falta corregir el catálogo y la selección en el backend gestionado, o disponer de servicios UC que anuncien compatibilidad nativa con Codex y sean aceptados por su router. No cambiar `supported_api_types` manualmente ni introducir alias para aparentar esa compatibilidad. La configuración de enrutamiento del servidor no está expuesta por las API de administración consultadas.

**Ensayo del 1/12/2026, 00:02 CET.** Codex CLI ejecutó una petición real con `system.ai.gemma-3-12b`: HTTP 200, salida completa y diez comprobaciones correctas de la función de ocupación. Es una generación de código de un turno, sin herramientas ni subagentes. Smart Routing nativo no se ejecutó: el backend rechaza los candidatos disponibles para Codex.

- Ejecutor: `tools/demo_codex_gateway.py fixed`, con perfil aislado y transporte local autenticado de una petición.
- Evidencia: `runs/demo_codex_fixed_4da1e3b9c450/{summary.json,answer.txt,codex-events.jsonl,response.sse}`.
- Sesión real: `01a22eb1-a2db-76b1-a9a2-e6ab839a3cc1`.
- Tokens: 459 de entrada y 146 de salida. Modelo estimado: 0,00017022726 USD, sin recargos de Gateway ni SQL.
- Reserva de esa petición: 0,0131618568 USD. No es gasto facturado.

El transporte integra el rol `developer` en instrucciones de sistema, combina mensajes consecutivos del mismo rol y omite parámetros de herramientas incompatibles con Gemma. Conserva las cabeceras reales de Codex. **Falta verificar su ingestión y clasificación en Coding Agents**; el SQL Warehouse estaba detenido y no se arrancó para comprobarla.

## Configuración que se puede mostrar

- Modelos publicados: Qwen y `system.ai.gemma-3-12b`; [configuración conservada](../deployment/codex-managed-config.json). El ejecutor selecciona Gemma explícitamente; el valor predeterminado compartido sigue siendo Qwen.
- Recurso administrado: `coding-agent-configs/4b50d874-2e43-43fc-97f4-772badfb1c68`.
- Managed Configuration del workspace y Smart Routing de la cuenta se habilitaron en el ensayo del 29/11. El perfil administrado conserva el modelo fijo y no activa selección automática.
- El selector consultado devolvió `models=[]`. La validación directa posterior del router devuelve `is_supported=false`, `insufficient_eligible_options` y `model_not_supported` para los candidatos Codex. Evidencia: `runs/demo_codex_smart_e6fb51837563/route-validation.json`.
- La demo fija usa Codex CLI nativo. Omnigent y el host WSL se conservan para el recorrido futuro de Smart Routing; no son otro agente Foundry ni una Databricks App.

Qwen respondió a peticiones reales, pero los ejercicios completos agotaron su salida en razonamiento. Gemma necesitó omitir `parallel_tool_calls` y adaptar la alternancia de roles. El último ensayo incorpora ambas correcciones. Todos los intentos fallidos mantienen su reserva. El backend de Smart Routing anuncia opciones para `claude_code`; no se ha cambiado Codex por Claude Code. Falta disponibilidad de rutas compatibles con Codex en este workspace, además de la reserva para ejecutarlo.

## El presupuesto limita el siguiente ensayo

El ledger conserva **4,0660238352 USD reservados**, con tope preventivo de **4,10 USD** y 0,90 USD de margen bajo los 5 USD solicitados. Son reservas preventivas, no gasto facturado. No se ha reiniciado el registro. La validación de Smart Routing no envía inferencias ni lanza automáticamente un agente, incluso si una validación futura pasa.

El límite global de la campaña es 5 USD de consumo de modelos contemplado por sus controles; no cubre cómputo de Apps, SQL Warehouse ni auxiliares Azure. Antes de otra ejecución real, vuelve a comprobar presupuesto, tarifas y reservas. No borres ni reinicies el ledger para recuperar margen.

Usa el [guion principal](Paso_a_paso_todas_las_demos.md#9-demo-7-codex-real-y-smart-routing-preparado) para ejecutar o reproducir la evidencia sin consumo y mostrar el material preparado para Smart Routing. La [referencia de Smart Routing](Smart_Routing_Codex.md) detalla sus requisitos. El ejecutor nativo anterior exige una reserva de 1 USD y no cabe en la campaña restante.

## Operación del host local

La demo fija nueva no necesita el host WSL. Para el recorrido opcional de Omnigent, ejecutar desde `databricks-unity-gateway-demo/`:

```powershell
$CodexPython = Join-Path (Get-Location) '.local\codex-routing\venv\Scripts\python.exe'
& $CodexPython .\tools\codex_routing_wsl.py status
& $CodexPython .\tools\codex_routing_runtime.py inspect
```

Para iniciar o detener expresamente el host:

```powershell
& $CodexPython .\tools\codex_routing_wsl.py start
& $CodexPython .\tools\codex_routing_wsl.py stop
```

El arranque del 30/11 a las 18:13 CET dejó el host online sin runners de sesión activos; es una comprobación fechada, no un estado permanente. Usa `status` antes de presentar. Evidencia local de ese arranque: `.local/power/start-20261130.json` y `.local/codex-routing/wsl-status.txt`.

El [inventario y plan de limpieza](Inventario_y_limpieza.md) identifica qué conservar para presentar y qué retirar al desmontar la demo. El detalle cronológico anterior de este documento está en la copia local de documentación y en el historial Git.
