# ALTIA · Demostraciones de analítica corporativa

Demo integrada en el repositorio [materiales-sesiones](../README.md) para preparar y ensayar tres recorridos de construcción con IA. Ejecuta los comandos de esta guía desde `altia-analytics-demos/`:

1. **Crear un informe Power BI con las skills oficiales de Microsoft**, conectado a los datos ya publicados en Snowflake.
2. **Crear una Fabric App** que consulte ese mismo modelo semántico y permita guardar escenarios de sensibilidad en Fabric.
3. **Definir una Semantic View de Fabric** sobre la lakehouse de liquidez: ocho datasets, nueve relaciones y catorce medidas en YAML, con guion de publicación y aceptación. [Demo adicional](demos/03-vista-semantica-fabric.md).

El conjunto común se obtiene de `LIQUIDITY_RISK_DB.PRESENTATION.LCR`, del proyecto `C:\Repos\sfguide-liquidity-risk-agent`. Fabric Warehouse y Databricks reciben una copia de una ejecución concreta. La conciliación comprueba todas las filas y decimales, no solo el número de registros.

## Estado de esta entrega

| Parte | Estado |
|---|---|
| CLI Python, configuración `.env`, extracción, carga y conciliación | Implementados; probados localmente con dobles de conectores |
| Contrato, Power Query, medidas DAX, briefs y prompts Power BI | Implementados en el proyecto Power BI generado |
| Fabric App | Integrada en el scaffold oficial y desplegada; consulta, cálculo, guardado, reintento y recuperación tras recarga comprobados en el navegador |
| Modelo/informe PBIP real | Publicado en `ws-mvp-trial`; actualización Snowflake correcta, 16 comprobaciones DAX en Desktop y 16 en el servicio. Ambas páginas revisadas en Desktop; detalle en `docs/VALIDACION.md` |
| Scaffold Rayfin y permisos de la app | Rayfin 2.0.0 compilado y desplegado, SSO y Data activos; política create/read por propietario. Falta contraste autenticado con un segundo usuario |
| Datos reales de la instalación Snowflake | Extraídas 30 filas del timestamp NTZ `2026-11-09T08:11:32.130000000`; snapshot validado sin alterar valores |
| Fabric y Databricks | Tablas de demo creadas y cargadas con 30 filas cada una; conciliación exacta e idempotencia verificadas el 22/11/2026 |

Las pruebas locales no demuestran conectividad real, compilación del SDK Rayfin ni permisos del tenant. Las comprobaciones autenticadas de extracción y carga se documentan por separado en `docs/VALIDACION.md`. Los datos de `tests/` son fixtures de prueba explícitos y nunca se cargan como sustitución de Snowflake.

## Arquitectura

```mermaid
flowchart TD
  SF["Snowflake · PRESENTATION.LCR"] --> SNAP["Snapshot fijado · timestamp y SHA-256"]
  SNAP --> FW["Fabric Warehouse · réplica"]
  SNAP --> DB["Databricks SQL · réplica Delta"]
  SF --> PBI["Modelo Power BI · ejecución fijada"]
  PBI --> REPORT["Informe creado con skills oficiales"]
  PBI --> APP["Fabric App · conector delegado"]
  APP --> STATE["Datos de la app · escenarios por usuario"]
```

El modelo Power BI consulta **Snowflake directamente**. Se propone Import para un ensayo estable, con timestamp fijo. La app consulta ese modelo alojado en Fabric mediante el conector oficial; por tanto reutiliza los datos procedentes de Snowflake sin introducir sus credenciales en el navegador. La réplica en Fabric Warehouse permite demostrar igualdad de datos entre motores, pero no sustituye el origen de este informe. Databricks queda preparado para una tercera experiencia posterior.

## 1. Preparar el entorno

Python 3.11+ y Node.js 20+ compatibles con las herramientas oficiales. En este equipo se probaron Python 3.12 y Node 24. Para Fabric SQL se necesita además ODBC Driver 18. Los recursos cloud deben existir antes de sincronizar: no se crean capacidades, warehouses, catálogos ni esquemas.

```powershell
Set-Location C:\repos-altiadata\materiales-sesiones\altia-analytics-demos
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[all]'
.\scripts\Initialize-Environment.ps1 -WhatIf
.\scripts\Initialize-Environment.ps1
```

Configura únicamente `.env` en la raíz del repositorio; `.env.example` contiene la plantilla completa de los tres proveedores. Para instalar solo un conector: `pip install -e '.[snowflake]'`, `'.[fabric]'` o `'.[databricks]'`.

El CLI y los scripts leen solo el `.env` raíz, también al ejecutarlos desde otra carpeta. No se cargan ficheros por proveedor ni se sobrescribe esta configuración con variables del proceso. El CLI admite `--root` para seleccionar explícitamente otra raíz de repositorio; se ha retirado `--env` y el parámetro PowerShell `-Environment`. El lector admite `CLAVE=valor` y comillas; no expande variables ni ejecuta comandos. Nunca se imprimen valores de configuración. Los ficheros reales, snapshots, claves privadas y artefactos generados están excluidos de Git.

Las dependencias cloud tienen rangos compatibles, no un lock ensayado. Después de instalar y comprobar tu entorno, registra las versiones con `pip freeze` y conserva el lock del scaffold oficial antes del webinar. No actualizar dependencias entre ensayo y presentación.

## 2. Comprobar conexiones

```powershell
.\.venv\Scripts\python.exe demo.py doctor --provider snowflake
.\.venv\Scripts\python.exe demo.py doctor --provider snowflake --connect
.\.venv\Scripts\python.exe demo.py doctor --provider fabric --connect
.\.venv\Scripts\python.exe demo.py doctor --provider databricks --connect
```

`doctor` sin `--connect` solo inventaría configuración y dependencias; no acredita conexión ni lectura de la tabla. Con `--connect` ejecuta `SELECT 1`. La extracción/conciliación comprueba el acceso a los datos.

Snowflake admite perfil nombrado, SSO, contraseña/MFA interactivos con `--login`, token o clave privada configurada. Un perfil nombrado decide rol/warehouse/autenticación de la sesión. `SNOWFLAKE_ROLE` y `SNOWFLAKE_WAREHOUSE` siguen siendo necesarios para generar parámetros de Power BI y deben corresponder al acceso previsto.

Fabric usa token Entra para SQL: `cli` tras `az login --tenant <tenant>`, `interactive` o `service_principal`. Databricks usa OAuth interactivo, PAT o OAuth M2M. Véase [conectividad](docs/01-conectividad.md).

## 3. Fijar la ejecución y compartir los datos

```powershell
.\.venv\Scripts\python.exe demo.py extract --horizon 30 --output data/snapshots/webinar
# Para autenticación Snowflake nativa con MFA, añadir --login.
.\.venv\Scripts\python.exe demo.py validate --snapshot data/snapshots/webinar

# Revisar el plan y después cargar en el Warehouse de demo.
.\.venv\Scripts\python.exe demo.py sync --snapshot data/snapshots/webinar --target fabric
.\.venv\Scripts\python.exe demo.py sync --snapshot data/snapshots/webinar --target fabric --apply
.\.venv\Scripts\python.exe demo.py sync --snapshot data/snapshots/webinar --target databricks --apply

.\.venv\Scripts\python.exe demo.py verify --snapshot data/snapshots/webinar
```

La extracción resuelve la última ejecución dentro de una sola consulta. Después todas las demos utilizan el timestamp registrado. También admite `extract --timestamp '2026-11-01T12:34:56.123456789'` con un timestamp **real** de tu cuenta. No uses ese ejemplo como si fuera una ejecución existente.

`sync` sin `--apply` no conecta ni escribe. Con `--apply` crea solo la tabla dedicada si falta e inserta el snapshot. Una ejecución ya presente se compara y se omite si coincide; si está incompleta o ha cambiado, se detiene sin borrarla. Una sola persona debe ejecutar cada carga: no hay exclusión distribuida entre dos procesos y las claves de Warehouse no se consideran una garantía de unicidad. La verificación detecta duplicados.

El origen Snowflake es de **solo lectura**. No se ejecuta `setup.sql`, no se recalculan notebooks y no se mezclan escenarios de `WHAT_IF_LCR` con la base. El alcance del conjunto común es la proyección base usada en las dos demos, no la copia completa de las tablas RAW.

## 4. Crear el informe Power BI

```powershell
.\.venv\Scripts\python.exe demo.py powerbi-config --snapshot data/snapshots/webinar
.\scripts\Install-OfficialPowerBISkills.ps1             # muestra el plan
.\scripts\Install-OfficialPowerBISkills.ps1 -Install    # instala el plugin oficial
```

El proyecto creado está en [LiquidityDemo.pbip](powerbi/output/LiquidityDemo/LiquidityDemo.pbip), con dos páginas y ocho medidas. Se ha generado con las herramientas oficiales de Microsoft instaladas aisladamente en `.venv/tools`. La validación PBIR tiene cero errores y una advertencia por un esquema remoto no disponible; ambas páginas se revisaron visualmente en Desktop. Consulta [el estado de validación](docs/VALIDACION.md). El PBIP no lleva contraseñas ni claves privadas.

Para reproducir la creación, utiliza [el recorrido de Power BI](demos/01-powerbi-con-skills.md), el brief, la consulta `artifacts/powerbi/Forecast.configured.pq`, las medidas y los resultados de aceptación calculados desde la extracción. La conexión de Desktop requiere seleccionar KeyPair con el usuario de Snowflake y la clave local; la sesión del conector Python no se comparte con Desktop.

El [informe publicado LiquidityDemo](https://app.powerbi.com/groups/941649cd-f9e1-42a0-ad93-a710affe5c8b/reports/1e5df2fa-cbb4-461b-a6e4-07c98df56cc0) está en `ws-mvp-trial`. `FABRIC_SEMANTIC_MODEL_ID` y `FABRIC_REPORT_ID` están registrados en el `.env` raíz. La conexión KeyPair del servicio y una actualización completa se comprobaron el 22/11/2026; las 30 filas coinciden con el snapshot. Para presentar, abre ese enlace con una cuenta que tenga acceso al workspace o abre el PBIP local. Las credenciales de Desktop y del servicio se configuran por separado de las del CLI Python.

## 5. Crear la Fabric App

```powershell
.\scripts\Initialize-FabricApp.ps1 -Python .\.venv\Scripts\python.exe
.\scripts\Initialize-FabricApp.ps1 -Python .\.venv\Scripts\python.exe -Execute
```

Estos comandos sirven para generar un scaffold nuevo; no deben repetirse sobre la app integrada. El proyecto terminado está en `apps/fabric/generated/liquidity-app`, con su lock de dependencias, cliente oficial Rayfin 2.0.0, conector `liquiditymodel`, entidad Scenario y pantalla React. Consulta el [recorrido y redespliegue](demos/02-fabric-app.md).

La [Fabric App ALTIA Liquidity Scenarios](https://civic-terra-1525a15f92-westeurope.webapp.fabricapps.net) está desplegada en `ws-mvp-trial`. La entrada utiliza SSO de Fabric; al recargar puede requerir pulsar **Sign in with Fabric**. Se han comprobado las 30 filas, HQLA +5 %, guardado y recuperación del mismo UUID tras recargar. El aislamiento entre dos usuarios y los límites mediante API directa siguen pendientes de prueba autenticada.

El build consume exclusivamente las variables públicas permitidas del `.env` raíz. `scripts/sync_fabric_app_config.py` sincroniza seis valores públicos emitidos por el CLI a esa raíz; los `.env.local` generados por Rayfin son metadatos del CLI y Vite tiene deshabilitada su carga automática. No se copian credenciales de proveedores al navegador.

La app permite variar HQLA y el denominador, calcular la sensibilidad, crear un registro y recuperarlo después de recargar. Guarda supuestos vinculados a la ejecución base y al propietario; no sobrescribe el dato de origen. No incluye aprobaciones, ejecuciones financieras ni simulaciones de los notebooks originales.

## Estructura

La [lakehouse de liquidez para modelado semántico](docs/lakehouse-liquidity.md) amplía el conjunto con posiciones, entradas y salidas de caja y dimensiones relacionadas de Snowflake. Su carga independiente se prepara con `python scripts/fabric_lakehouse.py plan`; no cambia la réplica Warehouse ni el modelo Power BI existente.

| Ruta | Contenido |
|---|---|
| `.env.example` | Plantilla única de Snowflake, Fabric, Databricks y parámetros públicos de la app |
| `src/liquidity_demo/` | Adaptadores, snapshots, conciliación y parámetros Power BI |
| `contracts/` | Contrato de grano, métricas y escenarios |
| `fabric/semantic-views/` | Definición YAML de Liquidity360Demo y pruebas de aceptación; publicación pendiente |
| `powerbi/` | Consulta M, medidas DAX, pruebas y tema ALTIA |
| `apps/fabric/feature/` | Cálculo exacto, entidad, acceso, persistencia y pantalla |
| `apps/fabric/generated/liquidity-app/` | App integrada y desplegada, scaffold oficial y lock de dependencias |
| `demos/` | Recorridos y prompts listos para el agente |
| `docs/` | Arquitectura, fuente revisada, conectividad, límites y ensayo |
| `scripts/` | Preparación de entornos, scaffolding, pruebas y copia |
| `tests/` | Pruebas offline, sin credenciales |
| `artifacts/` | Parámetros, conciliación y evidencias locales, ignorados por Git |

## Pruebas

```powershell
.\scripts\Test-Repository.ps1 -Python .\.venv\Scripts\python.exe
```

También funcionan sin instalar el proyecto: `python -m unittest discover -s tests -v` y `node --test tests/scenarios.test.mjs`. El workflow de GitHub ejecuta solo pruebas offline y no despliega.

Consulta [el estado de validación](docs/VALIDACION.md) para las comprobaciones realizadas y las pendientes. [Fuentes oficiales](docs/FUENTES.md).

## Copiar el repositorio a otra ubicación

Para trabajar en otro equipo, clona [el repositorio completo](../README.md#un-único-repositorio-para-ambas-sesiones). Para copiar esta instalación local a otra ubicación, desde la carpeta de la demo:

```powershell
.\scripts\Copy-ToRepos.ps1 -Destination C:\repos\materiales-sesiones
```

El script copia el repositorio completo con ambas demos y su único directorio Git, incluidos los archivos locales ignorados. No sobrescribe un destino existente ni publica en GitHub. Los entornos virtuales copiados pueden requerir reinstalación en la nueva ruta.
