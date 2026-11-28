# Databricks · Misma base para extender la sesión

Databricks no añade una tercera demo de creación al recorrido principal solicitado. Queda preparado para consultar el mismo snapshot en una tabla Delta gobernada por Unity Catalog.

1. Configurar el `.env` raíz con un SQL warehouse.
2. Revisar el plan de `demo.py sync --target databricks` y cargar con `--apply`.
3. Ejecutar `demo.py verify --targets snowflake,fabric,databricks`.
4. En el editor SQL, consultar la tabla y el run_id del manifiesto:

```sql
-- Sustituir catálogo/esquema y enlazar :run_id como parámetro del editor.
SELECT day_number, hqla, total_net_cash_outflows, lcr, source_timestamp
FROM catalogo.esquema.liquidity_demo_snapshot
WHERE run_id = :run_id
ORDER BY day_number;
```

```sql
SELECT COUNT(*) AS filas,
       COUNT(DISTINCT day_number) AS dias,
       MIN(lcr) AS cobertura_minima,
       SUM(CASE WHEN lcr < 1.20 THEN 1 ELSE 0 END) AS dias_bajo_objetivo
FROM catalogo.esquema.liquidity_demo_snapshot
WHERE run_id = :run_id;
```

El mínimo y el recuento son comparables con los del mismo horizonte en Power BI. No sumar `lcr` ni HQLA entre días. Una futura Databricks App puede consumir esta tabla, pero no se incluye un despliegue de Apps/Lakebase en este recorrido actualizado.
