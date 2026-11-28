# Instalación reproducible del modelo hotelero: revisión técnica

**Recomendación:** instalar el MVM completo en un catálogo nuevo y aislado llamado `mallorca_hospitality`, fijar tanto el notebook como las descargas de SQL al commit `86ec898750bde396548c19b798237899a7b8cfd6` y generar inicialmente diez filas por tabla sin LLM. Después se incorporan los datos propios del relato y se publican únicamente las vistas necesarias para los dos asistentes. No volver a ejecutar la instalación completa una vez sembrados esos datos.

Esta nota es una revisión estática del código y de documentación primaria consultada el 23 de noviembre de 2026. **No se ha ejecutado el repositorio ni probado el despliegue en el workspace del evento.** Los fragmentos siguientes son instrucciones verificables para su ejecución posterior; no certifican que el entorno concreto esté preparado.

## 1. La versión fijada contiene un instalador Python, no un despliegue de Gateway

Fuentes del repositorio, todas fijadas al mismo commit:

- [Notebook de instalación](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/model-installer/data-model-installer.ipynb).
- [Generador de muestras](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/model-installer/tools/sample_engine.py), cuyo código está incorporado en el notebook.
- [Pruebas del generador](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/model-installer/tools/tests/test_sample_generation.py); no se han ejecutado para esta nota.
- [README del repositorio](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/README.md).
- [MVM de Travel & Hospitality](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/tree/86ec898750bde396548c19b798237899a7b8cfd6/data-models/travel_hospitality/v2/mvm).

El notebook crea objetos de Unity Catalog, aplica SQL, genera opcionalmente muestras y registra logs/manifiestos. No configura Unity Gateway, agentes externos, MCP, autenticación de los asistentes ni vistas de negocio propias de nuestra demo. Esas capas se preparan por separado.

## 2. El mínimo depende de la capa; 16.4 no basta para justificar todas las métricas

| Capa | Requisito constatado | Recomendación para el evento |
|---|---|---|
| Modelo físico y muestras | Workspace con Unity Catalog; notebook Python con Spark, `dbutils`, SDK Databricks y soporte de los objetos SQL utilizados. El notebook no declara un mínimo global de Runtime. | Serverless actual para notebooks y jobs, o cómputo clásico compatible con UC en DBR 17.3 LTS o posterior. Validar previamente las capacidades habilitadas en la nube y región concretas. |
| Volúmenes de logs y registro del modelo | Unity Catalog y cómputo que soporte volúmenes; Databricks documenta DBR 13.3 LTS como mínimo para soporte de volúmenes. Este mínimo de una función no es un mínimo validado del instalador completo. | Permitir crear y usar `_install.logs` y `_metamodel.vol_root` dentro del catálogo aislado. |
| Métricas incluidas | El SQL incorpora `WITH METRICS LANGUAGE YAML`, `version: 1.1` y metadatos `comment`. La disponibilidad básica desde 16.4 no cubre todas esas funciones; los metadatos de YAML 1.1 requieren 17.3. | Para la ruta mínima de la demo: `include_metrics=false`. Si se instalan métricas originales: serverless actual o DBR 17.3+, y comprobar los errores de compilación. |
| Lanzamiento del job | `WorkspaceClient()`, autenticación del usuario y permisos para crear/ejecutar el job; en cómputo clásico, permiso de conexión al cómputo utilizado. | Ensayar con la misma identidad que ejecutará el montaje. Serverless de notebooks y de jobs deben estar disponibles si se elige esa ruta. |
| SQL Warehouse | El instalador utiliza `spark.sql` desde Python; no necesita un Warehouse para su ejecución. | Usarlo después si las consultas, herramientas o experiencia de consumo elegidas lo requieren. Un Warehouse por sí solo no ejecuta este notebook Python. |
| Red | Acceso de salida a la API y al contenido de GitHub si `local_install` está vacío. | Verificar las políticas de red antes del ensayo; no introducir un token GitHub en texto en el notebook. |
| Dependencias Python | Biblioteca estándar y `databricks.sdk`; no se observa una celda `%pip` ni necesidad de Faker, pandas o un Runtime ML para este instalador. | Comprobar SDK y autenticación en el entorno elegido; no actualizar bibliotecas sin necesidad. |

Databricks incluye el SDK en runtimes modernos, pero sus versiones y la autenticación integrada varían: la documentación sitúa la inclusión desde DBR 13.3 y la primera versión con SDK 0.20 desde DBR 15.1. Esto tampoco constituye una garantía de compatibilidad de todo el modelo. Fuentes: [SDK Python](https://docs.databricks.com/aws/en/dev-tools/sdk-python), [volúmenes](https://docs.databricks.com/aws/en/volumes), [serverless](https://docs.databricks.com/aws/en/compute/serverless/), [disponibilidad de funciones de metric views](https://docs.databricks.com/aws/en/uc-semantics/metric-views/feature-availability) y [creación de metric views](https://docs.databricks.com/aws/en/uc-semantics/metric-views/create).

## 3. Un catálogo precreado permite acotar permisos y almacenamiento

Ruta recomendada: un administrador prepara el catálogo `mallorca_hospitality` con almacenamiento administrado aprobado. La identidad instaladora dispone de `USE CATALOG` y `CREATE SCHEMA` en ese catálogo; al crear los esquemas y objetos nuevos, será su propietaria. No se requieren permisos de administrador del workspace para todas las operaciones por principio: se necesitan las facultades concretas que usa el notebook.

Si los objetos ya existen o los crea otra identidad, revisar además:

| Operación | Permisos o condición que revisar |
|---|---|
| Usar esquemas existentes | `USE CATALOG` y `USE SCHEMA`. |
| Crear tablas o metric views | `CREATE TABLE` en el esquema; las métricas requieren también lectura de sus fuentes. |
| Leer y poblar tablas | `SELECT` y `MODIFY` según operación; los propietarios pueden realizar las operaciones de sus objetos. |
| Sustituir tablas, alterar claves y aplicar etiquetas | Propiedad o facultades específicas sobre los objetos. Para etiquetado por una identidad no propietaria puede hacer falta `APPLY TAG`; una etiqueta gobernada puede añadir permiso de asignación. |
| Crear volúmenes | `CREATE VOLUME` en los esquemas internos, con uso de catálogo/esquema. |
| Leer y escribir archivos del volumen | `READ VOLUME` y `WRITE VOLUME`, o propiedad correspondiente. |
| Crear el catálogo si no existe | `CREATE CATALOG` en el metastore y almacenamiento válido. Con `MANAGED LOCATION`, revisar `CREATE MANAGED STORAGE` sobre la ubicación externa. |
| Git folder y notebook | Permiso para crear en la carpeta de Workspace; lectura/edición/ejecución según rol, y configuración de Git aplicable. |
| Job | Creación/ejecución y, si se reutiliza uno existente, permisos para actualizarlo; conexión al cómputo si es clásico. |

No se recomienda otorgar `ALL PRIVILEGES` a los agentes. La identidad instaladora y las identidades de Revenue y Atención al huésped deben separarse; estas últimas reciben acceso únicamente a las vistas/herramientas autorizadas. Referencia de privilegios: [Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference).

**Almacenamiento:** `_ensure_catalog()` devuelve inmediatamente si el catálogo existe. Si no existe y falla la creación por ausencia de raíz de almacenamiento, descubre ubicaciones externas e intenta crear el catálogo bajo alguna de ellas. Precrear el catálogo evita depender de esa elección automática. El código de `install()` omite deliberadamente el `CREATE CATALOG` original del plan después de asegurar su existencia.

## 4. Hay que fijar por separado el notebook y el SQL descargado

### 4.1. Incorporar el repositorio al Workspace

1. En Workspace, crear una carpeta Git personal nueva.
2. URL: `https://github.com/databricks-industry-solutions/lakehouse-industry-data-models.git`.
3. Proveedor: GitHub. Nombre sugerido: `lakehouse-industry-data-models`.
4. Abrir `model-installer/data-model-installer.ipynb`.

La interfaz de Git folder y sus capacidades dependen de la configuración. No asumir que escribir un SHA en un selector de ramas o ejecutar cualquier comando Git funciona en todas las carpetas. La nueva integración Git CLI está documentada como vista previa; requiere habilitación y cómputo compatible (serverless environment 5+ o DBR 17.0+ para los comandos desde notebook/terminal). Solo en una carpeta nueva con esa capacidad disponible:

~~~bash
git -C "/Workspace/Users/<usuario>/lakehouse-industry-data-models" fetch origin 86ec898750bde396548c19b798237899a7b8cfd6
git -C "/Workspace/Users/<usuario>/lakehouse-industry-data-models" checkout --detach 86ec898750bde396548c19b798237899a7b8cfd6
git -C "/Workspace/Users/<usuario>/lakehouse-industry-data-models" rev-parse HEAD
~~~

El resultado del último comando debe ser exactamente el SHA fijado. Fuente: [operaciones con Git folders](https://docs.databricks.com/aws/en/repos/git-operations-with-repos).

### 4.2. Alternativa reproducible sin Git CLI

Importar el notebook desde su URL exacta en una carpeta personal de trabajo: Workspace → Import → URL.

[Notebook IPYNB del commit fijado](https://raw.githubusercontent.com/databricks-industry-solutions/lakehouse-industry-data-models/86ec898750bde396548c19b798237899a7b8cfd6/model-installer/data-model-installer.ipynb).

La importación de IPYNB desde URL está soportada: [importar y exportar notebooks](https://docs.databricks.com/aws/en/notebooks/notebook-export-import). Es suficiente para ejecutar este instalador porque incluye el generador y descarga el SQL; la copia Git puede conservarse para consulta. Si se mantiene una copia modificada del notebook, registrar esos cambios y conservar el original fijado.

**En ambas alternativas hay que configurar `source_ref` con el SHA.** El valor predeterminado del instalador es `main`; fijar el checkout no cambia ese valor. Con `local_install` vacío, el SQL se obtiene usando `source_ref`, no la revisión de la carpeta Git.

## 5. Estos valores producen exactamente el catálogo mallorca_hospitality

El notebook crea diez widgets visibles. Su introducción en Markdown todavía menciona nueve; prevalece el código de la celda `# === Widgets ... ===`.

| Nombre técnico | Etiqueta visible | Valor para el montaje inicial |
|---|---|---|
| `operation` | `1. operation` | `Install` |
| `model` | `2. industry` | `travel_hospitality` |
| `model_size` | `3. size` | `mvm` |
| `catalog_name` | `4. catalog (blank = industry name)` | `mallorca_hospitality` |
| `cataloging_style` | `5. cataloging style` | `One Catalog` |
| `catalog_prefix` | `6. catalog prefix (optional)` | vacío |
| `catalog_suffix` | `7. catalog suffix (optional)` | vacío |
| `local_install` | `8. local install (blank = pull from repo)` | vacío |
| `generate_samples` | `9. generate samples` | `Yes` |
| `sample_rows` | `10. sample rows` | `10` |

`CatalogResolver.resolve_catalog()` retorna literalmente el catálogo base en modo `One Catalog`. Los nombres resultantes son, por ejemplo, `mallorca_hospitality.reservation.reservation_booking` y `mallorca_hospitality.revenue.performance_actuals`. No aparecen prefijos automáticos en esta modalidad.

En una copia de trabajo, añadir esta celda **después** de la celda original de widgets:

~~~python
dbutils.widgets.text("source_ref", "86ec898750bde396548c19b798237899a7b8cfd6")
dbutils.widgets.dropdown("include_metrics", "false", ["false", "true"])
dbutils.widgets.dropdown("sample_llm", "false", ["false", "true"])
dbutils.widgets.text("sample_seed", "20260801")
dbutils.widgets.text("threads", "8")
dbutils.widgets.text("batch_size", "10")
dbutils.widgets.text("sample_threads", "4")
~~~

Los tres primeros parámetros fijan la revisión, omiten las métricas originales y desactivan llamadas LLM. La concurrencia 8/10/4 es una recomendación conservadora para el montaje; los valores originales son 32/20/8 y no se han medido en nuestro workspace.

**Detalle de código relevante:** cambiar solo `INSTALLER_DEFAULTS["sample_llm"]` no desactiva el LLM. `resolve_sample_config()` consulta `_wget("sample_llm", "true")` con un literal, no ese diccionario. El widget explícito evita la ambigüedad. La celda original ejecuta `dbutils.widgets.removeAll()`: si se vuelve a ejecutar, hay que ejecutar también la celda añadida y verificar de nuevo todos los valores.

## 6. Preparar el plan permite verificar el destino antes de lanzar la instalación

Primero ejecutar las celdas de widgets, seleccionar los valores anteriores y ejecutar las celdas de definiciones anteriores a la última celda de lanzamiento. La última celda contiene `main()` y es la que puede crear objetos y lanzar un job.

Comprobaciones previas sugeridas:

~~~python
from importlib.metadata import version
from databricks.sdk import WorkspaceClient

print("SDK:", version("databricks-sdk"))
w = WorkspaceClient()
print("Autenticación:", bool(w.current_user.me().id))
print("API de archivos:", hasattr(w, "files"))
spark.sql("SELECT current_user(), current_catalog(), current_schema()").show(truncate=False)
~~~

Después de cargar las funciones del notebook, pero **antes de ejecutar la celda que llama a `main()`**:

~~~python
cfg = resolve_config()
assert cfg["operation"] == "install"
assert cfg["industry"] == "travel_hospitality"
assert cfg["model_size"] == "mvm"
assert cfg["catalog"] == "mallorca_hospitality"
assert cfg["source_ref"] == "86ec898750bde396548c19b798237899a7b8cfd6"
assert cfg["local_install"] == ""
assert cfg["include_metrics"] is False
assert cfg["sample"]["enabled"] is True
assert cfg["sample"]["rows"] == 10
assert cfg["sample"]["llm"] is False

plan = build_plan(cfg)
assert cfg["resolved_version"] == "v2"
assert cfg["target_catalogs"] == ["mallorca_hospitality"]
print({phase: len(statements) for phase, statements in plan.items()})
assert not any(
    "vibe_travel_hospitality_v1" in sql
    for statements in plan.values() for sql in statements
)
~~~

`resolve_config()` y `build_plan()` leen parámetros/archivos, descargan SQL y preparan el plan; no ejecutan el DDL. Esto es una inspección propuesta, no un modo oficial de simulación del producto. No llamar a `main()`, `install()` o `setup_log_sink()` durante esa inspección si todavía no se quiere escribir.

Cuando se ejecute la última celda, el modo interactivo intentará crear o reutilizar un job y esperar su resultado. **Si el lanzamiento no está disponible, puede ejecutar la instalación directamente en el notebook**; una incidencia del lanzador no garantiza que no se produzcan escrituras.

El nombre de job generado no incluye el catálogo ni el commit: `dbx_vibe_installer_travel_hospitality_mvm_v2`. La lógica puede reutilizar y reinicializar un job con ese nombre. Antes de la primera ejecución, comprobar que no se comparte con otro montaje; una copia de trabajo puede adaptar el nombre de forma explícita si se necesita aislamiento operativo.

## 7. El instalador no ofrece un selector de tablas del MVM

El commit contiene 87 productos/tablas del MVM repartidos en nueve dominios: `channel`, `event`, `fnb`, `guest`, `inventory`, `loyalty`, `property`, `reservation` y `revenue`. `build_plan()` lee todos los SQL de `schemas/`; si se habilitan métricas, también todos los de `metrics/`. No hay widget de selección por dominio o entidad.

El [SQL de claves entre dominios](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/data-models/travel_hospitality/v2/mvm/schemas/travel_hospitality_cross_domain_foreign_keys_v2_mvm.sql) declara 359 restricciones y exige que estén instalados los nueve dominios. Instalar solo los archivos de Revenue o Reservation no garantiza un conjunto válido.

Opciones:

- **Recomendada para el evento:** MVM completo en catálogo aislado, muestras básicas, datos narrativos propios y dos vistas de consumo. Las identidades de agentes solo acceden a estas últimas.
- **Mínimo físico a medida:** extraer las entidades necesarias y la clausura de sus dependencias; adaptar claves, etiquetas y métricas al subconjunto. Es un artefacto derivado que hay que construir y validar; no es una opción nativa del instalador.
- **Modo local:** `local_install` admite la carpeta del modelo o su `model.json`, pero necesita los SQL hermanos en `schemas/`. Un `model.json` aislado no basta. Esta modalidad resuelve la versión como `local`; corresponde documentar por separado la revisión del contenido local.

La secuencia del instalador es catálogo → esquemas → retirada de claves cuando aplica → tablas → columnas cuando aplica → claves → etiquetas → métricas → otros SQL. La ejecución paralela incorpora reintentos; no elimina las dependencias lógicas.

## 8. El catálogo incrustado y CREATE OR REPLACE hacen peligrosa una reejecución

El [SQL de catálogo](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/data-models/travel_hospitality/v2/mvm/schemas/travel_hospitality_catalogs_v2_mvm.sql) usa `vibe_travel_hospitality_v1`, aunque el directorio sea `v2`. El instalador detecta ese token y lo reescribe al destino indicado. Ejecutar directamente los archivos originales sin esa transformación puede apuntar al catálogo incrustado.

Las tablas se crean mediante `CREATE OR REPLACE TABLE`. Una instalación posterior puede sustituir datos y objetos del montaje anterior; el README también avisa de que no es un mecanismo de migraciones que conserve información.

Por tanto:

1. Usar un catálogo aislado que no contenga otras tablas.
2. Instalar y validar antes de cargar el seed propio del evento.
3. Conservar el seed como paso reproducible separado.
4. No volver a ejecutar todo el notebook para corregir solo una vista o una fila; aplicar la corrección concreta.
5. No usar `operation=Uninstall` como un paso rutinario de la guía de preparación.

## 9. Las muestras prueban estructura; el relato necesita datos propios

El generador lee las tablas del catálogo instalado a través de `information_schema`, excluyendo vistas y esquemas internos. **No limita su alcance a una lista cerrada de las 87 tablas del repositorio**: podría poblar otras tablas visibles del catálogo. De ahí la necesidad de un catálogo dedicado.

La interfaz ofrece 5, 10, 20, 50 o 100 filas por tabla. El motor acepta otros enteros positivos si se proporcionan como parámetro, pero eso no demuestra capacidad o rendimiento para volúmenes mayores.

Aporta:

- Generación previa de claves y selección de referencias entre tablas.
- Comprobación en memoria de unicidad de claves, referencias y nulos obligatorios antes de escribir.
- Semilla explícita para los valores sintéticos.
- Escritura respetando el esquema instalado y reintento por tabla.

No aporta por sí solo:

- Coherencia económica entre habitaciones vendidas, disponibles, ocupación, ADR, RevPAR e ingresos.
- Una historia de demanda, cancelaciones y políticas coherente para noviembre de 2026.
- Garantía de correspondencia entre reserva, huésped y hotel según el relato.
- Validación global de todos los datos previamente existentes.
- Escritura atómica de todas las tablas.

La generación temporal genérica parte de 2024 y utiliza un intervalo de 730 días; hay que reemplazar o complementar esos datos para el evento. El LLM, habilitado por defecto, aporta textos de ejemplo mediante endpoints; añade permisos, coste y variabilidad. Con `sample_llm=false` se evita esa dependencia.

`write_entity()` escribe con modo `append`. Ejecutar de nuevo solo el generador puede duplicar claves; su comprobación opera sobre el lote generado en memoria, no sobre todas las filas que ya están guardadas. Reejecutar el instalador entero, por el contrario, puede sustituir primero las tablas. Son riesgos distintos.

Para este montaje se plantea usar las diez filas como referencias iniciales y añadir posteriormente un seed propio: reservas/tarifas/políticas identificables y 42 observaciones diarias de rendimiento para tres propiedades existentes entre el 16 y el 29 de noviembre. Este seed no forma parte del repositorio revisado y necesita su propia validación de relaciones y métricas.

## 10. El estado del job no sustituye las comprobaciones de datos

Comportamientos encontrados por lectura de código, **no incidencias reproducidas en nuestro entorno**:

| Hallazgo | Consecuencia y comprobación |
|---|---|
| La cabecera indica nueve widgets; el código crea diez. | Usar los nombres técnicos de esta nota. |
| `source_ref` es `main` por defecto. | Verificar SHA en la configuración resuelta aunque la carpeta Git esté fijada. |
| `sample_llm` usa un valor literal en `resolve_sample_config()`. | Verificar `cfg["sample"]["llm"] is False`. |
| Los fallos solo de métricas producen `INSTALLED_WITH_WARNINGS` y pueden no marcar el job como fallido. | Leer resumen, errores y objetos creados; no aceptar únicamente la marca verde del job. |
| Las escrituras de muestras pueden fallar parcialmente; se omiten descendientes de tablas fallidas. | Exigir cero tablas fallidas/omitidas y comprobar filas reales. El resumen final puede contener `SUCCESS` y fallos de muestras. |
| Logs y registro usan operaciones de mejor esfuerzo. | Confirmar archivos y manifiestos; un éxito del DDL no garantiza persistencia del log. |
| El job se identifica sin catálogo ni SHA. | Evitar reutilización inadvertida entre montajes. |
| Fallar el lanzamiento puede activar instalación local. | No considerar una incidencia de Jobs como freno de ejecución. |
| Hay reintentos por saturación de UC y errores de metadatos. | Distinguirlos de límites de llamadas a IA que se mostrarán después en Gateway. |

Comprobaciones de salida sugeridas:

~~~sql
SELECT table_schema, COUNT(*) AS tablas
FROM mallorca_hospitality.information_schema.tables
WHERE table_type = 'MANAGED'
  AND table_schema IN (
    'channel','event','fnb','guest','inventory',
    'loyalty','property','reservation','revenue'
  )
GROUP BY table_schema
ORDER BY table_schema;

SELECT COUNT(*) AS reservas
FROM mallorca_hospitality.reservation.reservation_booking;

SELECT COUNT(*) AS filas_rendimiento
FROM mallorca_hospitality.revenue.performance_actuals;
~~~

La consulta de inventario debe adaptarse si el entorno informa otro `table_type` para las tablas físicas; puede comprobarse antes agrupando por `table_type`. El objetivo es verificar las 87 tablas del modelo y sus nueve dominios, no contar vistas o tablas internas. Diez filas por tabla solo es la expectativa inicial si todas las escrituras terminan correctamente.

Revisar también:

- Cero fallos estructurales en el resumen.
- Cero fallos de muestras y tablas omitidas.
- Referencias, duplicados y nulos en las entidades que utilizará el seed.
- Fechas y coherencia de los indicadores del relato una vez cargado ese seed.
- Ausencia de las metric views originales si se eligió `include_metrics=false`.
- Archivos bajo `/Volumes/mallorca_hospitality/_install/logs/`.
- Registro de `model.json` bajo `/Volumes/mallorca_hospitality/_metamodel/vol_root/`, con subruta según negocio, versión y alcance.

El criterio de aceptación es un catálogo reproducible con las entidades, relaciones y datos requeridos por la demo. La configuración de MCP, los permisos finales de los asistentes y las políticas de Unity Gateway requieren su propia preparación y prueba.
