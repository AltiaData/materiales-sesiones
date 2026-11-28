# Lakehouse de liquidez para modelado semántico

Destino: [ws-mvp-trial / lh_liquidity_demo](https://app.fabric.microsoft.com/groups/941649cd-f9e1-42a0-ad93-a710affe5c8b/lakehouses/9f7e16d5-3265-45c5-9133-c0792c679aed). La ampliación solicitada incorpora detalle de Snowflake para construir un modelo con varias tablas. No modifica el contrato ni el modelo Power BI existente.

Validación autenticada del 23/11/2026: nueve tablas Delta, 783.153 filas, igualdad exacta de todas las filas y tipos frente al export de Snowflake. El endpoint SQL permite consultar las nueve tablas; sus recuentos coinciden y las seis relaciones con dimensiones de negocio/tipo/contraparte tienen cero huérfanos. Se ejecutó la actualización de metadatos del endpoint sin recrear tablas. Evidencia adicional: `artifacts/lakehouse/sql-verification.json` y `sql-refresh.json`.

Volúmenes: 580.000 posiciones, 100.000 entradas, 100.000 salidas, 9 unidades, 2.000 contrapartes, 13 clasificaciones de origen, 7 tipos de activo, 1.094 fechas y 30 filas LCR. La captura RAW quedó fijada a `2026-11-23T18:32:14.388000000` UTC, lote `raw_b7a46f3d339c781295ba6961`. Cinco tipos, que representan 500.000 posiciones, no tienen correspondencia en el catálogo de clasificación fuente; se conservan explícitamente sin clasificación.

Validación local separada: `scripts/Test-Repository.ps1` comprueba pruebas Python, escenarios JavaScript y estructura del repositorio; no sustituye las verificaciones cloud anteriores.

## Tablas y relaciones previstas

| Tabla Delta | Origen | Clave / grano |
|---|---|---|
| dim_business_unit | RAW.BUSINESS_UNIT_REFERENCE | business_unit_id |
| dim_counterparty | RAW.COUNTERPARTY_DATA | counterparty_id |
| dim_asset_classification | RAW.ASSET_CLASSIFICATIONS | security_type; catálogo fuente de clasificación HQLA |
| fact_positions | RAW.POSITIONS | position_id |
| fact_cash_inflows | RAW.CASH_INFLOWS | inflow_id |
| fact_cash_outflows | RAW.CASH_OUTFLOWS | outflow_id |
| dim_security_type | Tipos distintos de POSITIONS y unión izquierda al catálogo de clasificaciones | security_type; dimensión completa para posiciones |
| dim_date | Calendario continuo derivado de las fechas de posición y vencimiento | date |
| fact_lcr_snapshot | PRESENTATION.LCR, ejecución y horizonte del snapshot webinar | run_id + day_number |

Relaciones 1:N y filtrado desde dimensión hacia hechos:

- `dim_business_unit.business_unit_id` → las tres tablas de hechos RAW.
- `dim_counterparty.counterparty_id` → entradas y salidas.
- `dim_security_type.security_type` → posiciones.
- `dim_date.date` → `position_date` de los tres hechos. Para vencimientos, usar dimensiones de fecha por rol o relaciones inactivas explícitas; no activar dos rutas de filtro ambiguas.

`dim_asset_classification` conserva el catálogo original para trazabilidad. El modelo usa `dim_security_type`, que ya incorpora sus atributos mediante unión izquierda; no necesita otra ruta de filtro a ese catálogo.

No unir directamente las tablas de hechos entre sí. No atribuir el LCR global a unidades o contrapartes: el origen LCR no contiene esas claves. `fact_lcr_snapshot` permite una página global separada, con eje day_number. No inventar fechas para los días proyectados.

## Semántica y limitaciones

- Los importes de posiciones y flujos están expresados en USD. Conservar tipos decimales exactos; los timestamps NTZ se exportan como texto con nueve decimales para evitar pérdida de precisión.
- El catálogo HQLA del origen no cubre todos los tipos de posiciones. `has_source_classification=false` identifica la ausencia; sus atributos quedan nulos. No convertir esa ausencia en una clasificación regulatoria ni eliminar posiciones con un inner join.
- Las posiciones son stocks: pueden agregarse por entidades dentro de una fecha, no sumarse entre fechas. Los flujos solo deben agregarse en el grano temporal elegido, evitando mezclar fechas de observación y vencimiento.
- LCR es un ratio: no sumarlo entre días ni desglosarlo por dimensiones ausentes. El snapshot común conserva `sf_41c6b6644dc7e9d9dcaf86c6`, NTZ `2026-11-09T08:11:32.130000000`, horizonte 30.
- La captura RAW utiliza Snowflake Time Travel en un único instante UTC registrado como `captured_at_utc`, con `ingestion_run_id` separado. No afirma que la versión RAW capturada sea la utilizada históricamente para calcular LCR.
- Datos sintéticos del proyecto Snowflake, copiados realmente del servicio. No se utilizan fixtures como fallback. No se ejecutan notebooks de origen ni escenarios.

## Repetir y verificar

Dependencias adicionales: `python -m pip install -e '.[lakehouse]'`. Autenticación Snowflake mediante la configuración raíz y Fabric mediante Azure CLI en `FABRIC_TENANT_ID`; no se imprimen credenciales.

```powershell
.\.venv\Scripts\python.exe scripts/fabric_lakehouse.py plan
.\.venv\Scripts\python.exe scripts/fabric_lakehouse.py export
.\.venv\Scripts\python.exe scripts/fabric_lakehouse.py apply
.\.venv\Scripts\python.exe scripts/fabric_lakehouse.py verify
.\scripts\Test-Repository.ps1 -Python .\.venv\Scripts\python.exe
```

`export` crea una extracción local inmutable en `artifacts/lakehouse`, con consultas, identificadores de consulta, tipos, claves, comprobaciones de relaciones y huellas SHA-256. Si ya hay manifiesto, se reutiliza; no se vuelve a exportar. `apply` crea la lakehouse y tablas que falten, registra operaciones asíncronas y concilia todas las filas y tipos de los archivos activos de Delta frente al Parquet exportado. Nunca borra ni sobrescribe tablas. Debe ejecutarse por un único operador; no implementa exclusión distribuida. Tras un fallo de red ambiguo durante POST, revisar la operación en Fabric antes de volver a lanzar una carga.

`verify` lee la lakehouse existente y actualiza solo la evidencia local. Las evidencias autenticadas están en `artifacts/lakehouse/manifest.json`, `deployment.json` y `reconciliation.json`; las pruebas locales del repositorio no demuestran conectividad. El verificador Delta de esta demo admite logs JSON y se detiene si hay checkpoints; no es un lector Delta de propósito general.

El modelo semántico y el informe se crearán posteriormente con las skills oficiales de Microsoft, conforme a AGENTS.md. Este script aprovisiona datos; no crea un modelo semántico.

API utilizadas: [creación de lakehouse](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/items/create-lakehouse), [carga de Parquet a Delta](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/tables/load-table) y [acceso a OneLake con Python](https://learn.microsoft.com/en-us/fabric/onelake/onelake-access-python). La API de carga está en preview y se usa aquí para una demo.
