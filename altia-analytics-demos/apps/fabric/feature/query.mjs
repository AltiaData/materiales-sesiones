export function forecastQuery(runId, horizon) {
  if (!/^sf_[a-f0-9]{24}$/.test(runId) || !Number.isInteger(horizon) || horizon < 1 || horizon > 150) throw new Error('Contexto de demo inválido');
  return `EVALUATE
SELECTCOLUMNS(
 FILTER(Forecast, Forecast[run_id] = "${runId}" && Forecast[day_number] >= 1 && Forecast[day_number] <= ${horizon}),
 "run_id", Forecast[run_id], "day_number", Forecast[day_number],
 "lcr_text", Forecast[lcr_text], "source_timestamp", Forecast[source_timestamp],
 "data_classification", Forecast[data_classification]
) ORDER BY [day_number]`;
}
