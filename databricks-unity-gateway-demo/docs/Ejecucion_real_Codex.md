# Codex tiene Qwen seleccionado; el recorrido completo sigue pendiente

**Referencia del guion, revisada el 30/11/2026.** El último ensayo confirmó una petición Responses mínima con `system.ai.qwen35-122b-a10b`: HTTP 200, respuesta `OK`, 279 tokens de entrada y 45 de salida. Aceptó una definición de herramienta y `parallel_tool_calls=true`. Esto no acredita el ejercicio completo de Codex ni una decisión automática de Smart Routing.

## Configuración que se puede mostrar

- Modelo fijo publicado: `system.ai.qwen35-122b-a10b`; [configuración conservada](../deployment/codex-managed-config.json).
- Recurso administrado: `coding-agent-configs/4b50d874-2e43-43fc-97f4-772badfb1c68`.
- Managed Configuration del workspace y Smart Routing de la cuenta se habilitaron en el ensayo del 29/11. El perfil administrado conserva el modelo fijo y no activa selección automática.
- El último selector `/ai-gateway/codex/v1/models` consultado devolvió `models=[]`. No hay una prueba posterior que confirme una elección del router.
- Codex utiliza Omnigent y un host WSL local; no es un tercer agente Foundry ni una segunda Databricks App.

El ensayo anterior con GPT OSS falló por `parallel_tool_calls`; Qwen sustituyó esa selección. No uses las capturas antiguas de GPT OSS como configuración actual. Las evidencias locales siguen disponibles en `runs/codex_model_selection/` y `runs/codex_managed_retest/`.

## El presupuesto limita el siguiente ensayo

El ledger de la campaña conserva **3,3011846452 USD reservados** en el último estado documentado. Son reservas preventivas, no gasto facturado. No se han enviado inferencias para ordenar la documentación ni para inventariar recursos.

El límite global de la campaña es 5 USD de consumo de modelos contemplado por sus controles; no cubre cómputo de Apps, SQL Warehouse ni auxiliares Azure. Antes de otra ejecución real, vuelve a comprobar presupuesto, tarifas y reservas. No borres ni reinicies el ledger para recuperar margen.

Usa el [guion principal](Paso_a_paso_todas_las_demos.md#9-demo-7-codex-con-qwen-y-preparación-de-smart-routing) para mostrar el modelo fijo, los ejercicios preparados y las limitaciones. La [referencia de Smart Routing](Smart_Routing_Codex.md) detalla los criterios de éxito y los controles de ejecución.

## Operación del host local

Ejecutar desde `databricks-unity-gateway-demo/`:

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
