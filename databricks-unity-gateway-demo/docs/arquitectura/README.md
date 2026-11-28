# Arquitectura híbrida editable de la demo · ALTIA

Abrir [Arquitectura_demo_ALTIA.drawio](Arquitectura_demo_ALTIA.drawio) en draw.io / diagrams.net mediante **Archivo → Abrir desde → Dispositivo**. Incluye tres pestañas en formato 16:9:

1. **Arquitectura híbrida y Gateway:** el portal consume `revenue_agent_mcp` y `atencion_agent_mcp` mediante Unity Gateway. Revenue se ejecuta en Databricks Apps; Atención permanece en Microsoft Foundry detrás de un adaptador MCP en Azure Container Apps. Los modelos y el MCP de condiciones siguen consumiéndose mediante Gateway.
2. **Identidades y servicios gobernados:** permisos del portal, credencial OAuth de la conexión a Revenue, identidad nativa de Databricks Apps, identidad del adaptador, identidad de Atención y principal del backend de condiciones.
3. **Portal, gobierno y prueba de denegación:** recorrido obligatorio por Gateway y secuencia de autorización, retirada de `EXECUTE`, denegación y restauración de permisos.

Vistas previas: [arquitectura híbrida](Arquitectura_demo_ALTIA_01.png), [identidades y permisos](Arquitectura_demo_ALTIA_02.png) y [gobierno y denegación](Arquitectura_demo_ALTIA_03.png). Son imágenes de consulta; el `.drawio` conserva textos, contenedores, iconos y conectores editables. Los componentes de cada contenedor mantienen su jerarquía para moverlos juntos.

**Estado: arquitectura híbrida publicada y verificada.** La aceptación remota del portal ha superado 14/14 comprobaciones y los ensayos de Revenue y Atención han validado retirada de `EXECUTE`, denegación, restauración y ejecución positiva. El permiso Consumer del portal sobre Foundry se ha retirado. Consultar el [despliegue verificado](../Despliegue_Azure_verificado.md) para las evidencias y el alcance exacto de cada ensayo. El acceso del usuario permanece en el [portal ALTIA](https://mallorca-demo-portal.proudfield-77324eef.westeurope.azurecontainerapps.io/).

El contorno `rg-databricks` representa el grupo administrativo de los recursos de aplicación junto al workspace, no una VNet ni un perímetro privado. Databricks Apps y Unity Gateway son capacidades administradas de la plataforma y se muestran dentro del workspace; el gráfico no afirma que cada componente lógico sea un recurso ARM independiente. Entra ID pertenece al tenant.

Los dos agentes se integran con el portal como **herramientas MCP**: `ejecutar_revenue` y `consultar_atencion`. El servidor MCP de Revenue forma parte de la aplicación desplegada en Databricks; el de Atención adapta el protocolo MCP a Invocations de Foundry. No se representa un Agent Service beta como endpoint nativo de ejecución. La documentación de [Agent Services](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/agent-services#limitations) distingue registro y permisos de invocación en runtime; la integración usa [servicios MCP](https://learn.microsoft.com/en-us/azure/databricks/ai-gateway/register-mcp-service).

El portal usa `sp_mallorca_portal_gateway` con acceso a los dos servicios MCP. La conexión Gateway → Revenue usa `sp_mallorca_gateway_revenue`, una credencial separada con `CAN USE` de la app. El adaptador de Atención usa su identidad administrada para llamar a Foundry; el portal ya no tiene esa asignación. Cada runtime mantiene sus permisos propios para datos, modelos y herramientas. Las pruebas de revocación de ambos agentes muestran que Gateway rechaza el acceso al servicio existente antes de poder invocar su herramienta. El error observado es MCP `-32007` dentro de HTTP200; la API del portal lo transforma en HTTP403 / `GATEWAY_ACCESS_DENIED` y conserva el código MCP. No se atribuye HTTP403 nativo al Gateway.

Las flechas continuas azules destacan las invocaciones desde el portal a los agentes. Las conexiones secundarias muestran consumo de SQL, modelos y condiciones; las respuestas regresan por el mismo recorrido. La inferencia se mantiene en Databricks y su ubicación no determina el punto de gobierno. Las consultas SQL tienen sus propios permisos y no se dibujan como inferencia por Gateway.

Atención solicita la parada de su sesión de Foundry al terminar. La limpieza es de mejor esfuerzo ante errores de red o timeouts y debe comprobarse en `session_cleanup`. Revenue responde desde Databricks Apps; no se le atribuye el ciclo de sesión de Foundry. Los datos son ficticios, los borradores requieren revisión humana y los agentes no modifican reservas ni precios.


## Endpoints de los runtimes

El portal consume los servicios de Gateway. Estas direcciones identifican los destinos de sus conexiones y no son rutas alternativas de la interfaz:

| Destino | Endpoint autenticado |
|---|---|
| Revenue en Databricks Apps | `https://mcp-mallorca-revenue-7405608238709314.14.azure.databricksapps.com/api/mcp` |
| Adaptador de Atención | `https://atencion-agent-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp` |
| MCP de condiciones | `https://booking-mcp.proudfield-77324eef.westeurope.azurecontainerapps.io/mcp` |
| Gateway → Revenue | `https://adb-7405608238709314.14.azuredatabricks.net/ai-gateway/mcp-services/mallorca_hospitality.ai.revenue_agent_mcp` |
| Gateway → Atención | `https://adb-7405608238709314.14.azuredatabricks.net/ai-gateway/mcp-services/mallorca_hospitality.ai.atencion_agent_mcp` |

El antiguo agente Revenue de Foundry se conserva como legado fuera del recorrido activo y no se representa como agente de esta demo híbrida.

## Identidad ALTIA e iconos de producto

- Colores: azul `#184BFF`, verde `#00FF94`, azul oscuro `#132153`, azul secundario `#1D3EB6` y verde claro `#C0FFE4`. Cabecera y logotipo blanco original basados en la referencia ALTIA 2025.
- Fuentes declaradas: `ALTIA Eddi Medium` y `ALTIA Eddi Light`, con alternativa Arial. Eddi no está instalada en el entorno de renderizado; los PNG usan Arial. No se redistribuyen fuentes corporativas.
- SVG originales de **Azure 2 de draw.io**: Azure Databricks, Microsoft Foundry, Foundry Agent Service, Container App Environments, Managed Identities, Resource Groups, Browser y Microsoft Entra ID (activo histórico `Azure_Active_Directory.svg`). La app y las capacidades de Databricks utilizan el icono oficial de Azure Databricks con etiquetas explícitas; no se inventa un icono de Databricks Apps.
- Los SVG están incrustados íntegros, conservando colores oficiales y sin descargas al abrir el editable. Su origen consta en cada icono y en [iconos-fuentes.json](iconos-fuentes.json). El logotipo ALTIA y los iconos conservan sus derechos de origen.

Fuentes de iconos: [biblioteca Azure 2 de draw.io](https://github.com/jgraph/drawio/blob/dev/src/main/webapp/js/diagramly/sidebar/Sidebar-Azure2.js), [activos SVG](https://github.com/jgraph/drawio/tree/dev/src/main/webapp/img/lib/azure2) y [uso de iconos Azure](https://learn.microsoft.com/en-us/azure/architecture/icons/).

Revisión: las tres páginas se renderizan con el visor de diagrams.net y se inspeccionan visualmente. Se comprueban estructura XML, conectores e integridad de los SVG. No se incluyen secretos, tokens ni valores de credenciales. La documentación operativa conserva las URLs completas de los destinos y los resultados de aceptación.
