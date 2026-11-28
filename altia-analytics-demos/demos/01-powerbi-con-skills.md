# Demo 1 · Cambia nuestra forma de desarrollar

## Qué se demuestra

Una especificación de negocio y unos resultados de aceptación guían a la IA para construir un informe Power BI sobre los datos ya publicados en Snowflake. Se inspeccionan la consulta, las medidas y la evidencia; no se mide éxito por generar una pantalla vistosa.

Antes del directo: conexiones comprobadas, snapshot exportado y conciliado, `powerbi-config` ejecutado y plugin oficial instalado. La instalación y la autenticación se hacen durante el ensayo, no se consumen minutos del webinar en ellas.

## Herramientas oficiales

Marketplace `microsoft/skills-for-fabric`; plugin `powerbi-authoring@fabric-collection`. Verifica las skills reales con `/skills`. La documentación incluye `semantic-model-authoring` y herramientas de autoría de informes PBIR/PBIP; los nombres concretos del bundle pueden evolucionar. No registrar otro MCP redundante si el plugin ya lo añade.

## Brief del informe

| Elemento | Definición |
|---|---|
| Audiencia | Responsable de tesorería que revisa una proyección sintética |
| Pregunta | Qué cobertura tiene la ejecución y cuántos días quedan bajo el objetivo ilustrativo |
| Origen | Snowflake PRESENTATION.LCR, timestamp exacto de `parameters.json` |
| Tabla | `Forecast`, columnas definidas en `Forecast.configured.pq` |
| Página 1 | Curva por día, mínima del horizonte, días bajo objetivo, objetivo y contexto de ejecución |
| Página 2 | Tabla de contraste: día, HQLA, denominador y cobertura; trazabilidad de origen |
| Filtros | Rango de días; ejecución única fija durante el ensayo |
| Agregación | Ratio y stocks no aditivos en el tiempo; día sin suma automática |
| Diseño | Tema ALTIA, fondo blanco, azul #184BFF, texto #132153; tipografía disponible Segoe UI |
| Transparencia | Etiquetas visibles de datos sintéticos y objetivo ilustrativo |
| Salida | PBIP/PBIR editable, modelo de Import y registro de pruebas DAX |

## Prompt 1: explorar y especificar

```text
Usa las skills oficiales Microsoft del plugin powerbi-authoring para preparar un informe
de liquidez. Lee AGENTS.md, contracts/liquidity-demo.json y este brief.
Revisa artifacts/powerbi/parameters.json y expected-metrics.json sin abrir secretos.
Inspecciona la fuente Snowflake configurada o el modelo de Desktop preparado.
Confirma columnas, grano, tipos y timestamp antes de crear contenido.
Propón el modelo Forecast y las dos páginas indicadas. Conserva las columnas *_text.
No generes datos ni recalcules las reglas originales. Si no puedes consultar el origen,
detente indicando qué acceso falta, sin sustituirlo por una muestra.
```

## Prompt 2: implementar el informe

```text
Con las skills oficiales de modelo semántico y autoría PBIR, crea el PBIP en
powerbi/output/LiquidityDemo. Usa artifacts/powerbi/Forecast.configured.pq para Forecast.
Guarda parámetros no secretos; autentica Snowflake mediante el conector de Desktop.
Implementa primero las columnas calculadas de powerbi/columns.dax para recuperar los
importes exactos desde *_text como decimal fijo. Después implementa powerbi/measures.dax,
crea Objective con el objetivo de expected-metrics.json
y asigna formatos explícitos. No sumar ratios ni stocks entre días.
Crea las dos páginas del brief con powerbi/altia-theme.json.
Haz visibles ejecución, horizonte y el carácter sintético. Ejecuta las consultas de
powerbi/acceptance.dax por separado y compara con expected-metrics.json.
Comprueba también un día, varios días y selección sin filas. Guarda la evidencia.
Valida PBIR y revisa visualmente el informe con las herramientas oficiales disponibles.
No publiques todavía; deja el resultado local inspeccionable.
```

## Prompt 3: comprobar y publicar en el workspace de demo

```text
Revisa las diferencias del PBIP y las pruebas registradas. Publica la versión validada
en el workspace de demo identificado en la configuración pública de Fabric.
Comprueba la conexión Snowflake del servicio, actualiza el modelo y repite las métricas
de aceptación. Devuelve report ID y semantic model ID, sin credenciales.
No publiques si hay discrepancias con el snapshot o si no se ha comprobado el informe.
```

Registra el semantic model ID en `.env` raíz; el ID del informe no sirve como sustituto.

## Recorrido breve de directo (3–4 minutos orientativos)

1. Mostrar contrato y ejecución base (30 s).
2. Pedir al agente una modificación acotada de medida o visual dentro del PBIP ensayado (60–90 s).
3. Mostrar la diferencia en código y ejecutar las pruebas de aceptación (60 s).
4. Abrir el informe validado y enseñar qué ocurre al seleccionar varios días (45 s).

Crear todo el informe desde cero puede requerir más tiempo y autenticación. Si se usa una grabación del ensayo, identificarla. No atribuir al informe publicado un cambio que solo existe localmente.

## Aceptación

- Filas, días y timestamp coinciden con el snapshot.
- Cobertura mínima y días bajo objetivo coinciden con los valores calculados fuera del DAX generado.
- Cobertura puntual queda vacía al seleccionar varios días; no muestra una suma.
- Sin datos se muestra vacío/estado explícito, no un 0 % ficticio.
- Se conserva la procedencia Snowflake y el formato de ratio.
- El archivo es editable y las credenciales no están dentro del PBIP.
