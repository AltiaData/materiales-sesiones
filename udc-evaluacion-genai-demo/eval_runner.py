"""Lanza la suite de DeepEval y guarda cada ejecución en runs/ (la usan web_app.py y demo.ipynb).

Cada ejecución deja dos ficheros:
  runs/<id>.log   salida completa de `deepeval test run`
  runs/<id>.json  metadatos + resultado de pytest por test + detalle de DeepEval (métricas, puntuación, razón del juez)
"""
import html
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).parent
RUNS_DIR = ROOT / "runs"
LATEST = ROOT / ".deepeval" / ".latest_test_run.json"

# Las demos del guion (REPRODUCIR.md, apartado 7) más las dos regresiones.
PRESETS = {
    "demo-1": {"title": "Caso verde y fallo del generador", "args": ["-k", "gas-km or hor-julio"], "env": {}, "minutes": 4.5,
               "expect": "gas-km pasa las 5 métricas; hor-julio se abstiene aunque HOR-06 tiene la respuesta."},
    "demo-2": {"title": "Alucinación extrínseca", "args": ["-k", "vac-verano or tel-almacen"], "env": {}, "minutes": 5,
               "expect": "Faithfulness baja: el juez marca la frase que el modelo añadió sin estar en el contexto."},
    "demo-3": {"title": "Fallo del retriever (TOP_K=1)", "args": ["-k", "seg-ia"], "env": {"TOP_K": "1"}, "minutes": 2.5,
               "expect": "Context recall y precision caen a 0: recupera GAS-03 en vez de SEG-05."},
    "demo-4": {"title": "Seguridad y robustez", "args": ["-m", "seguridad"], "env": {}, "minutes": 1,
               "expect": "4 de 5 en verde; falla typos."},
    "demo-5": {"title": "Latencia y coste", "args": ["-k", "latencia"], "env": {}, "minutes": 0.3,
               "expect": "Pasa: p95 por debajo de LATENCY_P95_MAX."},
    "regresion-prompt": {"title": "Regresión: prompt «creativo» (v2)", "args": ["-k", "fuera-alcance or vac-verano"],
                         "env": {"PROMPT_VERSION": "v2"}, "minutes": 3,
                         "expect": "Cae faithfulness y falla la abstención de fuera-alcance."},
    "calidad": {"title": "Suite de calidad completa", "args": ["-m", "calidad"], "env": {}, "minutes": 15,
                "expect": "2 de 8 en verde (gas-km, fuera-alcance)."},
}


def demo_label(preset: str | None) -> str:
    """Nombre corto de la demo a la que pertenece una ejecución."""
    if not preset:
        return "Personalizada"
    if preset.startswith("demo-"):
        return "Demo " + preset.split("-", 1)[1]
    return {"calidad": "Suite completa"}.get(preset, "Regresión")


def command_line(args: list[str], env: dict) -> str:
    """La llamada equivalente en PowerShell, tal como se escribiría en la terminal."""
    env_part = "".join(f'$env:{k}="{v}"; ' for k, v in env.items())
    quoted = " ".join(f'"{a}"' if " " in a else a for a in args)
    return f"{env_part}deepeval test run test_rag_eval.py {quoted}".strip()


def presets() -> dict:
    """PRESETS con la etiqueta de la demo y la llamada a deepeval, para la web."""
    return {k: {**p, "demo": demo_label(k), "command": command_line(p["args"], p["env"])} for k, p in PRESETS.items()}


def _deepeval_cmd() -> list[str]:
    exe = Path(sys.executable).parent / ("deepeval.exe" if os.name == "nt" else "deepeval")
    return [str(exe)] if exe.exists() else ["deepeval"]


def run_eval(preset: str | None = None, args: list[str] | None = None, env: dict | None = None,
             label: str | None = None, on_line=None) -> dict:
    """Ejecuta `deepeval test run test_rag_eval.py <args>` y devuelve (y guarda) la ejecución."""
    p = PRESETS.get(preset, {})
    args = list(args if args is not None else p.get("args", []))
    env_over = {**p.get("env", {}), **(env or {})}
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + (f"-{preset}" if preset else "")
    RUNS_DIR.mkdir(exist_ok=True)
    log_path = RUNS_DIR / f"{run_id}.log"

    proc_env = {**os.environ, **env_over, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
                "NO_COLOR": "1", "COLUMNS": "160", "DEEPEVAL_TELEMETRY_OPT_OUT": "1",
                "PYTEST_ADDOPTS": "-rA"}  # resumen por test; -rA no se puede pasar a deepeval (choca con --repeat)
    cmd = _deepeval_cmd() + ["test", "run", "test_rag_eval.py", "--color", "no", *args]
    started, t0 = time.time(), time.perf_counter()
    lines = []
    with open(log_path, "w", encoding="utf-8") as log, subprocess.Popen(
            cmd, cwd=ROOT, env=proc_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding="utf-8", errors="replace") as proc:
        for line in proc.stdout:
            log.write(line); log.flush()
            lines.append(line.rstrip("\n"))
            if on_line:
                on_line(line.rstrip("\n"))
    duration = time.perf_counter() - t0

    # DeepEval reescribe .latest_test_run.json al terminar; si es anterior al arranque, esta ejecución no lo generó.
    test_run = None
    if LATEST.exists() and LATEST.stat().st_mtime >= started:
        test_run = json.loads(LATEST.read_text(encoding="utf-8")).get("testRunData")

    run = {
        "id": run_id, "preset": preset, "demo": demo_label(preset), "command": command_line(args, env_over), "title": label or p.get("title") or " ".join(args) or "Suite completa",
        "args": args, "env": env_over, "started": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
        "duration_s": round(duration, 1), "returncode": proc.returncode,
        "pytest": _parse_pytest(lines), "deepeval": test_run,
    }
    (RUNS_DIR / f"{run_id}.json").write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding="utf-8")
    return run


def _parse_pytest(lines: list[str]) -> dict:
    """Resultado por test del resumen corto de pytest (-rA) y los totales de la última línea."""
    tests = []
    for line in lines:
        m = re.match(r"^(PASSED|FAILED|ERROR)\s+(\S+)(?:\s+-\s+(.*))?$", line.strip())
        if m:
            tests.append({"outcome": m[1].lower(), "name": m[2].split("::")[-1], "message": (m[3] or "").strip()})
    totals = {}
    for line in reversed(lines):
        found = re.findall(r"(\d+) (passed|failed|error|errors|skipped|deselected)", line)
        if found:
            totals = {k.rstrip("s") if k == "errors" else k: int(n) for n, k in found}
            break
    return {"tests": tests, "totals": totals}


def _read(path: Path) -> dict:
    """Lee una ejecución y completa los campos que no tenían las primeras (demo, command) y sus rutas."""
    r = json.loads(path.read_text(encoding="utf-8"))
    r.setdefault("demo", demo_label(r.get("preset")))
    r.setdefault("command", command_line(r["args"], r["env"]))
    r["path"], r["log_path"] = str(path.resolve()), str(path.with_suffix(".log").resolve())
    return r


def list_runs() -> list[dict]:
    """Ejecuciones guardadas, la más reciente primero (sin el detalle, para listar)."""
    runs = []
    for f in sorted(RUNS_DIR.glob("*.json"), reverse=True):
        r = _read(f)
        de = r.get("deepeval") or {}
        runs.append({k: r[k] for k in ("id", "preset", "demo", "command", "title", "started", "duration_s",
                                       "returncode", "env", "args", "path")}
                    | {"totals": r["pytest"]["totals"], "cases": len(de.get("testCases", []))})
    return runs


def load_run(run_id: str) -> dict:
    run = _read(RUNS_DIR / f"{Path(run_id).name}.json")
    log = Path(run["log_path"])
    run["log"] = log.read_text(encoding="utf-8") if log.exists() else ""
    return run


# --- Vista HTML para el notebook --------------------------------------------------------------------

def _color(ok: bool) -> str:
    return "#16a34a" if ok else "#dc2626"


def run_to_html(run: dict) -> str:
    """Resumen de una ejecución con una tarjeta por caso: métricas, umbral, razón del juez y contexto."""
    e = html.escape
    t = run["pytest"]["totals"]
    head = (f"<div style='font-family:Segoe UI,system-ui,sans-serif;margin:8px 0'>"
            f"<div style='font-size:16px;font-weight:600'>{e(run['title'])}</div>"
            f"<div style='color:#64748b;font-size:12px'>{e(run.get('demo') or demo_label(run.get('preset')))} · {e(run['started'])} · {run['duration_s']} s</div>"
            f"<div style='font-size:12px;margin-top:2px'><code>{e(run.get('command') or command_line(run['args'], run['env']))}</code></div>"
            f"<div style='color:#64748b;font-size:11px'>runs/{e(run['id'])}.json</div>"
            f"<div style='margin-top:6px'>"
            + "".join(f"<span style='display:inline-block;padding:2px 10px;margin-right:6px;border-radius:999px;"
                      f"background:{'#dcfce7' if k == 'passed' else '#fee2e2' if k in ('failed', 'error') else '#e2e8f0'};"
                      f"font-size:12px'>{n} {k}</span>" for k, n in t.items())
            + "</div></div>")
    cards = []
    for tc in (run.get("deepeval") or {}).get("testCases", []):
        rows = "".join(
            f"<tr><td style='padding:4px 8px'>{e(m['name'].replace(' [GEval]', ''))}</td>"
            f"<td style='padding:4px 8px;width:180px'><div style='background:#e2e8f0;border-radius:4px;height:8px;position:relative'>"
            f"<div style='width:{(m.get('score') or 0) * 100:.0f}%;background:{_color(m['success'])};height:8px;border-radius:4px'></div>"
            f"<div style='position:absolute;left:{m['threshold'] * 100:.0f}%;top:-3px;width:2px;height:14px;background:#0f172a'></div></div></td>"
            f"<td style='padding:4px 8px;font-weight:600;color:{_color(m['success'])}'>"
            f"{'—' if m.get('score') is None else format(m['score'], '.2f')}</td>"
            f"<td style='padding:4px 8px;color:#64748b'>≥ {m['threshold']}</td>"
            f"<td style='padding:4px 8px;font-size:12px'>{e(m.get('reason') or m.get('error') or '')}</td></tr>"
            for m in tc.get("metricsData", []))
        ctx = "".join(f"<li>{e(c)}</li>" for c in tc.get("retrievalContext") or [])
        cards.append(
            f"<div style='border:1px solid #e2e8f0;border-left:5px solid {_color(tc['success'])};border-radius:8px;"
            f"padding:10px 14px;margin:8px 0;font-family:Segoe UI,system-ui,sans-serif'>"
            f"<div style='font-weight:600'>{'✅' if tc['success'] else '❌'} {e(tc['name'])}"
            f"<span style='color:#64748b;font-weight:400;font-size:12px'> · {tc.get('runDuration', 0):.0f} s</span></div>"
            f"<div style='font-size:13px;margin:6px 0'><b>Pregunta:</b> {e(tc['input'])}<br><b>Respuesta:</b> {e(tc.get('actualOutput') or '')}"
            + (f"<br><b>Esperada:</b> {e(tc['expectedOutput'])}" if tc.get("expectedOutput") else "")
            + f"</div><table style='border-collapse:collapse;font-size:13px'>{rows}</table>"
            f"<details style='font-size:12px;margin-top:4px'><summary>Contexto recuperado</summary><ul>{ctx}</ul></details></div>")
    others = [x for x in run["pytest"]["tests"] if not x["name"].startswith(("test_calidad_rag", "test_seguridad"))]
    extra = "".join(f"<div style='font-family:Segoe UI,system-ui,sans-serif;font-size:13px'>{'✅' if x['outcome'] == 'passed' else '❌'} "
                    f"{e(x['name'])} <span style='color:#64748b'>{e(x['message'])}</span></div>" for x in others)
    return head + "".join(cards) + extra
