# Ensayo completo

## Preparación fuera del directo

- [ ] Configuración local de los tres proveedores, sin secretos en Git.
- [ ] Snowflake read-only: rol, warehouse y tabla visibles.
- [ ] Snapshot único exportado y validado.
- [ ] Réplicas Fabric/Databricks verificadas fila a fila.
- [ ] Parámetros y métricas esperadas generados para Power BI.
- [ ] Plugin oficial instalado; skills y MCP visibles.
- [ ] PBIP creado y visualmente revisado; DAX contrastado.
- [ ] Modelo publicado y actualizado desde Snowflake; ID anotado.
- [ ] Fabric App scaffold creado, feature integrada y build correcto.
- [ ] Políticas de entidad probadas con dos usuarios.
- [ ] Escenario guardado, recargado y contrastado con su registro.
- [ ] Dependencias fijadas al estado del ensayo.
- [ ] Grabación real y capturas de respaldo con ejecución identificada.

## Reinicio entre ensayos

Crear otra carpeta de snapshot si cambia el origen. No sobrescribir el manifiesto anterior ni recalcular Snowflake en mitad de las demos. Para repetir la autoría de Power BI, trabajar sobre una copia/branch del PBIP ensayado.

Los escenarios son inmutables. Para un ensayo nuevo, usar títulos identificables y un UUID nuevo; no se incluye una limpieza automática. Si se necesita borrar, limitarla a los registros de ensayo y revisarla aparte.

## Evidencias

Guardar en `artifacts/`: conciliación, métricas DAX, versiones de dependencias, IDs de workspace/modelo/app, y comprobaciones de permisos. No incluir tokens, contraseñas ni respuestas de autenticación. Un Query ID o un HTTP 200 aislados no prueban corrección numérica.
