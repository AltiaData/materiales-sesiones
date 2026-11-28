# Despliegue de Revenue en Databricks Apps

La implementación y sus instrucciones están en [services/revenue-databricks](../../services/revenue-databricks/README.md). El despliegue reproducible se ejecuta con [deploy_revenue_app.py](../../tools/deploy_revenue_app.py), reutilizando la autenticación administrativa existente de Azure CLI para la API del workspace.

El recurso Databricks Apps es una aplicación de `wsmvp`, dentro de la plataforma Databricks. No se representa como una Container App Azure adicional ni como un recurso ARM nuevo dentro del grupo de recursos. El MCP externo de Atención y el portal se despliegan por separado en Azure.

| Valor | Configuración |
|---|---|
| App | `mcp-mallorca-revenue` |
| Workspace | `https://adb-7405608238709314.14.azuredatabricks.net` |
| Endpoint MCP | `https://mcp-mallorca-revenue-7405608238709314.14.azure.databricksapps.com/api/mcp` |
| Service principal de ejecución | `02669df1-b787-4f68-9260-5a0f2ce0f4f8` |
| ID numérico del principal | `143795732221142` |
| Cliente OAuth de la app | `643d90ec-9708-458e-9b21-4b7836f27846` |
| Fuente en workspace | `/Shared/mallorca-unity-gateway-demo/revenue-app` |

Para conceder únicamente acceso a la API a la identidad de la conexión de Gateway:

```powershell
.\.venv\Scripts\python.exe tools/deploy_revenue_app.py --grant-caller <CLIENT_ID_CONEXION_GATEWAY>
```

No conceder ese permiso al principal del portal: la entrada de la demo debe pasar por `mallorca_hospitality.ai.revenue_agent_mcp` en Unity Gateway. La conexión HTTP registrada usa OAuth M2M contra `/oidc/v1/token` del workspace con scope `all-apis`; las autorizaciones efectivas se limitan con `CAN USE` y los permisos de Unity Catalog.

Los outputs de aprovisionamiento, snapshot de código, grants y estado se conservan en `.local/hybrid/revenue/`, excluida de Git. El endpoint no se presenta como validado hasta que la aplicación esté `RUNNING` y las pruebas remotas completen el contrato.
