# Fuentes y decisiones de implementación

Documentación consultada el 21/11/2026. No supone verificación de despliegues en tus cuentas. Las APIs preview se deben comprobar contra la versión del scaffold generado.

| Tema | Fuente primaria |
|---|---|
| Bundle oficial Power BI | https://github.com/microsoft/skills-for-fabric |
| Skills, MCP y flujo Power BI | https://learn.microsoft.com/en-us/power-bi/developer/agentic/power-bi-agentic-overview |
| Autoría de informes | https://learn.microsoft.com/en-us/power-bi/developer/agentic/power-bi-planner-fabric-skill-overview |
| Conector Snowflake Power Query | https://learn.microsoft.com/en-us/power-query/connectors/snowflake |
| Snowflake Python y autenticación | https://docs.snowflake.com/en/developer-guide/python-connector/python-connector-connect |
| Conectividad Warehouse | https://learn.microsoft.com/en-us/fabric/data-warehouse/how-to-connect |
| Entra en Warehouse | https://learn.microsoft.com/en-us/fabric/data-warehouse/entra-id-authentication |
| Databricks SQL Python | https://docs.databricks.com/aws/en/dev-tools/python-sql-connector |
| Parámetros SQL Databricks | https://github.com/databricks/databricks-sql-python/blob/main/docs/parameters.md |
| Fabric Apps | https://learn.microsoft.com/en-us/fabric/apps/overview |
| Scaffold oficial | https://learn.microsoft.com/en-us/fabric/apps/create-app |
| Plantilla dataapp y modelo semántico | https://learn.microsoft.com/en-us/fabric/apps/data-apps-template |
| Entidades | https://learn.microsoft.com/en-us/fabric/apps/data-models |
| CRUD y paginación | https://learn.microsoft.com/en-us/fabric/apps/read-write-data-graphql |
| Políticas de datos | https://learn.microsoft.com/en-us/fabric/apps/data-permissions |
| Fabric SSO | https://learn.microsoft.com/en-us/fabric/apps/fabric-authentication |
| Despliegue | https://learn.microsoft.com/en-us/fabric/apps/deploy-app |
| Scaffold usado el 22/11/2026 | https://github.com/microsoft/fabric-apps-analytic-templates |

La integración del 22/11/2026 utilizó además las instrucciones oficiales incluidas en el scaffold `dataapp`: `apps/fabric/generated/liquidity-app/AGENTS.md` y sus skills de descubrimiento, DAX, consultas, visuales, interacción y diseño. La API efectiva se contrastó con los tipos públicos instalados de Rayfin 2.0.0; las pruebas y despliegue observados se registran en `VALIDACION.md`.

Las decisiones específicas del kit son propias: snapshot de hasta 150 días, factores uniformes, escenarios inmutables y separación de escritura. No son funcionalidades financieras que se atribuyan a los fabricantes.

Para las características propietarias, documentación y repositorio del fabricante confirman la implementación; no se presentan como dos certificaciones independientes. Los tipos y limitaciones de la fuente se contrastaron entre `scripts/setup.sql`, consultas y código local de cálculo.
