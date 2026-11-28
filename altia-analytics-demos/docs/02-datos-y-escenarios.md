# Datos idénticos y escenarios separados

## Ejecución base

El esquema revisado en `scripts/setup.sql` define HQLA como NUMBER(38,10), denominador como NUMBER(38,2), LCR como NUMBER(38,12) y CREATED_TIMESTAMP como TIMESTAMP_NTZ(9). Esos tipos se conservan en la copia analítica. El timestamp se transporta como texto de 29 caracteres para no perder nanosegundos ni añadir una zona horaria inexistente.

El snapshot contiene los días 1..N de **una** ejecución, con N=30 por defecto y máximo 150. Se rechazan huecos, duplicados, nulos, valores no finitos, denominadores no positivos y discrepancias entre LCR e importes mayores de 1e-12, salvo igualdad exacta con el cociente redondeado half-up a ocho decimales cuando HQLA es representable en céntimos. El notebook fuente divide importes de escala 2 antes de almacenar el resultado en escala 12; los 30 registros leídos el 22/11/2026 siguen este redondeo. Se conserva el LCR almacenado y la comparación entre réplicas sigue siendo exacta. Véanse las [reglas de división de Snowflake](https://docs.snowflake.com/en/sql-reference/operators-arithmetic#division). No se redondea silenciosamente un valor que no cabe en el tipo declarado.

`run_id` es una identificación estable derivada del origen y las filas canónicas. `canonical_sha256` cubre todos los valores; `csv_sha256` detecta alteraciones del archivo. Son huellas de integridad local, no firmas digitales ni una certificación de negocio.

La verificación vuelve a leer el origen Snowflake con el timestamp del manifiesto, y las réplicas por run_id. Compara las filas completas después de normalizar los decimales a las escalas originales. Las métricas de resumen no sustituyen esta comparación.

No se crean claves supuestamente enforced en Warehouse. Ejecutar las cargas de manera secuencial. Si dos operadores insertan simultáneamente puede haber duplicados: la verificación fallará y la limpieza deberá hacerse de forma explícita sobre la tabla de demo, nunca sobre la fuente.

## Power BI

Para el ensayo se propone Import, conectado al origen Snowflake y filtrado al timestamp fijado. El informe no depende de la réplica Fabric. La consulta mantiene valores numéricos para medidas y columnas de texto `hqla_text`, `outflows_text`, `lcr_text` para conservar los decimales fuente sin pasar por coma flotante en la aplicación.

Power BI no es un almacén DECIMAL(38,s) equivalente. La conciliación exacta se hace entre motores y CSV. Las medidas de Power BI se comparan con tolerancia explícita de 1e-10 en ratio; la app usa la representación textual del ratio para el cálculo de sensibilidad.

El archivo `powerbi-config` materializa parámetros no secretos. El `.env` no se carga desde Power Query. Cambiar el snapshot exige regenerar esos parámetros, actualizar/publicar el modelo, actualizar el contexto de la app y repetir las verificaciones.

El contexto incluye `lcrSha256`, calculado sobre líneas `día|ratio_con_12_decimales` ordenadas por día. Antes de habilitar escenarios, la app vuelve a calcular esta huella desde las columnas textuales del modelo y exige coincidencia, además de comprobar ejecución, timestamp y horizonte. Así detecta una curva alterada aunque mantenga el identificador original. El contexto debe proceder de la extracción verificada; esta comprobación de integridad no sustituye los permisos del modelo.

## Escenario nuevo

Se registran **supuestos**, no resultados regulatorios:

`ratio_sensible = ratio_base × (10000 + hqlaBps) / (10000 + outflowBps)`

500 basis points en el factor significa +5 % sobre HQLA; 0 significa mantenerlo constante. No son puntos porcentuales que se sumen al LCR. El objetivo se expresa también como ratio: 12000 bps = 1,20 = 120 %.

En un fixture independiente: 1,10 × 1,05 = 1,155 = 115,5 %. La brecha respecto a 120 % es −4,5 puntos porcentuales. Es un caso de aceptación, no un resultado observado en tu cuenta.

La feature usa enteros BigInt y escala fija de 12 decimales. Redondea half-up después de dividir. Los factores admitidos son −50 %..+200 %; el horizonte debe existir en la base. Estos son límites didácticos del formulario.

Los escenarios de la app son registros inmutables de creación/lectura por propietario. La clave UUID se conserva durante el reintento de un mismo envío para evitar duplicados. La pantalla verifica mediante una lectura que la escritura existe. No usa `localStorage` como evidencia de persistencia ni `upsert` como una supuesta transacción.

El UUID, el propietario, la versión de fórmula, los supuestos y la referencia de base se conservan. No hay workflow de aprobación, historial transaccional multiusuario ni ejecución de órdenes. Una integración que permita editar escenarios deberá añadir control de concurrencia y reglas de transición en el backend.

Las políticas de propietario deben probarse en el backend con dos usuarios. La comprobación local solo cubre el código cliente y la definición de la política; no demuestra su aplicación en un tenant. Los supuestos guardados son aportaciones del usuario y no se tratan como resultados financieros certificados.
