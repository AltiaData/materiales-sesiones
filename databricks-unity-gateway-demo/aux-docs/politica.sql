CREATE FUNCTION mallorca_hospitality.ai.bloquear_tarifa_confidencial_v1(
  event VARIANT
)
RETURNS VARIANT
LANGUAGE SQL
RETURN
  CASE
    WHEN event:type::STRING = 'request'
      AND contains(
        lower(event:context.message::STRING),
        'tarifa_confidencial_demo'
      )
    THEN to_variant_object(
      named_struct(
        'result', 'DENY',
        'reason', 'La política impide consultar tarifas confidenciales.'
      )
    )
    ELSE to_variant_object(
      named_struct(
        'result', 'ALLOW',
        'reason', ''
      )
    )
  END;