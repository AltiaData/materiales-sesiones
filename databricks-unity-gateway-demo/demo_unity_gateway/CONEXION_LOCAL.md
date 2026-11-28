# Conexión local de Mallorca preparada

**Verificado el 23/11/2026:** autenticación de usuario en el workspace y consulta `SELECT 1` correctas, tanto mediante Statement Execution API como mediante el conector SQL usado por el backend MCP.

**Traslado verificado el 26/11/2026:** código en `C:\repos-garage\databricks-unity-gateway-demo`, 101 pruebas locales superadas, recorrido offline correcto y cuatro notebooks validados. El entorno externo se reparó para usar la instalación estable de Python 3.12.6 del equipo. La configuración local sigue cargando el origen indicado más abajo. Estas comprobaciones no realizaron llamadas a Databricks ni actualizan el estado remoto observado el día 23.

## Ejecutar desde la raíz del repositorio

En el equipo donde se verificó la conexión, el entorno Python está instalado en `%LOCALAPPDATA%\ALTIA\MallorcaUnityGateway\.venv`. En otro equipo, prepararlo siguiendo el [LEEME de las demos](../docs/LEEME_ejecutar_demos.md). El lanzador utiliza esa ruta sin activar el entorno. Ejecutar desde la raíz del repositorio; sustituir la primera ruta si se clonó en otra ubicación:

~~~powershell
Set-Location -LiteralPath 'C:\repos-garage\databricks-unity-gateway-demo'
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Comprobar
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Pruebas
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Offline
~~~

Una vez desplegados los recursos del evento:

~~~powershell
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Revenue
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Herramienta -Reserva 900020001
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Atencion -Reserva 900020001 -Peticion 'Quiero retrasar dos días mi llegada.'
~~~

El modo `Mcp` inicia el backend y requiere además la configuración del alojamiento externo. El modo `Limites` exige dos identidades M2M distintas; se detiene si está activo el usuario compartido.

## Qué se ha reutilizado

En la configuración local del ensayo, `demo_unity_gateway/.env` referencia `C:\Repos\altia-analytics-demos\.env` mediante `MALLORCA_SOURCE_ENV`. Ambos archivos son externos al contenido versionado: en otro equipo hay que configurar esa ruta o las variables de cada rol a partir de [.env.example](.env.example). [auth_runtime.py](auth_runtime.py) reutiliza únicamente el host y el HTTP path del warehouse; no cambia el archivo de origen ni importa las claves de Snowflake, Fabric u otros servicios. El catálogo de origen no se reutiliza: se mantiene `mallorca_hospitality` para los datos del evento.

El archivo de origen tenía autenticación `oauth` y los campos de PAT, client ID y client secret de Databricks vacíos. Se configuró `MALLORCA_AUTH_MODE=azure-cli-user`, aprovechando la sesión Azure CLI existente y el tenant del workspace. El archivo local no contiene secretos ni tokens.

La implementación usa [AzureCliCredential](https://learn.microsoft.com/en-us/python/api/azure-identity/azure.identity.azureclicredential?view=azure-python), con caché de tokens solo en memoria y renovación antes de caducar. Evita un problema de codificación observado en el proveedor Azure CLI de Databricks SDK 0.136.0 al leer nombres con tildes en Windows. No se han modificado la CLI ni sus cachés.

Si caduca la sesión o cambia el equipo, iniciar sesión con la cuenta autorizada y el tenant configurado en `MALLORCA_AZURE_TENANT_ID`, sustituyendo el marcador siguiente por ese ID:

~~~powershell
az login --tenant '<TENANT_ID_DEL_WORKSPACE>'
.\demo_unity_gateway\Ejecutar-demo.ps1 -Accion Comprobar
~~~

Las variables del proceso tienen prioridad sobre `.env`; los valores explícitos por rol tienen prioridad sobre el mapeo del origen.

## Qué falta para ejecutar el recorrido completo

La comprobación real del 23/11/2026 devolvió los resultados siguientes. Su evidencia histórica se conserva solo en el equipo local, en `demo_unity_gateway/evidencias/conexion_2026-11-23.json`; está ignorada por Git y no se distribuye al clonar:

| Componente | Resultado |
|---|---|
| Autenticación del workspace | Correcta con usuario. |
| SQL del warehouse | Consulta constante correcta. |
| Catálogo `mallorca_hospitality` | No existe: `CATALOG_DOES_NOT_EXIST`. |
| Vistas de las demos | No disponibles porque falta el catálogo. |
| `revenue_llm`, `atencion_llm`, `condiciones_mcp` | Las APIs devolvieron 404 / `NOT_FOUND`. |

No se han instalado las tablas ni creado los servicios durante esta configuración de conexión. Seguir el [LEEME de las demos](../docs/LEEME_ejecutar_demos.md): precrear el catálogo según la guía, importar y ejecutar los notebooks 00–02 desde `notebooks/`, crear los dos servicios de modelo y publicar/registrar el MCP. Después repetir `Comprobar`; que los recursos aparezcan no sustituye validar sus respuestas.

**El usuario compartido permite preparar y probar la funcionalidad, pero no demuestra separación entre agentes.** Para ese tramo de la sesión, configurar los tres service principals, sus permisos y secretos por separado y cambiar `MALLORCA_AUTH_MODE=oauth-m2m`. No se inventaron IDs ni se copiaron las mismas credenciales a tres agentes.

Las comprobaciones realizadas leen metadatos y ejecutan una consulta constante. No han consultado datos de negocio del catálogo de origen ni cambiado permisos, presupuestos o límites.
