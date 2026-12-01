# Demo de Unity Gateway: Revenue en Databricks y Atención en Foundry

El [paso a paso de todas las demos](docs/Paso_a_paso_todas_las_demos.md) es el **único guion de presentación**: incluye comandos PowerShell, pantallas que mostrar, resultados esperados, consumo, presupuesto y cierre. Todos los comandos parten de `databricks-unity-gateway-demo/`, dentro del repositorio único [materiales-sesiones](../README.md).

Para saber qué está desplegado y qué retirar, consulta el [inventario y plan de limpieza](docs/Inventario_y_limpieza.md), comprobado mediante consultas de solo lectura el **30/11/2026**.

| Agente | Ejecución actual | Entrada desde el portal |
|---|---|---|
| Revenue | Databricks App `mcp-mallorca-revenue`, workspace `wsmvp` | Unity Gateway → `mallorca_hospitality.ai.revenue_agent_mcp` |
| Atención | Foundry `cog-47pfytwexb54e/mallorca-demo`, agente `atencion`, última versión 3 | Unity Gateway → `mallorca_hospitality.ai.atencion_agent_mcp` → adaptador MCP |

El agente `revenue` que aún existe en Foundry es el despliegue antiguo; no forma parte del portal actual. **Codex CLI con Gemma a través de Unity Gateway está validado**, con diez comprobaciones correctas. **Smart Routing en Omnigent está preparado pero bloqueado**: el router del workspace rechaza los candidatos para Codex. Consulta ambos recorridos en el bloque 7 del guion; no existe todavía una comparación real de ahorro de Smart Routing.

## Presenta las demos con este recorrido

1. Abre el [guion completo](docs/Paso_a_paso_todas_las_demos.md) y sigue su preparación de terminal, autenticación y servicios.
2. Muestra la [arquitectura y sus tres diagramas](docs/arquitectura/README.md): [draw.io editable](docs/arquitectura/Arquitectura_demo_ALTIA.drawio), [arquitectura](docs/arquitectura/Arquitectura_demo_ALTIA_01.png), [identidades](docs/arquitectura/Arquitectura_demo_ALTIA_02.png) y [gobierno](docs/arquitectura/Arquitectura_demo_ALTIA_03.png).
3. Abre el [portal ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/) para Revenue, Atención y las pruebas de gobierno.
4. Usa [Unity Gateway en wsmvp](https://adb-7405608238709314.14.azuredatabricks.net/ml/ai-gateway?o=7405608238709314) para servicios, permisos, consumo y presupuesto. Foundry muestra el runtime de Atención; Omnigent muestra las sesiones de Codex.
5. Termina con el [procedimiento de parada](docs/Parar_y_arrancar_demo.md). Limpiar documentación no detiene cómputo ni elimina recursos.

Los datos son sintéticos; los agentes no modifican precios ni reservas. Las pruebas históricas no garantizan disponibilidad futura. Revisa autenticación y vigencia de credenciales antes de presentar: varios secretos del ensayo vencen el **4/12/2026**.

## Las referencias técnicas respaldan el guion

| Necesidad | Referencia |
|---|---|
| Inventario, agente duplicado y retirada completa | [Inventario y limpieza](docs/Inventario_y_limpieza.md) |
| Endpoints, identidades y aceptación del portal híbrido | [Despliegue verificado](docs/Despliegue_Azure_verificado.md) |
| Carga con reserva de coste y comparación con presupuesto | [Carga controlada](docs/Carga_controlada_Unity_Gateway.md) |
| Preparación de Codex y limitaciones observadas | [Smart Routing con Codex](docs/Smart_Routing_Codex.md) y [estado del ensayo](docs/Ejecucion_real_Codex.md) |
| Instalación y clientes locales, fuera del recorrido web | [Preparación local](docs/LEEME_ejecutar_demos.md) y [guía técnica de despliegue](docs/Guia_despliegue_Databricks_Unity_Gateway.md) |
| Datos hoteleros y publicación de condiciones | [Carga de datos](docs/Anexo_carga_datos_demo_Mallorca.md), [instalador](docs/Anexo_instalador_modelo_hotelero.md) y [MCP externo](docs/Anexo_MCP_externo_Unity_Gateway.md) |
| Detener y restaurar cómputo | [Parada y arranque](docs/Parar_y_arrancar_demo.md) |

Los anexos son documentación de soporte; no son guiones alternativos. Las propuestas, investigaciones y el guion anterior se apartaron del árbol activo con [copia local recuperable](docs/Inventario_y_limpieza.md#5-el-repositorio-conserva-el-código-y-un-único-guion).

## El código y las herramientas se conservan

| Carpeta | Contenido |
|---|---|
| `services/` | Portal, Revenue en Databricks Apps, adaptador de Atención y MCP de condiciones |
| `demo_unity_gateway/` | Lógica de agentes, clientes locales, servidor MCP y pruebas |
| `deployment/` | Infraestructura y configuración de despliegue; incluye el proyecto Foundry compartido |
| `notebooks/` | Instalación, carga, vistas y observación de uso |
| `tools/` | Despliegue, pruebas remotas, gobierno, carga, Codex y parada/arranque |
| `docs/` | Guion vigente, diagramas y referencias técnicas |
| `runs/`, `.local/` | Evidencias y configuración local; los resultados y secretos están excluidos de Git |

No vuelvas a ejecutar el notebook 00 sobre el catálogo preparado para presentar. Los scripts de instalación y los clientes locales se conservan para mantenimiento; sigue el guion para elegir qué ejecutar durante la sesión.

## Se conserva la atribución del material incorporado

La preparación del escenario, integración y documentación corresponde a la demo de **ALTIA**. El notebook 00 incorpora código de **Databricks, Inc.**, de [lakehouse-industry-data-models](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/tree/86ec898750bde396548c19b798237899a7b8cfd6), commit `86ec898750bde396548c19b798237899a7b8cfd6`, modelo Travel & Hospitality v2 MVM. Se conservan la [licencia](demo_unity_gateway/vendor/LICENSE.md) y el [NOTICE](demo_unity_gateway/vendor/NOTICE.md).
