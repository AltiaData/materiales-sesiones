# Demo 3 · Definir la semántica junto a los datos de OneLake

`Liquidity360Demo` prepara una **Semantic View de Fabric**, con ocho datasets, nueve relaciones y catorce medidas. La definición está lista en dos YAML locales; su publicación y ejecución DAX en Fabric están pendientes. El objetivo de la demo es pasar de tablas de liquidez a definiciones reutilizables, mostrando también qué agregaciones y segmentaciones no son válidas.

## Los archivos constituyen la definición de la demo

| Archivo | Uso |
|---|---|
| [schema.yaml](../fabric/semantic-views/Liquidity360Demo/schema.yaml) | Tablas, significado y relaciones |
| [metrics.yaml](../fabric/semantic-views/Liquidity360Demo/metrics.yaml) | Catorce medidas DAX y sus reglas |
| [acceptance.dax](../fabric/semantic-views/acceptance/acceptance.dax) | Diez comprobaciones para ejecutar después de publicar |
| [expected.json](../fabric/semantic-views/acceptance/expected.json) | Resultados independientes calculados con Decimal sobre el export validado |

Destino previsto: [ws-mvp-trial / lh_liquidity_demo](https://app.fabric.microsoft.com/groups/941649cd-f9e1-42a0-ad93-a710affe5c8b/lakehouses/9f7e16d5-3265-45c5-9133-c0792c679aed), carpeta `Context/Semantic Views/Liquidity360Demo/`.

Esta es documentación propia de la solución, no una skill oficial. Se ha consultado la skill Microsoft [`semantic-model-authoring`](https://github.com/microsoft/skills-for-fabric/tree/main/skills/semantic-model-authoring) para DAX y diseño, en la copia local del commit `540c3c58abc804c2715c6632026784f04b342388`. La sintaxis y el proceso de publicación de esta vista siguen la documentación específica de Semantic Views, no la ruta de autoría de PBIP/TMDL.

## Las relaciones respetan el grano del origen

```mermaid
flowchart LR
    Fecha --> Posiciones
    Fecha --> Entradas
    Fecha --> Salidas
    Unidad --> Posiciones
    Unidad --> Entradas
    Unidad --> Salidas
    Activo --> Posiciones
    Contraparte --> Entradas
    Contraparte --> Salidas
    LCR["LCR global · independiente"]
```

Las flechas representan el filtrado esperado desde dimensiones únicas hacia hechos. El YAML declara las relaciones en sentido `from` (muchos) → `to` (uno). `Fecha.date` se relaciona exclusivamente con `position_date`. No se relaciona con vencimientos ni con el día de proyección LCR.

`Activo` utiliza `dim_security_type`, que conserva los siete tipos presentes y los atributos del catálogo cuando coinciden. `dim_asset_classification` permanece en la lakehouse para trazabilidad; volver a incluirla introduciría una tabla redundante para esta demo. `LCR global` se mantiene independiente porque no tiene claves de unidad, contraparte o activo.

## Las medidas evitan conclusiones que el origen no soporta

- **Posiciones:** recuento, valor en USD, registros sin clasificación y cobertura de clasificación. Requieren una sola `Fecha.date`; un filtro de Contraparte devuelve BLANK.
- **Flujos:** entradas, salidas y saldo contractual observado. Requieren una sola fecha; un filtro de Activo devuelve BLANK. El saldo es entradas menos salidas, no el denominador del LCR ni caja realizada.
- **Calidad de vencimientos:** entradas y salidas sin fecha de vencimiento, y porcentaje de registros con vencimiento informado. No se imputan fechas ni se interpreta el nulo como vencimiento inmediato.
- **LCR:** ratio puntual, mínimo entre días seleccionados y número de días. El puntual requiere un único `day_number`; los tres quedan en blanco con filtros de las tablas RAW. No sumar ni promediar LCR.
- **Estado de selección:** instrucción visible para seleccionar una única fecha de observación.

Los hechos RAW quedan fijados al lote `raw_b7a46f3d339c781295ba6961` mediante `KEEPFILTERS`. LCR conserva la ejecución `sf_41c6b6644dc7e9d9dcaf86c6` y NTZ `2026-11-09T08:11:32.130000000`. No se vuelve a buscar una ejecución mediante `MAX(timestamp)`.

Los importes fuente tienen dos decimales; las medidas convierten cada valor a `Currency` antes de sumar. Los ratios y porcentajes utilizan la representación numérica de DAX y se contrastarán con tolerancia absoluta `1e-10`. Esta tolerancia de consumo no cambia la conciliación exacta de la copia Snowflake–Delta ni promete conservar doce decimales en el motor semántico. Los conteos y los importes se contrastan exactamente.

## Crear la vista durante el ensayo

1. Abrir la lakehouse, en la experiencia **Lakehouse**, y seleccionar **New semantic view**. Introducir `Liquidity360Demo`.
2. Renombrar el YAML inicial a `schema.yaml` y sustituir su contenido por el archivo del repositorio. Guardar. Subir `metrics.yaml` en la misma carpeta. Deben quedar únicamente estos dos YAML completos; no conservar otro starter incompleto.
3. Publicar desde el menú de `Context/Semantic Views/Liquidity360Demo`. Revisar errores y advertencias antes de continuar.
4. En `SystemContext/Semantic Views/Liquidity360Demo`, abrir **Open in model view** y comprobar ocho tablas de datos, nueve relaciones y una tabla `Metrics` con catorce medidas.
5. Usar **Validate in DQV** y ejecutar cada bloque de `acceptance.dax` por separado. Registrar resultados reales antes del directo.

La ubicación y el flujo de carga están documentados en [Create a semantic view](https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-create). Las acciones de inspección y consulta se describen en el [tutorial oficial](https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-tutorial). Guardar YAML no equivale a publicar ni a ejecutar DAX.

La publicación requiere permisos de escritura en la lakehouse y Contributor o superior en el workspace. La preview restringe workspaces conectados a Git, deployment pipelines o soluciones de Power Platform, y aquellos con private links a nivel de workspace. Esas condiciones deben comprobarse al publicar. [Limitaciones oficiales](https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-overview).

**Corrección confirmada por los errores de publicación reportados:** `lh_liquidity_demo` no utiliza esquemas. Sus fuentes YAML deben ser nombres simples, por ejemplo `source: fact_positions`, sin `dbo.`. El endpoint SQL sí expone nombres `dbo.*`, pero ese prefijo no corresponde a las fuentes de esta Semantic View. Las ocho fuentes de `schema.yaml` están corregidas y el validador local rechaza ahora prefijos de esquema para este destino. Sustituir el contenido del `schema.yaml` ya subido, guardar y volver a publicar; `metrics.yaml` no necesita cambios por este error. No es necesario recrear la lakehouse. La publicación de esta corrección aún no se ha verificado.

## Mostrar el valor en cinco minutos

| Paso | Acción | Mensaje |
|---|---|---|
| 1 | Mostrar schema.yaml y el diagrama | La semántica incluye relaciones y grano, además de nombres |
| 2 | Mostrar una medida, publicar y abrir el modelo | El YAML genera el modelo de consumo |
| 3 | Ejecutar A01 y A02 | Una definición responde al filtro de unidad sin duplicar hechos |
| 4 | Ejecutar A05, A07 y A08 | Fechas y dimensiones incompatibles producen BLANK, no totales engañosos |
| 5 | Mostrar calidad y LCR global | Las lagunas del origen se exponen; no se inventa detalle |

El tiempo es orientativo; ensayar la primera publicación antes del directo. Para mostrar visuales después, conectar un informe al modelo generado usando las skills oficiales de Microsoft para autoría Power BI. Este entregable no crea el informe.

En un informe, separar una página de observación RAW de otra de LCR global. Usar únicamente medidas explícitas para importes, ratios y recuentos de la demo. Las columnas fuente permanecen disponibles: esta preview no permite imponer en YAML el ocultamiento de columnas, `summarizeBy`, carpetas de medidas o formatos del modelo. No añadir extensiones que aparenten aplicar esas propiedades. Los porcentajes `(pct)` ya están en escala 0–100: mostrar como número con dos decimales; LCR se mantiene como ratio, con formato porcentual solo en el visual si se desea. [Referencia YAML](https://learn.microsoft.com/en-us/fabric/fundamentals/semantic-views-yaml-reference).

## Los resultados esperados proceden del snapshot, no de un DAX ejecutado

Fecha de observación: **09/11/2026**, todas las unidades:

| Medida | Esperado |
|---|---:|
| Posiciones | 1.590 |
| Valor de posiciones | 1.243.769.745,07 USD |
| Entradas observadas | 104.616.549,76 USD |
| Salidas observadas | 99.750.729,96 USD |
| Saldo contractual observado | 4.865.819,80 USD |
| Posiciones sin clasificación | 1.370 |
| Cobertura de clasificación | 13,8364779874 % |
| Entradas / salidas sin vencimiento | 137 / 137 |
| Cobertura de vencimientos | 50 % |

En la página LCR, sin filtros RAW: 30 días y mínimo `5.570987300000`; el valor puntual queda BLANK sin seleccionar un día. A05–A10 verifican varias fechas, ausencia de observaciones, filtros incompatibles y lotes ajenos.

## Validación local y publicación son comprobaciones distintas

```powershell
.\.venv\Scripts\python.exe -m pip install -e '.[semanticview]'
.\.venv\Scripts\python.exe scripts/validate_semantic_view.py plan
.\.venv\Scripts\python.exe scripts/validate_semantic_view.py validate
.\scripts\Test-Repository.ps1 -Python .\.venv\Scripts\python.exe
```

El validador local verifica el subconjunto YAML utilizado, nombres, referencias, dependencias, hashes de origen, claves únicas y correspondencia de las nueve relaciones. Recalcula `expected.json` con Decimal desde los Parquet exportados; requiere los artefactos locales del snapshot, sin conexión cloud. Es un comprobador propio de esta demo, no un validador oficial ni un intérprete DAX.

Estado: definiciones y comprobaciones locales preparadas; **sin carga de YAML, publicación ni ejecución DAX autenticada realizadas en este turno**. La evidencia local está en `artifacts/semantic-view-validation.json`. Una prueba local satisfactoria no garantiza compilación ni permisos en Fabric.
