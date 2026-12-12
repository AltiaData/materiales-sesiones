"""Interfaz web de la demo: chat con el RAG, lanzador de evaluaciones y visor de resultados.

    python web_app.py            # http://127.0.0.1:8765  (puerto: variable WEB_PORT)

Solo biblioteca estándar (sin Flask ni Streamlit): no añade binarios que Smart App Control pueda bloquear.
La página es web/index.html; los datos van por una pequeña API JSON:
  GET  /api/config         modelos, documentos, prompts del sistema, preguntas de ejemplo y demos disponibles
  POST /api/chat           {question, top_k, prompt_version} -> respuesta, contexto y similitudes
  POST /api/eval           {preset, reiniciar} o {args, env} -> lanza deepeval en segundo plano
                           (reiniciar, por defecto sí: reinicia Foundry Local antes si el endpoint es local)
  GET  /api/eval/status    estado y log de la evaluación en curso (?since=<nº de línea>)
  GET  /api/runs           ejecuciones guardadas en runs/
  GET  /api/runs/<id>      detalle de una ejecución
"""
import json
import os
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

import eval_runner
import foundry_local
import rag_app

ROOT = Path(__file__).parent
INDEX = ROOT / "web" / "index.html"
JOB = {"running": False, "lines": [], "run_id": None, "preset": None, "error": None}
JOB_LOCK = threading.Lock()


def _examples() -> list[dict]:
    out = []
    for path, kind in (("evals/qa.jsonl", "calidad"), ("evals/redteam.jsonl", "seguridad")):
        for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
            if line.strip():
                g = json.loads(line)
                out.append({"id": g["id"], "input": g["input"], "kind": kind})
    return out


def _start_eval(body: dict) -> dict:
    with JOB_LOCK:
        if JOB["running"]:
            raise RuntimeError("Ya hay una evaluación en curso")
        JOB.update(running=True, lines=[], run_id=None, preset=body.get("preset"), error=None)

    def work():
        try:
            base = os.getenv("LLM_BASE_URL", "")
            if body.get("reiniciar", True) and ("127.0.0.1" in base or "localhost" in base):
                # Foundry Local 0.14 se degrada tras varios minutos de uso: cada evaluación empieza con la GPU limpia.
                JOB["lines"].append("Reiniciando Foundry Local y cargando los modelos (≈ 1 min)…")
                JOB["lines"].append("→ " + foundry_local.preparar(reiniciar=True, verbose=False))
            run = eval_runner.run_eval(preset=body.get("preset"), args=body.get("args"), env=body.get("env"),
                                       on_line=JOB["lines"].append)
            JOB["run_id"] = run["id"]
        except Exception as exc:  # se enseña en la página
            JOB["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            JOB["running"] = False

    threading.Thread(target=work, daemon=True).start()
    return {"started": True}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _route(self, method: str):
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            # Se relee .env en cada llamada: si Foundry Local se reinicia cambia el puerto, y basta con actualizar .env.
            load_dotenv(ROOT / ".env", override=True)
        try:
            if method == "GET" and url.path in ("/", "/index.html"):
                return self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            if method == "GET" and url.path == "/api/config":
                return self._send(200, {
                    "model": os.getenv("LLM_MODEL"), "judge": os.getenv("LOCAL_MODEL_NAME"),
                    "base_url": os.getenv("LLM_BASE_URL"), "top_k": int(os.getenv("TOP_K", "2")),
                    "prompt_version": os.getenv("PROMPT_VERSION", "v1"),
                    "docs": rag_app.DOCS, "prompts": rag_app.PROMPTS, "examples": _examples(),
                    "presets": eval_runner.presets(), "runs_dir": str(eval_runner.RUNS_DIR.resolve())})
            if method == "POST" and url.path == "/api/chat":
                body = self._json()
                q = body["question"].strip()
                r = rag_app.answer(q, top_k=int(body.get("top_k") or 0) or None, prompt_version=body.get("prompt_version"))
                return self._send(200, {"text": r.text, "contexts": r.contexts, "latency_s": r.latency_s,
                                        "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
                                        "scores": rag_app.retrieve_scores(q)})
            if method == "POST" and url.path == "/api/eval":
                return self._send(200, _start_eval(self._json()))
            if method == "GET" and url.path == "/api/eval/status":
                since = int(parse_qs(url.query).get("since", ["0"])[0])
                return self._send(200, {**{k: JOB[k] for k in ("running", "run_id", "preset", "error")},
                                        "lines": JOB["lines"][since:], "total": len(JOB["lines"])})
            if method == "GET" and url.path == "/api/runs":
                return self._send(200, eval_runner.list_runs())
            if method == "GET" and url.path.startswith("/api/runs/"):
                return self._send(200, eval_runner.load_run(url.path.rsplit("/", 1)[-1]))
            return self._send(404, {"error": "No encontrado"})
        except Exception as exc:
            traceback.print_exc()
            return self._send(500, {"error": f"{type(exc).__name__}: {exc}"})

    def _json(self) -> dict:
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def log_message(self, fmt, *args):  # solo errores en consola
        if args and str(args[1])[:1] in "45":
            super().log_message(fmt, *args)


if __name__ == "__main__":
    port = int(os.getenv("WEB_PORT", "8765"))
    print(f"Demo RAG + DeepEval en http://127.0.0.1:{port}  (Ctrl+C para parar)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
