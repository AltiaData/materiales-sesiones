# Validación de la entrega

## Comprobado localmente

- 31 pruebas Python: `.env`, selección por timestamp, precisión, integridad, granularidad, conciliación, carga parametrizada, rollback e idempotencia secuencial.
- 13 pruebas Node: sensibilidad, límites, identidad y huella de la curva base, DAX acotado, persistencia con doble de cliente, reintentos y errores.
- Análisis sintáctico de los scripts PowerShell y módulos JavaScript; validación de los JSON del repositorio.
- La suite local usa dobles y no abre sesiones cloud; las comprobaciones autenticadas se indican aparte.
- Las pruebas de adaptadores usan dobles; no acreditan compatibilidad del driver o ejecución SQL real en las cuentas.

## Comprobaciones autenticadas del 22/11/2026

- Conectores instalados exclusivamente en `.venv`; versiones en `artifacts/online-checks/requirements-installed.txt`.
- Snowflake: lectura de `LIQUIDITY_RISK_DB.PRESENTATION.LCR`, sin escrituras ni ejecución de notebooks. Snapshot de 30 días: `2026-11-09T08:11:32.130000000`, run_id `sf_41c6b6644dc7e9d9dcaf86c6`.
- Fabric: creada y cargada `wh-mvp.dbo.LIQUIDITY_DEMO_SNAPSHOT`, 30 filas; lectura posterior idéntica al snapshot.
- Databricks: creado el esquema `wsmvp.altia_liquidity_demo` y cargada la tabla `liquidity_demo_snapshot`, 30 filas; lectura posterior idéntica al snapshot.
- En ambos destinos, repetir la carga devolvió `already_present` y no duplicó filas.
- Huella canónica común: `6196a1b52d790babdb6099ab507445714559352b84ccb5e9aa5825357cd8e0d7`.
- Corregida la validación del cociente para admitir el redondeo fuente a ocho decimales sin modificar el LCR almacenado; corregida la lectura de sentencias DDL sin conjunto de resultados. Ambas correcciones tienen pruebas locales.
- Evidencias de carga y consulta: `artifacts/online-load/`; snapshot y manifiesto: `data/snapshots/webinar/`. La relectura final de Snowflake por timestamp fijo también coincide exactamente; `artifacts/online-load/reconciliation.json` registra `all_match: true` para los tres proveedores.

## Fabric App integrada y desplegada el 22/11/2026

- [ALTIA Liquidity Scenarios](https://civic-terra-1525a15f92-westeurope.webapp.fabricapps.net), workspace `ws-mvp-trial`, AppBackend `f62c9325-b43d-4e86-900d-926f4060a321`.
- Scaffold oficial `dataapp` generado con `create-rayfin@2.0.1`, SDK/CLI Rayfin 2.0.0 resueltos en el lock. Código integrado en `apps/fabric/generated/liquidity-app`. Dependencias locales y caché npm en `.venv/npm-cache`.
- SSO Fabric, hosting protegido, Data MSSQL y conector delegado `liquiditymodel` al modelo `85c30b85-d8af-4582-8ee6-6dbd81142e3c`. SQLDatabase de la app: `b8e313ad-ab12-4621-93fb-f4ee664ab50c`.
- Consulta DAX autenticada: 30 filas y seis columnas. La app valida ejecución, timestamp, grano y huella LCR antes de habilitar el cálculo. La consulta y el visual base pasan las herramientas oficiales de validación.
- Build correcto; lint sin errores y una advertencia heredada de Fast Refresh en `src/main.tsx`. Pruebas del scaffold: 192 correctas y una omitida. Se fijó `fabric-visuals-core` 5.3.0 para evitar dos instancias incompatibles de localización que suministraba la plantilla.
- Navegador Edge: curva base y sensibilidad visibles, leyenda y objetivo discontinuo correctos. Con horizonte 30, HQLA +5 %, denominador 0 % y objetivo 120 %, mínimo mostrado 585,0 % y cero días bajo objetivo.
- Escenario persistido `d33580b5-fa9b-4467-87f0-0e91f1af472f`: creación con relectura, reintento con el mismo UUID sin duplicado visible, recarga completa del navegador, nueva entrada SSO y recuperación del mismo registro y sus supuestos comprobadas. No se usa localStorage para almacenar escenarios.
- La política compilada permite únicamente create/read autenticados con `claims.sub = ownerId`. Esta inspección no sustituye una prueba de acceso con dos identidades. No se han comprobado todavía los límites por API directa ni un intento de suplantación de propietario.
- El contrato admite hasta 150 días, pero el snapshot actual tiene 30; el cliente limita este ensayo a 30. Las pruebas offline comprueban el rechazo de horizonte excesivo, otra ejecución y otra huella; no se ha alterado el modelo publicado para ensayar esos errores en línea.
- Evidencias locales del despliegue y del recorrido: `artifacts/fabric-app/`. Los escenarios son hipótesis aritméticas sobre datos sintéticos; no resultados regulatorios ni cambios en Snowflake.

Antes de presentar garantías de aislamiento, completar la prueba autenticada con un segundo usuario y las llamadas API adversas. El recorrido principal de la demo está comprobado con la cuenta actual.

## Power BI Desktop validado el 22/11/2026

- Proyecto `powerbi/output/LiquidityDemo/LiquidityDemo.pbip`, creado mediante Power BI Authoring MCP y Power BI Report Author CLI oficiales, instalados dentro de `.venv/tools`.
- Carga autenticada desde Snowflake con KeyPair: 30 filas, una ejecución y 30 días. Ambas particiones quedan en estado `Ready`.
- Las 16 comprobaciones DAX pasan: comparación de las 30 filas con `Decimal`, textos exactos, timestamp, mínimo, objetivo, días bajo objetivo, medidas sin errores y selecciones de un día, varios días y sin filas. Evidencia: `artifacts/powerbi/dax-validation.json`.
- Mínimo LCR `5.570987300000` (557,1 % al visualizar), objetivo 1,20, cero días bajo objetivo. Los puntos y saldos de varios días quedan en blanco.
- El conector convirtió inicialmente los importes grandes a `Double`, perdiendo precisión. `powerbi/columns.dax` convierte sus textos exactos a decimal fijo mediante parte entera y fraccionaria; rechaza fracciones no nulas más allá de cuatro decimales. Se conservan todos los textos originales y no se recalcula LCR.
- Dos páginas capturadas con el CLI oficial y revisadas visualmente: curva, objetivo, tarjetas, selector y tabla con datos, sin errores ni etiquetas truncadas. La tabla permite desplazarse por las 30 filas. Capturas temporales eliminadas después de la revisión.
- Validación PBIR: cero errores; una advertencia `PBIR_SCHEMA_UNREACHABLE`, porque el esquema remoto `visualContainer/2.14.0` utilizado por Desktop no pudo descargarse para tres visuales. Su validación de esquema queda parcial; ambos renders se comprobaron en Desktop.
- Suite local posterior a los cambios: 31 pruebas Python y 13 Node correctas. Proyecto guardado en Desktop.

## Power BI publicado y actualizado el 22/11/2026

- Workspace `ws-mvp-trial`: `941649cd-f9e1-42a0-ad93-a710affe5c8b`.
- Modelo `Altia Liquidity Demo`: `85c30b85-d8af-4582-8ee6-6dbd81142e3c`.
- [Informe LiquidityDemo](https://app.powerbi.com/groups/941649cd-f9e1-42a0-ad93-a710affe5c8b/reports/1e5df2fa-cbb4-461b-a6e4-07c98df56cc0): `1e5df2fa-cbb4-461b-a6e4-07c98df56cc0`. Ambos identificadores están en el `.env` raíz.
- Conexión cloud `ALTIA Snowflake Liquidity KeyPair`: `724546bb-bf96-4491-88b2-65a69788c895`, con rol `FABRIC_ROLE` y warehouse `MY_WH`; enlazada al modelo y comprobada mediante actualización completa.
- Actualización `c5364252-32d0-48c6-954c-cdcd33bf0a35`: `Completed`, desde `2026-11-22T12:00:36.61Z` hasta `2026-11-22T12:00:46.107Z`. Evidencia: `artifacts/powerbi/cloud/refresh-status.json`.
- Las 16 comprobaciones DAX del servicio pasan después de actualizar: 30 filas, textos e importes comparados con el snapshot, una ejecución, timestamp fijo, medidas y selecciones. Evidencia: `artifacts/powerbi/cloud-dax-validation.json`. En el servicio se comprueba la ejecución de las ocho medidas mediante ExecuteQueries; en Desktop también se inspeccionaron errores de metadatos.
- Las 15 referencias del informe a campos y medidas existen en el modelo desplegado. La API confirma las dos páginas y el identificador del modelo asociado.
- Las 23 partes de diseño y recursos enviadas coinciden con la definición descargada. El servicio normaliza únicamente la conexión de `definition.pbir`, conservando el modelo esperado. Evidencia: `artifacts/powerbi/cloud/published-definition-comparison.json`.
- La revisión visual se realizó en Desktop; no se ha inspeccionado el render del navegador en el servicio. Se mantiene la limitación del esquema remoto 2.14.0 indicada arriba.
- La publicación crea elementos nuevos y no modifica las tablas fuente. La Fabric App está integrada y desplegada; su validación y límites se detallan arriba.

## Autenticación KeyPair para Power BI

- Registrada una clave pública nueva en el espacio libre `ANTONIOSOTO.RSA_PUBLIC_KEY`, después de comprobar que ambos espacios estaban vacíos. Consulta de registro: `01c8949e-0005-b6d0-0000-3ae1032f5012`.
- Conexión Python autenticada con la clave privada y rol `FABRIC_ROLE`: correcta. Evidencia sin secretos: `artifacts/powerbi/keypair-result.json`.
- Clave privada local en `.secrets/snowflake-powerbi.p8`, carpeta restringida al usuario actual y excluida de Git. La raíz `.env` referencia esa ruta y usa `SNOWFLAKE_JWT`.
- La autenticación del conector de Desktop se configura separadamente mediante su opción KeyPair. El PBIP no contiene credenciales.
