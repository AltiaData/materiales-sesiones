# Conectividad y permisos

## Separar cuentas y consumidores

El fichero `.env` en la raíz del repositorio configura todos los adaptadores y scripts. Se inicializa desde `.env.example`; no se leen ficheros por proveedor ni variables del proceso como sustitución de sus valores. Power BI Desktop/Service y Fabric Apps tienen además sus propias conexiones e identidades. Cargar un `.env` en Python no inicia sesión en Power BI, no comparte tokens con la app y no registra una conexión de Fabric automáticamente.

| Componente | Autenticación | Permiso mínimo operativo |
|---|---|---|
| Exportador Snowflake | Perfil, SSO, MFA interactivo, token o clave privada | USAGE en warehouse/base/esquema y SELECT sobre LCR |
| Power BI Desktop | Conector Snowflake oficial | Lectura del origen con la identidad configurada |
| Modelo publicado | Credenciales/conexión de Service | Actualización del origen autorizada; validar en el workspace |
| Réplica Fabric | Entra vía CLI, navegador o aplicación | Conexión SQL, lectura y CREATE TABLE/INSERT en el Warehouse de demo |
| Réplica Databricks | OAuth usuario, PAT u OAuth M2M | USE CATALOG/SCHEMA, uso del SQL warehouse y CREATE TABLE/SELECT/MODIFY sobre la tabla de demo |
| Fabric App | SSO del scaffold, conector delegado | Acceso a la app y Read/Build del modelo; API Execute Queries habilitada |
| Escenarios | Políticas Rayfin de la entidad | create/read del propietario autenticado |

Los permisos exactos deben concederse según las políticas de tus cuentas. No se emiten GRANT automáticamente ni se cambia configuración de tenant.

## Snowflake

La configuración de ejemplo tiene los nombres no secretos que aparecen en el código revisado. El identificador de cuenta, usuario y servidor quedan vacíos a propósito. No se ha copiado `connection.local.json`, passwords, tokens, perfiles de navegador ni claves del repositorio anterior.

Para una sesión nativa interactiva:

```powershell
.\.venv\Scripts\python.exe demo.py doctor --provider snowflake --connect --login
.\.venv\Scripts\python.exe demo.py extract --login --horizon 30 --output data/snapshots/webinar
```

Con perfil nombrado, omite `--login`; el perfil tiene prioridad para la conexión. SSO `externalbrowser` solo funciona si está configurado en esa cuenta. Para clave privada, usa `SNOWFLAKE_AUTHENTICATOR=SNOWFLAKE_JWT` y la ruta de una clave cifrada fuera del repositorio.

`SNOWFLAKE_SERVER` es el hostname completo usado por Power Query. No se deriva de un account identifier. Los identificadores SQL de este kit solo admiten letras, números y `_` y deben empezar por letra o `_`; usar un esquema de demo compatible.

## Fabric

Configura un **Warehouse**, no el SQL analytics endpoint de un Lakehouse: el kit usa T-SQL para crear e insertar en una tabla. El dato de escenarios se guarda en el servicio Data de la Fabric App; no se modifica el esquema de ese servicio mediante pyodbc.

La autenticación obtiene un token con audiencia SQL `https://database.windows.net/.default`. Los tokens de Fabric REST o Power BI REST no son intercambiables. El código no desactiva TLS ni confía ciegamente en certificados.

```powershell
az login --tenant <tenant-id>
.\.venv\Scripts\python.exe demo.py doctor --provider fabric --connect
```

Fabric Apps está en preview y requiere disponibilidad regional, capacidad, habilitación del workload y permisos. Las instrucciones oficiales presentan diferencias entre plantillas y versiones; por eso se conserva el scaffold real y sus rutas en vez de generar a mano una aplicación supuestamente compatible.

## Databricks

Utiliza un SQL warehouse y su HTTP path. `DATABRICKS_SERVER_HOSTNAME` no debe incluir protocolo. El modo OAuth abre el flujo interactivo cuando conectas; PAT y M2M se configuran únicamente en el `.env` raíz.

La carga hace un único INSERT parametrizado de hasta 150 filas sobre una tabla Delta. No exige Spark local ni DBFS. El catálogo y esquema tienen que existir.

## Errores

El CLI devuelve 2 para configuración/datos y 3 para errores de drivers. Evita imprimir el texto íntegro del driver porque puede contener SQL o parámetros sensibles. Revisa los logs controlados del proveedor y la clase de error; `doctor` solo prueba conectividad, no todos los permisos.
