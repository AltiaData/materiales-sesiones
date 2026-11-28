import csv
import hashlib
import io
import json
import re
from datetime import datetime
from decimal import Decimal, localcontext, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from .config import DemoError

COLUMNS = ("run_id", "day_number", "hqla", "total_net_cash_outflows", "lcr", "source_timestamp", "data_classification")
SCALES = {"hqla": 10, "total_net_cash_outflows": 2, "lcr": 12}
TS = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{9}")


def decimal_text(value, scale):
    try:
        with localcontext() as ctx:
            ctx.prec = 80
            n = Decimal(str(value))
            q = n.quantize(Decimal(1).scaleb(-scale))
            if not n.is_finite() or n != q or abs(n) >= Decimal(10) ** (38-scale):
                raise DemoError("Valor no representable sin pérdida en DECIMAL(38,s)")
            return format(q, f".{scale}f")
    except (InvalidOperation, TypeError) as exc:
        raise DemoError("Decimal inválido") from exc


def canonical_rows(raw, horizon):
    if not 1 <= horizon <= 150:
        raise DemoError("El horizonte debe estar entre 1 y 150 días")
    rows = []
    for record in raw:
        item = {k.lower(): v for k, v in record.items()}
        try:
            day = int(item["day_number"])
            if Decimal(str(item["day_number"])) != day:
                raise DemoError("Día fraccionario")
            stamp = str(item["source_timestamp"])
            if not TS.fullmatch(stamp):
                raise DemoError("Timestamp NTZ debe conservar nueve decimales, sin inventar zona horaria")
            datetime.strptime(stamp[:26], "%Y-%m-%dT%H:%M:%S.%f")
            row = {"day_number": day, **{k: decimal_text(item[k], s) for k, s in SCALES.items()},
                   "source_timestamp": stamp, "data_classification": "synthetic-demo"}
        except (KeyError, TypeError, ValueError) as exc:
            raise DemoError("Fila incompleta o inválida") from exc
        with localcontext() as ctx:
            ctx.prec = 80
            h, o, l = (Decimal(row[k]) for k in SCALES)
            if h < 0 or o <= 0 or l < 0:
                raise DemoError("HQLA/denominador no concilia con LCR o contiene valores inválidos")
            ratio = h/o
            # The source notebook divides cent-scale inputs before storing LCR
            # in NUMBER(38,12): Snowflake division then has scale 8. Preserve it.
            source_rounding = (h == h.quantize(Decimal("0.01")) and
                               l == ratio.quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP))
            if abs(ratio-l) > Decimal("0.000000000001") and not source_rounding:
                raise DemoError("HQLA/denominador no concilia con LCR: no coincide a 12 decimales ni con el redondeo fuente a 8")
        rows.append(row)
    rows.sort(key=lambda r: r["day_number"])
    if [r["day_number"] for r in rows] != list(range(1, horizon+1)):
        raise DemoError("Días incompletos, repetidos o fuera del horizonte")
    if len({r["source_timestamp"] for r in rows}) != 1:
        raise DemoError("Se han mezclado ejecuciones")
    return rows


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def csv_bytes(rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def make_snapshot(raw, horizon, source, query_id=None, origin="snowflake"):
    rows = canonical_rows(raw, horizon)
    run = "sf_" + digest({"source": source, "rows": rows})[:24]
    rows = [{"run_id": run, **r} for r in rows]
    manifest = {"schema_version": 1, "origin": origin, "source_table": source,
                "source_timestamp": rows[0]["source_timestamp"], "timestamp_type": "TIMESTAMP_NTZ(9)",
                "run_id": run, "horizon": horizon, "row_count": len(rows),
                "data_classification": "synthetic-demo", "canonical_sha256": digest(rows),
                "csv_sha256": hashlib.sha256(csv_bytes(rows)).hexdigest(),
                "source_query_id": query_id, "minimum_lcr": min(Decimal(r["lcr"]) for r in rows).to_eng_string(),
                "formula": "source LCR, unchanged; not a regulatory calculation"}
    return manifest, rows


def write_snapshot(directory, manifest, rows):
    directory = Path(directory)
    if directory.exists():
        old, _ = read_snapshot(directory)
        if old == manifest:
            return
        raise DemoError("El destino ya existe: usa otra carpeta para otra extracción")
    directory.mkdir(parents=True)
    (directory / "snapshot.csv").write_bytes(csv_bytes(rows))
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def read_snapshot(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    payload = (directory / "snapshot.csv").read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest["csv_sha256"]:
        raise DemoError("Huella CSV no coincide")
    original = list(csv.DictReader(io.StringIO(payload.decode("utf-8"))))
    rows = canonical_rows(original, manifest["horizon"])
    if any(r["run_id"] != manifest["run_id"] or r["data_classification"] != "synthetic-demo" for r in original):
        raise DemoError("Identidad/clasificación del snapshot no coincide")
    rebuilt, rows = make_snapshot(rows, manifest["horizon"], manifest["source_table"], manifest.get("source_query_id"), manifest["origin"])
    for key in ("schema_version", "run_id", "row_count", "source_timestamp", "canonical_sha256", "data_classification", "minimum_lcr", "timestamp_type"):
        if manifest.get(key) != rebuilt[key]:
            raise DemoError(f"Manifiesto inconsistente: {key}")
    return manifest, rows


def compare(manifest, expected, observed):
    if not observed:
        raise DemoError("No hay filas de la ejecución en el destino")
    normalized = []
    for r in observed:
        r = {k.lower(): v for k, v in r.items()}
        if r.get("run_id") != manifest["run_id"] or r.get("data_classification") != "synthetic-demo":
            raise DemoError("Identidad o clasificación diferente en destino")
        normalized.append(r)
    actual = [{"run_id": manifest["run_id"], **r} for r in canonical_rows(normalized, manifest["horizon"])]
    if actual != expected:
        raise DemoError("El destino difiere del snapshot: conciliación fila a fila fallida")
    return {"run_id": manifest["run_id"], "rows": len(actual), "sha256": digest(actual), "matches": True}
