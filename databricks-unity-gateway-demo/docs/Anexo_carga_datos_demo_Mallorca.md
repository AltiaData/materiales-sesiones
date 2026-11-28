# Carga reproducible de los datos de Mallorca

Este notebook añade el escenario de la sección 5 de la guía a **`mallorca_hospitality`**: 6 políticas, 6 planes, **444 reservas Revenue**, 2 reservas de Atención y 42 observaciones diarias. Conserva las tablas del modelo y utiliza `MERGE` exclusivamente sobre IDs y marcadores propios. Estos recuentos corresponden a MBM; las muestras iniciales permanecen en las tablas y se excluyen mediante los filtros de las vistas.

| Periodo de captación | Reservas | Valor reservado |
|---|---:|---:|
| 16–22 noviembre 2026 | 220 | 132.000 EUR |
| 23–29 noviembre 2026 | 224 | 134.400 EUR |

**Ejecutar después del instalador y antes de crear las vistas de la guía.** Copiar las tres celdas siguientes a un notebook Python, en orden. La identidad necesita lectura de las referencias, modificación de las cuatro tablas de destino y creación/uso de tablas en `demo_public`.

Los nombres de hotel y canal son etiquetas ficticias persistidas en mapeos; reutilizan IDs existentes para mantener referencias. No se modifican los maestros originales ni se utilizan sus atributos sintéticos para describir los hoteles del relato. Los importes del escenario son EUR; las relaciones monetarias adicionales del modelo se dejan nulas.

La carga se detiene ante IDs ocupados por registros ajenos, mapeos incompatibles, duplicados, columnas inesperadamente ausentes, tipos distintos o campos obligatorios sin valor. No elimina filas para resolver conflictos. Los MERGE son transacciones individuales: si hay una interrupción, corregir su causa y repetir las tres celdas; los mapeos ya persistidos se reutilizan. Evitar ejecuciones simultáneas.

## Celda 1. Construir el escenario determinista en memoria

Esta celda no accede a Spark ni escribe datos.

~~~python
from datetime import date, datetime, timedelta
from decimal import Decimal

CATALOG = "mallorca_hospitality"
MARKER = "MBM_DEMO"
BASE = 900_000_000
STAMP = datetime(2026, 11, 16, 8, 0, 0)
START = date(2026, 11, 16)
HOTELS = ("Hotel Bahía", "Hotel Tramuntana", "Hotel Llevant")
CHANNELS = ("Directo", "OTA")
# Hotel, canal, reservas semana 16/11, reservas semana 23/11.
TARGETS = (
    (0, 0, 40, 50), (0, 1, 60, 45),
    (1, 0, 30, 33), (1, 1, 40, 40),
    (2, 0, 20, 20), (2, 1, 30, 36),
)
PK = {
    "reservation.cancellation_policy": "cancellation_policy_id",
    "reservation.reservation_rate_plan": "reservation_rate_plan_id",
    "reservation.reservation_booking": "reservation_booking_id",
    "revenue.performance_actuals": "performance_actuals_id",
}
# FKs adicionales del commit fijado: sin inventar referencias.
NULL_FKS = {
    "reservation.cancellation_policy": ("seasonal_calendar_id",),
    "reservation.reservation_rate_plan": (
        "market_segment_id", "revenue_rate_plan_id",
        "seasonal_calendar_id", "segment_id",
    ),
    "reservation.reservation_booking": (
        "allotment_id", "corporate_account_id", "currency_id", "event_booking_id",
        "group_block_id", "room_type_id", "market_segment_id", "member_id",
        "negotiated_rate_id", "profile_id", "segment_id", "travel_agent_id",
    ),
    "revenue.performance_actuals": (
        "channel_id", "demand_forecast_id", "hierarchy_id", "fnb_outlet_id",
        "revenue_center_id", "seasonal_calendar_id",
    ),
}
DECIMALS = {
    "modification_fee", "deposit_percentage", "penalty_percentage",
    "average_daily_rate", "total_room_revenue", "adr", "revpar",
    "occupancy_rate", "total_property_revenue",
}
BOOLEANS = {
    "allows_modification", "is_non_refundable", "deposit_required",
    "channel_direct_flag", "channel_ota_flag", "is_reconciled",
}

def expected_type(column):
    if column.endswith("_id"):
        return "bigint"
    if column in DECIMALS:
        return "decimal(18,2)"
    if column in BOOLEANS:
        return "boolean"
    if column.endswith("_timestamp"):
        return "timestamp"
    if column.endswith("_date"):
        return "date"
    return "string"

def build_demo(property_ids, source_ids):
    assert len(property_ids) == len(set(property_ids)) == 3
    assert len(source_ids) == len(set(source_ids)) == 2
    data = {name: [] for name in PK}

    def add(table, values):
        values.update({key: None for key in NULL_FKS[table]})
        data[table].append(values)

    for hotel_index, property_id in enumerate(property_ids):
        for kind in (0, 1):
            flexible = kind == 0
            code = "FLEX" if flexible else "NRF"
            policy_id = BASE + 100 + hotel_index * 10 + kind
            plan_id = BASE + 200 + hotel_index * 10 + kind
            terms = (
                "ESCENARIO FICTICIO EN EUR. Se permite solicitar cambio de fechas "
                "con comisión de modificación de 0 EUR. Disponibilidad y diferencia "
                "de tarifa pendientes de consulta. No se confirma ningún cambio. "
                "Cancelación gratuita hasta 48 horas antes de la llegada."
                if flexible else
                "ESCENARIO FICTICIO EN EUR. Tarifa no reembolsable. Esta tarifa "
                "de ejemplo no permite modificaciones. Cualquier excepción "
                "requiere revisión del hotel. No se confirma ningún cambio."
            )
            add("reservation.cancellation_policy", {
                "cancellation_policy_id": policy_id,
                "property_id": property_id,
                "policy_code": f"MBM_H{hotel_index + 1}_{code}",
                "policy_name": f"Demo {HOTELS[hotel_index]} {code}",
                "policy_status": "active",
                "policy_tier": "flexible" if flexible else "non_refundable",
                "effective_start_date": date(2026, 11, 1),
                "effective_end_date": date(2026, 12, 31),
                "allows_modification": flexible,
                "modification_fee": Decimal("0.00") if flexible else None,
                "is_non_refundable": not flexible,
                "free_cancellation_window_hours": "48" if flexible else None,
                "deposit_required": not flexible,
                "deposit_percentage": Decimal("0.00") if flexible else Decimal("100.00"),
                "penalty_type": "first_night" if flexible else "full_stay",
                "guest_facing_summary": terms,
                "policy_description": terms,
                "legal_terms_text": "Texto ficticio para demostración, sin aplicación contractual.",
                "source_system_code": MARKER,
                "created_timestamp": STAMP,
                "last_modified_timestamp": STAMP,
            })
            add("reservation.reservation_rate_plan", {
                "reservation_rate_plan_id": plan_id,
                "cancellation_policy_id": policy_id,
                "property_id": property_id,
                "rate_plan_code": f"MBM_H{hotel_index + 1}_{code}",
                "rate_plan_name": f"Demo {HOTELS[hotel_index]} {code}",
                "rate_plan_status": "active",
                "effective_start_date": date(2026, 11, 1),
                "effective_end_date": date(2026, 12, 31),
                "channel_direct_flag": True,
                "channel_ota_flag": True,
                "minimum_length_of_stay": "1",
                "maximum_length_of_stay": "30",
                "terms_and_conditions": terms,
                "source_system_code": MARKER,
                "created_timestamp": STAMP,
                "last_modified_timestamp": STAMP,
            })

    def booking(key, confirmation, hotel_index, channel_index, booked, arrival, kind):
        add("reservation.reservation_booking", {
            "reservation_booking_id": key,
            "confirmation_number": confirmation,
            "property_id": property_ids[hotel_index],
            "booking_source_id": source_ids[channel_index],
            "cancellation_policy_id": BASE + 100 + hotel_index * 10 + kind,
            "reservation_rate_plan_id": BASE + 200 + hotel_index * 10 + kind,
            "booking_date": booked,
            "booking_status": "Confirmed",
            "arrival_date": arrival,
            "departure_date": arrival + timedelta(days=3),
            "length_of_stay": "3",
            "number_of_rooms": "1",
            "number_of_adults": "2",
            "number_of_children": "0",
            "average_daily_rate": Decimal("200.00"),
            "total_room_revenue": Decimal("600.00"),
            "created_timestamp": datetime.combine(booked, datetime.min.time()),
            "updated_timestamp": datetime.combine(booked, datetime.min.time()),
        })

    sequence = 0
    for hotel_index, channel_index, previous, current in TARGETS:
        for week_index, quantity in enumerate((previous, current)):
            for n in range(quantity):
                sequence += 1
                booked = START + timedelta(days=7 * week_index + n % 7)
                arrival = date(2026, 12, 10) + timedelta(days=n % 7)
                booking(BASE + 10_000 + sequence, f"MBM-REV-{sequence:04d}",
                        hotel_index, channel_index, booked, arrival, kind=0)

    for kind in (0, 1):
        booking(BASE + 20_001 + kind, f"MBM-ATT-{kind + 1:04d}",
                0, 0, date(2026, 11, 29), date(2026, 12, 15), kind)

    for hotel_index, property_id in enumerate(property_ids):
        for day_index in range(14):
            sold = (80 if day_index < 7 else 70) if hotel_index == 0 else (75 if hotel_index == 1 else 60)
            revenue = Decimal(sold * 200).quantize(Decimal("0.01"))
            add("revenue.performance_actuals", {
                "performance_actuals_id": BASE + 30_001 + hotel_index * 100 + day_index,
                "property_id": property_id,
                "performance_date": START + timedelta(days=day_index),
                "currency_code": "EUR",
                "rooms_available": "100",
                "rooms_sold": str(sold),
                "rooms_complimentary": "0",
                "rooms_out_of_order": "0",
                "adr": Decimal("200.00"),
                "revpar": (revenue / 100).quantize(Decimal("0.01")),
                "occupancy_rate": (Decimal(sold) / 100).quantize(Decimal("0.01")),
                "total_room_revenue": revenue,
                "total_property_revenue": revenue,
                "record_status": "actual",
                "is_reconciled": True,
                "source_system_code": MARKER,
                "created_timestamp": STAMP,
                "updated_timestamp": STAMP,
            })

    assert sequence == 444
    assert [len(data[t]) for t in PK] == [6, 6, 446, 42]
    for table, rows in data.items():
        assert len({r[PK[table]] for r in rows}) == len(rows)
    return data
~~~

Las reservas captadas tienen estancias futuras. El rendimiento del 16–29 de noviembre se genera por separado: no se deduce ni se reparte a partir de esas reservas. La marca `is_reconciled` corresponde exclusivamente al escenario ficticio, no a una conciliación real.

## Celda 2. Resolver mapeos y validar todo antes de escribir

Esta celda lee tablas y prepara DataFrames de sesión; todavía no modifica tablas persistentes. Si existe un mapeo anterior, lo conserva. Si está incompleto, añade únicamente etiquetas pendientes con IDs existentes libres.

~~~python
from pyspark.sql import functions as F, types as T
import re

def q(identifier):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", identifier):
        raise ValueError(f"Identificador no autorizado: {identifier!r}")
    return chr(96) + identifier + chr(96)

def fq(table):
    return ".".join(q(part) for part in (CATALOG + "." + table).split("."))

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def schema_for(table, columns, mapping=False):
    if spark.catalog.tableExists(CATALOG + "." + table):
        schema = spark.table(CATALOG + "." + table).schema
    elif mapping:
        schema = T.StructType([
            T.StructField(c, T.LongType() if c.endswith("_id") else T.StringType(), False)
            for c in columns
        ])
    else:
        raise RuntimeError(f"Falta {CATALOG}.{table}; ejecutar primero el instalador.")
    fields = {field.name: field for field in schema.fields}
    missing = sorted(set(columns) - set(fields))
    require(not missing, f"{table}: faltan columnas: {missing}")
    for column in columns:
        actual = fields[column].dataType.simpleString()
        require(actual == expected_type(column),
                f"{table}.{column}: tipo {actual}; se esperaba {expected_type(column)}.")
    omitted_required = [f.name for f in schema.fields if not f.nullable and f.name not in columns]
    require(not omitted_required,
            f"{table}: campos NOT NULL omitidos: {omitted_required}. Adaptar explícitamente el seed.")
    return T.StructType([fields[c] for c in columns])

def resolve_mapping(table, key, label, labels, parent_table):
    columns = (key, label, "source_system_code")
    schema_for(table, columns, mapping=True)
    existing = []
    if spark.catalog.tableExists(CATALOG + "." + table):
        existing = spark.table(CATALOG + "." + table).select(*columns).limit(len(labels) + 1).collect()
    require(len(existing) <= len(labels), f"{table}: hay filas ajenas o duplicadas.")
    require(all(r["source_system_code"] == MARKER and r[label] in labels and r[key] is not None
                for r in existing), f"{table}: contiene un mapeo ajeno a MBM; no se sobrescribirá.")
    require(len({r[key] for r in existing}) == len(existing)
            and len({r[label] for r in existing}) == len(existing),
            f"{table}: IDs o etiquetas duplicados.")
    mapping = {r[label]: r[key] for r in existing}
    parent = spark.table(CATALOG + "." + parent_table)
    require(key in parent.columns, f"{parent_table}: falta {key}.")
    candidates = [
        r[key] for r in parent.select(key).where(F.col(key).isNotNull())
        .distinct().orderBy(key).limit(len(labels) + len(existing)).collect()
    ]
    for name in labels:
        if name not in mapping:
            free = [key_value for key_value in candidates if key_value not in mapping.values()]
            require(bool(free), f"{parent_table}: no hay suficientes IDs existentes para {labels}.")
            mapping[name] = free[0]
    selected = [mapping[name] for name in labels]
    found = parent.where(F.col(key).isin(selected)).groupBy(key).count().collect()
    require({r[key] for r in found} == set(selected) and all(r["count"] == 1 for r in found),
            f"{parent_table}: referencias desaparecidas o IDs duplicados; revisar el maestro.")
    rows = [{key: mapping[name], label: name, "source_system_code": MARKER} for name in labels]
    return selected, rows

property_ids, hotel_rows = resolve_mapping(
    "demo_public.hotel_map", "property_id", "hotel", HOTELS, "property.property"
)
source_ids, channel_rows = resolve_mapping(
    "demo_public.channel_map", "booking_source_id", "canal", CHANNELS, "channel.booking_source"
)
data = build_demo(property_ids, source_ids)
data = {
    "demo_public.hotel_map": hotel_rows,
    "demo_public.channel_map": channel_rows,
    **data,
}
keys = {"demo_public.hotel_map": "property_id",
        "demo_public.channel_map": "booking_source_id", **PK}
identity_columns = {
    "demo_public.hotel_map": ("hotel",),
    "demo_public.channel_map": ("canal",),
    "reservation.cancellation_policy": ("policy_code", "property_id"),
    "reservation.reservation_rate_plan": ("rate_plan_code", "property_id", "cancellation_policy_id"),
    "reservation.reservation_booking": (
        "confirmation_number", "property_id", "booking_source_id",
        "reservation_rate_plan_id", "cancellation_policy_id",
    ),
    "revenue.performance_actuals": ("property_id", "performance_date", "currency_code"),
}

def owner_filter(table):
    if table == "reservation.reservation_booking":
        return F.col("confirmation_number").startswith("MBM-")
    return F.col("source_system_code") == MARKER

def prepare(table, rows):
    columns = list(rows[0])
    require(all(set(row) == set(columns) for row in rows), f"{table}: filas con columnas distintas.")
    schema = schema_for(table, columns, mapping=table.startswith("demo_public."))
    for field in schema.fields:
        require(field.nullable or all(row[field.name] is not None for row in rows),
                f"{table}.{field.name}: NOT NULL sin valor. No se escribirá la carga.")
    frame = spark.createDataFrame(
        [tuple(row[c] for c in columns) for row in rows], schema=schema
    )
    return frame

def check_collisions(table, incoming):
    if not spark.catalog.tableExists(CATALOG + "." + table):
        return
    key = keys[table]
    ids = [r[key] for r in data[table]]
    target = spark.table(CATALOG + "." + table)
    relevant = target.where(F.col(key).isin(ids) | owner_filter(table))
    require(not relevant.groupBy(key).count().where(F.col("count") != 1).limit(1).collect(),
            f"{table}: hay PK duplicadas en el ámbito de la demo.")
    require(not relevant.where(F.col(key).isNull() | ~F.col(key).isin(ids)).limit(1).collect(),
            f"{table}: existen filas MBM fuera del seed actual; revisar sin borrarlas automáticamente.")
    marker = "confirmation_number" if table == "reservation.reservation_booking" else "source_system_code"
    compared = relevant.alias("t").join(incoming.alias("s"), on=key, how="inner")
    different = F.lit(False)
    for column in (marker,) + identity_columns[table]:
        different = different | ~F.col("t." + column).eqNullSafe(F.col("s." + column))
    require(not compared.where(different).limit(1).collect(),
            f"{table}: colisión de ID o identidad con otra carga; no se sobrescribirá.")

frames = {}
for table, rows in data.items():
    frames[table] = prepare(table, rows)
    check_collisions(table, frames[table])

# Validación referencial del lote en memoria; otras FKs permanecen NULL.
policies = {r["cancellation_policy_id"]: r for r in data["reservation.cancellation_policy"]}
plans = {r["reservation_rate_plan_id"]: r for r in data["reservation.reservation_rate_plan"]}
for row in data["reservation.reservation_booking"]:
    policy = policies[row["cancellation_policy_id"]]
    plan = plans[row["reservation_rate_plan_id"]]
    require(row["property_id"] == policy["property_id"] == plan["property_id"],
            "Reserva, plan y política no pertenecen al mismo hotel.")
    require(plan["cancellation_policy_id"] == row["cancellation_policy_id"],
            "Reserva y plan tienen políticas diferentes.")
    require(row["booking_source_id"] in source_ids and row["arrival_date"] < row["departure_date"],
            "Fuente o fechas de reserva inválidas.")
    require(plan["effective_start_date"] <= row["arrival_date"] <= plan["effective_end_date"]
            and policy["effective_start_date"] <= row["arrival_date"] <= policy["effective_end_date"],
            "Plan o política fuera de vigencia.")
for table, rows in data.items():
    if table in NULL_FKS:
        require(all(row[c] is None for row in rows for c in NULL_FKS[table]),
                f"{table}: una FK adicional contiene un valor no previsto.")

print("Mapeo hotel:", list(zip(HOTELS, property_ids)))
print("Mapeo canal:", list(zip(CHANNELS, source_ids)))
print("Plan validado; todavía sin escrituras persistentes:",
      {table: len(rows) for table, rows in data.items()})
~~~

Si las tablas de mapeo ya fueron creadas manualmente con solo dos columnas, esta celda se detendrá porque falta `source_system_code`. Revisar su procedencia y adaptar ese mapeo de forma explícita; no se atribuye automáticamente a MBM una tabla preexistente.

## Celda 3. Aplicar MERGE y comprobar el resultado guardado

Ejecutar únicamente después de que la celda 2 termine sin errores. No ejecuta `DELETE`, `TRUNCATE` ni `CREATE OR REPLACE TABLE`. Las claves primarias se utilizan para emparejar y nunca se actualizan.

~~~python
spark.sql(f"""
CREATE TABLE IF NOT EXISTS {fq("demo_public.hotel_map")} (
    property_id BIGINT NOT NULL,
    hotel STRING NOT NULL,
    source_system_code STRING NOT NULL
) USING DELTA
""")
spark.sql(f"""
CREATE TABLE IF NOT EXISTS {fq("demo_public.channel_map")} (
    booking_source_id BIGINT NOT NULL,
    canal STRING NOT NULL,
    source_system_code STRING NOT NULL
) USING DELTA
""")

def merge_own_rows(table, source):
    check_collisions(table, source)
    key = keys[table]
    columns = source.columns
    temp = "_mbm_seed_" + table.replace(".", "_")
    source.createOrReplaceTempView(temp)
    updates = ", ".join(f"t.{q(c)} = s.{q(c)}" for c in columns if c != key)
    insert_columns = ", ".join(q(c) for c in columns)
    insert_values = ", ".join("s." + q(c) for c in columns)
    try:
        spark.sql(f"""
        MERGE INTO {fq(table)} AS t
        USING {q(temp)} AS s
        ON t.{q(key)} = s.{q(key)}
        WHEN MATCHED THEN UPDATE SET {updates}
        WHEN NOT MATCHED THEN INSERT ({insert_columns})
          VALUES ({insert_values})
        """)
    finally:
        spark.catalog.dropTempView(temp)

# Mapeos primero: permiten retomar un montaje interrumpido sin reasignar IDs.
# Después, padres antes que hijos. El orden de data es deliberado.
for table, source in frames.items():
    merge_own_rows(table, source)

# Comparar el contenido persistido con el lote esperado, incluyendo valores nulos.
for table, source in frames.items():
    check_collisions(table, source)
    actual = spark.table(CATALOG + "." + table).where(owner_filter(table)).select(*source.columns)
    require(actual.count() == len(data[table]), f"{table}: recuento final distinto del esperado.")
    require(not actual.exceptAll(source).limit(1).collect()
            and not source.exceptAll(actual).limit(1).collect(),
            f"{table}: el contenido guardado no coincide con el lote previsto.")

bookings = data["reservation.reservation_booking"]
rev = [row for row in bookings if row["confirmation_number"].startswith("MBM-REV-")]
for hotel_index, channel_index, previous, current in TARGETS:
    for week_index, expected in enumerate((previous, current)):
        begin = START + timedelta(days=week_index * 7)
        rows = [r for r in rev
                if r["property_id"] == property_ids[hotel_index]
                and r["booking_source_id"] == source_ids[channel_index]
                and begin <= r["booking_date"] < begin + timedelta(days=7)]
        require(len(rows) == expected
                and sum(r["total_room_revenue"] for r in rows) == Decimal(expected * 600),
                "Totales Revenue inesperados.")
performance = data["revenue.performance_actuals"]
require(len({(r["property_id"], r["performance_date"]) for r in performance}) == 42,
        "Duplicados hotel/fecha en el rendimiento.")
require(all(0 <= int(r["rooms_sold"]) <= int(r["rooms_available"]) == 100
            and r["total_room_revenue"] == Decimal(int(r["rooms_sold"]) * 200)
            for r in performance), "Rendimiento incoherente.")
att = [r for r in bookings if r["confirmation_number"].startswith("MBM-ATT-")]
require(len(att) == 2 and all(r["arrival_date"] > date(2026, 12, 1) for r in att),
        "Reservas de Atención incorrectas.")

spark.sql(f"""
SELECT CAST(date_trunc('WEEK', booking_date) AS DATE) AS semana,
       COUNT(*) AS reservas, SUM(total_room_revenue) AS valor_reservado_eur
FROM {fq("reservation.reservation_booking")}
WHERE confirmation_number LIKE 'MBM-REV-%'
GROUP BY 1 ORDER BY 1
""").show(truncate=False)

print("Carga verificada: 6 políticas, 6 planes, 444 REV, 2 ATT y 42 observaciones.")
print("Reserva flexible:", BASE + 20_001, "MBM-ATT-0001")
print("Reserva restrictiva:", BASE + 20_002, "MBM-ATT-0002")
print("Siguiente paso: crear las tres vistas de la sección 5.4 y conceder sus permisos.")
~~~

En `performance_daily`, Bahía suma 112.000 EUR en la primera semana y 98.000 EUR en la segunda; su ocupación pasa del 80 % al 70 %. Tramuntana mantiene 105.000 EUR y 75 % por semana; Llevant, 84.000 EUR y 60 %. Son resultados esperados del escenario, no observaciones reales.

**Verificación de este entregable:** sintaxis de las tres celdas, generación determinista, 12 agregados de captación, totales semanales, referencias del lote, escenarios de Atención e indicadores de rendimiento comprobados localmente sin ejecutar Spark. Todos los campos utilizados y sus tipos coinciden con el SQL del commit fijado. No se ha ejecutado en Databricks, comprobado permisos del workspace ni observado los MERGE. Es necesario ejecutar las validaciones del notebook y de las vistas durante el ensayo.

Fuentes de campos y relaciones: [Reservation MVM fijado](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/data-models/travel_hospitality/v2/mvm/schemas/travel_hospitality_reservation_schema_v2_mvm.sql), [Revenue MVM fijado](https://github.com/databricks-industry-solutions/lakehouse-industry-data-models/blob/86ec898750bde396548c19b798237899a7b8cfd6/data-models/travel_hospitality/v2/mvm/schemas/travel_hospitality_revenue_schema_v2_mvm.sql).
