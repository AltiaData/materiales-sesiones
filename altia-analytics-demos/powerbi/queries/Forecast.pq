let
    ValidIdentifier = (s as text) as text =>
        if Text.Length(s) > 0 and Text.Select(s, {"A".."Z", "a".."z", "0".."9", "_"}) = s
        then s else error "Identificador SQL inválido",
    Literal = (s as text) as text => "'" & Text.Replace(s, "'", "''") & "'",
    Source = Snowflake.Databases(pServer, pWarehouse, [Role=pRole, Implementation="2.0"]),
    Database = Source{[Name=pDatabase, Kind="Database"]}[Data],
    Query = "SELECT " & Literal(pRunId) & " AS RUN_ID, DAY_NUMBER, HQLA, TOTAL_NET_CASH_OUTFLOWS, LCR, " &
        "TO_VARCHAR(HQLA) AS HQLA_TEXT, TO_VARCHAR(TOTAL_NET_CASH_OUTFLOWS) AS OUTFLOWS_TEXT, " &
        "TO_VARCHAR(LCR) AS LCR_TEXT, TO_VARCHAR(CREATED_TIMESTAMP, 'YYYY-MM-DD""T""HH24:MI:SS.FF9') AS SOURCE_TIMESTAMP, " &
        "'synthetic-demo' AS DATA_CLASSIFICATION FROM " & ValidIdentifier(pSchema) & "." & ValidIdentifier(pTable) &
        " WHERE CREATED_TIMESTAMP = TO_TIMESTAMP_NTZ(" & Literal(pSourceTimestamp) & ")" &
        " AND DAY_NUMBER BETWEEN 1 AND " & Text.From(Number.RoundDown(pHorizon)),
    Rows = Value.NativeQuery(Database, Query, null, [EnableFolding=true]),
    Renamed = Table.TransformColumnNames(Rows, Text.Lower),
    // Los importes se convierten a decimal fijo en las columnas DAX de columns.dax.
    // Evitar el paso por Double del conector para conservar todos los céntimos.
    WithoutFloatAmounts = Table.RemoveColumns(Renamed, {"hqla", "total_net_cash_outflows"}),
    Typed = Table.TransformColumnTypes(WithoutFloatAmounts, {{"day_number", Int64.Type}, {"lcr", type number}, {"run_id", type text},
        {"source_timestamp", type text}, {"data_classification", type text}, {"hqla_text", type text},
        {"outflows_text", type text}, {"lcr_text", type text}})
in
    Typed
