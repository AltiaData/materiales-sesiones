# Revisión del proyecto Snowflake de partida

Origen local: `C:\Repos\sfguide-liquidity-risk-agent`. La revisión fue de solo lectura. [Manifiesto de procedencia](source-manifest.json) identifica el commit de HEAD y las huellas de los ficheros revisados; las huellas corresponden a la copia de trabajo, que puede contener modificaciones sobre ese commit.

| Evidencia | Conclusión para este repositorio |
|---|---|
| `scripts/setup.sql`, DDL de `PRESENTATION.LCR`; `demo/sql/08_consultas_demo.sql`, consultas de base | El conjunto publicado para la proyección tiene día, HQLA, denominador, LCR y timestamp. El kit parte de esta tabla, no necesita volver a generar datos. |
| DDL y consultas que filtran `MAX(CREATED_TIMESTAMP)` | El día por sí solo no identifica una fila. Se fija una ejecución y después se conserva su timestamp en todas las experiencias. |
| DDL de `PRESENTATION.WHAT_IF_LCR` y consulta de comparación base/escenarios | Los escenarios originales tienen `WHAT_IF_ID` y ejecuciones propias. No debe suponerse igualdad de sus timestamps con los de la base. |
| `notebooks/prod_calculations.py`, función `run_netting` | El código suma los importes de entradas y salidas y toma el valor absoluto. La interpretación depende de los signos de la fuente; este kit no lo transforma ni lo presenta como validación regulatoria de LCR. |
| `prod_calculations.py`, parámetro `decay=0.99`; recorrido de generación original | La proyección depende de parámetros de generación. Recalcular con otro valor no sería replicar la ejecución publicada. Se transportan los resultados originales. |
| `altia-liquidity/server/app.py` y recorrido de demo | Existe una experiencia local que consulta Snowflake. La nueva entrega reutiliza el caso de negocio y el dato, pero la persistencia de la nueva app se prepara para Fabric Apps. |

Los tipos fuente son `TIMESTAMP_NTZ(9)`, `NUMBER(38,0)` para día, `NUMBER(38,2)` para el denominador, `NUMBER(38,10)` para HQLA y `NUMBER(38,12)` para LCR. El contrato conserva las escalas. El timestamp se exporta como texto de 29 caracteres para evitar perder nanosegundos o asignar una zona horaria que la fuente no tiene.

## Alcance de «los mismos datos»

Se replica **la misma proyección base publicada**, con un horizonte configurable de 1 a 150 días. No se replica toda la base RAW ni se porta la lógica Snowpark de generación a los otros motores. Esto permite comparar las tres ubicaciones sin introducir diferencias de cálculo entre plataformas.

La nueva app crea sensibilidades uniformes sobre esa proyección. No invoca los notebooks originales ni presenta esos escenarios como equivalentes a `WHAT_IF_LCR`. Los supuestos, fórmula, ejecución y propietario quedan registrados por separado.

La revisión inicial fue estática y no ejecutó `setup.sql`, notebooks ni DDL del proyecto de origen. El 22/11/2026 se realizaron consultas de solo lectura en Snowflake y se cargaron las réplicas de demo; véase `VALIDACION.md`. No se modificó el repositorio ni las tablas de origen.
