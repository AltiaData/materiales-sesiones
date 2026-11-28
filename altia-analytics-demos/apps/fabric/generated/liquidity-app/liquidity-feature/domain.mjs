// Fixed-point arithmetic: never convert source DECIMAL values to JS floats for calculations.
const SCALE = 1000000000000n;
export function fixed(value) {
  const s = String(value);
  const m = /^([0-9]+)(?:\.([0-9]{1,12}))?$/.exec(s);
  if (!m) throw new Error('Ratio inválido: se requiere decimal positivo con hasta 12 posiciones');
  return BigInt(m[1]) * SCALE + BigInt((m[2] || '').padEnd(12, '0'));
}
export function decimal(value) {
  const sign = value < 0n ? '-' : '';
  const a = value < 0n ? -value : value;
  return `${sign}${a / SCALE}.${String(a % SCALE).padStart(12, '0')}`;
}
export function percent(value) {
  // Formatting only, after exact calculation. One decimal percentage, half-up.
  const q = (fixed(value) * 1000n + SCALE / 2n) / SCALE;
  return `${q / 10n},${q % 10n} %`;
}
export async function curveHash(rows) {
  const text=[...rows].sort((a,b)=>a.day_number-b.day_number)
    .map(r=>`${r.day_number}|${decimal(fixed(r.lcr_text))}\n`).join('');
  const result=await globalThis.crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
  return [...new Uint8Array(result)].map(v=>v.toString(16).padStart(2,'0')).join('');
}
export function validateInputs(input) {
  for (const key of ['hqlaBps', 'outflowBps']) {
    if (!Number.isInteger(input[key]) || input[key] < -5000 || input[key] > 20000) throw new Error('Variaciones permitidas: -50 % a +200 %, en pasos de 0,01 %');
  }
  if (!Number.isInteger(input.horizonDays) || input.horizonDays < 1 || input.horizonDays > 150) throw new Error('Horizonte inválido');
  if (!Number.isInteger(input.targetBps) || input.targetBps < 1 || input.targetBps > 100000) throw new Error('Objetivo inválido');
}
export function simulate(rows, input) {
  validateInputs(input);
  if (!rows.length) throw new Error('No hay datos; no se sustituirán por ejemplos');
  const run = rows[0].run_id;
  const stamp = rows[0].source_timestamp;
  const all = [...rows].sort((a,b) => a.day_number-b.day_number);
  if (all.some((r,i) => !Number.isInteger(r.day_number) || r.day_number !== i+1 || r.run_id !== run || r.source_timestamp !== stamp || r.data_classification !== 'synthetic-demo')) throw new Error('Base incompleta, duplicada o mezcla de ejecuciones');
  if (all.length < input.horizonDays) throw new Error('Horizonte superior al snapshot disponible');
  const selected = all.slice(0,input.horizonDays);
  const denominator = BigInt(10000 + input.outflowBps);
  const points = selected.map(r => {
    const base = fixed(r.lcr_text);
    const numerator = base * BigInt(10000 + input.hqlaBps);
    const scenario = (numerator + denominator / 2n) / denominator;
    return {day_number:r.day_number, base:decimal(base), scenario:decimal(scenario)};
  });
  const minimum = points.reduce((m,p)=>fixed(p.scenario)<m?fixed(p.scenario):m, fixed(points[0].scenario));
  const target = BigInt(input.targetBps) * SCALE / 10000n;
  return {runId:run, sourceTimestamp:stamp, formulaVersion:'uniform-bps-v1', points,
    minimum:decimal(minimum), daysBelow:points.filter(p=>fixed(p.scenario)<target).length,
    target:decimal(target), gapRatio:decimal(minimum-target)};
}

export function decodeTable(table) {
  const names = table.columns.map(c => typeof c === 'string' ? c : c.name);
  if (names.some(n => typeof n !== 'string')) throw new Error('Formato de columnas del conector no reconocido');
  const clean = s => s.replace(/^\[|\]$/g,'').toLowerCase();
  const rows = table.rows.map(row => Array.isArray(row)
    ? Object.fromEntries(names.map((n,i)=>[clean(n),row[i]]))
    : Object.fromEntries(Object.entries(row).map(([k,v])=>[clean(k),v])));
  const required = ['run_id','day_number','source_timestamp','lcr_text','data_classification'];
  if (rows.some(r=>required.some(k=>r[k]===undefined))) throw new Error('El modelo no cumple el contrato Forecast');
  return rows;
}
