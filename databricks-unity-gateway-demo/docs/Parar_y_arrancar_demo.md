# Detener y restaurar el cómputo de la demo

El lanzador [Control-Demo.ps1](../tools/Control-Demo.ps1) permite consultar, detener y restaurar los recursos de aplicación de la demo. Conserva el estado previo en `.local/power/state.json`, sin secretos. **Crear el script no detiene recursos**: hay que ejecutar `-Accion Detener` para aplicar la parada.

## Comandos desde la carpeta de la demo

Ejecutar desde `C:\repos-altiadata\materiales-sesiones\databricks-unity-gateway-demo`, no desde la raíz común de `materiales-sesiones`. Este procedimiento es una referencia operativa del [guion principal](Paso_a_paso_todas_las_demos.md); para eliminar recursos, consultar el [plan de limpieza](Inventario_y_limpieza.md).

```powershell
# Consultar sin arrancar recursos ni llamar a los agentes
.\tools\Control-Demo.ps1 -Accion Estado

# Mostrar qué cambiaría, sin guardar estado ni aplicar cambios
.\tools\Control-Demo.ps1 -Accion Detener -WhatIf

# Detener los componentes exclusivos de la demo
.\tools\Control-Demo.ps1 -Accion Detener

# Restaurar las revisiones y el estado de cómputo anteriores
.\tools\Control-Demo.ps1 -Accion Arrancar
```

Requiere `.venv`, las dependencias Databricks del repositorio, Azure CLI y la sesión administrativa existente del operador. Reutiliza la configuración local de Databricks y rechaza otro workspace. No inicia un login automáticamente ni cambia la suscripción predeterminada: cada operación Azure especifica la suscripción de la demo. Puede indicarse otro Python con `-PythonExecutable`.

## Qué se detiene y qué se conserva

| Recurso | Detener | Arrancar |
|---|---|---|
| Portal `mallorca-demo-portal` | Desactiva su revisión activa; el portal queda indisponible. | Reactiva la revisión guardada, al final del arranque. |
| Adaptador `atencion-agent-mcp` | Desactiva su revisión activa. | Reactiva la misma revisión. |
| MCP `booking-mcp` | Desactiva su revisión activa, incluida su réplica mínima de 1. | Reactiva la revisión y conserva su mínimo original de 1. |
| Revenue `mcp-mallorca-revenue` | Detiene el cómputo de Databricks Apps. | Lo inicia si estaba activo antes de la parada. |
| SQL Warehouse `201bbfe6ad473483` | Solo si se indicó `-IncluirWarehouse`. | Recupera su estado previo; si ya estaba detenido, permanece detenido. |

La parada empieza por el portal y termina en las dependencias; el arranque sigue el orden inverso. Se conservan imágenes, versiones, secretos, identidad, permisos, datos, endpoints y configuración de escalado. No se cambia `minReplicas`: **desactivar revisiones impide que el tráfico las vuelva a activar**, mientras que un mínimo de cero por sí solo permite el arranque por tráfico. Las operaciones de revisión están documentadas por [Azure Container Apps](https://learn.microsoft.com/azure/container-apps/revisions-manage).

Las lecturas de estado no llaman a endpoints de salud, agentes, modelos ni SQL. La comprobación final verifica revisiones activas y estados de cómputo; no sustituye una prueba funcional de la demo. Una Container App activa con mínimo cero puede necesitar arranque en frío en la primera petición.

**Esperar a que terminen las consultas antes de detener.** La parada puede interrumpir solicitudes en curso. El adaptador solicita la parada de cada sesión Foundry al terminar; si se interrumpe antes, una sesión podría conservar cómputo hasta su timeout. Este script no enumera ni detiene sesiones Foundry ni deshabilita sus endpoints: no promete una suspensión completa de todo consumo. [Gestión de sesiones Foundry](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/manage-hosted-sessions).

## Incluir el warehouse requiere seleccionar expresamente ese recurso compartido

El `Serverless Starter Warehouse` puede atender otras cargas. Por defecto no se modifica. Si está libre y se quiere incluir:

```powershell
.\tools\Control-Demo.ps1 -Accion Detener -IncluirWarehouse -WhatIf
.\tools\Control-Demo.ps1 -Accion Detener -IncluirWarehouse

# El alcance se recupera del archivo: no repetir -IncluirWarehouse al arrancar
.\tools\Control-Demo.ps1 -Accion Arrancar -WhatIf
.\tools\Control-Demo.ps1 -Accion Arrancar
```

La selección se guarda al iniciar el ciclo. No puede ampliarse en una repetición de `Detener`; primero restaurar el ciclo y comenzar otro. Si el warehouse estaba detenido antes de la parada, el script no lo inicia innecesariamente. Las consultas o tareas ajenas pueden volver a iniciarlo: detenerlo no deshabilita sus consumidores.

## Recuperación después de un error

- El archivo de estado se escribe de forma atómica **antes del primer cambio**. Conservar `.local/power/state.json` hasta completar el arranque; está excluido de Git.
- Repetir `Detener` conserva el estado original. Si una operación falla a mitad, repetir la misma acción continúa con los cambios pendientes. También puede ejecutarse `Arrancar` después de una parada parcial para restaurar lo anterior.
- Un arranque parcial se termina repitiendo `Arrancar`. No se permite iniciar otro ciclo de parada sobre un arranque incompleto.
- El script no reactiva revisiones históricas que ya estaban inactivas. Rechaza modo de revisiones múltiple, otro workspace, otro ámbito guardado o cambios de revisión posteriores a la captura. No desplegar nuevas versiones entre parada y arranque; si ocurrió, revisar manualmente el despliegue y el snapshot antes de recuperarlo.
- `.local/power/state.lock` evita dos operaciones simultáneas. Si se cerró la terminal abruptamente y quedó el archivo, comprobar que el proceso cuyo PID contiene ha terminado antes de retirar **solo el lock**. No borrar el estado para resolver un bloqueo.
- El resultado devuelve código distinto de cero ante fallo o estado final no confirmado. El snapshot mantiene la fase pendiente; no se anuncia éxito por haber enviado únicamente la solicitud.

`Arrancar` restaura el estado anterior; no es una orden genérica para encender cualquier recurso parado manualmente. Después de completar un ciclo, otra ejecución de `Arrancar` no vuelve a encender componentes que alguien haya detenido posteriormente.

## Alcance económico y validación

Una Databricks App detenida deja de facturar su cómputo y conserva su configuración. [Estados de Apps](https://learn.microsoft.com/en-us/azure/databricks/dev-tools/databricks-apps/key-concepts#app-status). Permanecen los recursos compartidos de `rg-databricks`, Unity Catalog y Gateway, Foundry, ACR, almacenamiento, Key Vault y observabilidad; algunos pueden seguir generando cargos. No se elimina ningún recurso.

Se superaron **16 pruebas automatizadas** del controlador: orden de parada/arranque, restauración exacta, repetición, simulación sin escrituras, warehouse opcional, parada y arranque parciales, cambios no aplicados, bloqueo concurrente y rechazo de cambios de despliegue. El ensayo remoto de `Detener -WhatIf` consulta la infraestructura real y no cambia su estado. Posteriormente se realizaron operaciones reales de parada y arranque: el arranque comprobado el 30/11 a las 18:13 CET se conserva en `.local/power/start-20261130.json`. Consultar `Estado` para conocer la situación actual; no se ejecutó otro ciclo para reorganizar la documentación.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tools/tests -p test_demo_power.py
```
