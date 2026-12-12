"""Control de Foundry Local desde Python (lo usa demo.ipynb).

preparar() deja el servidor arrancado con el generador y el juez cargados, y escribe el puerto actual en
.env (LLM_BASE_URL y LOCAL_MODEL_BASE_URL) y en el entorno del proceso, que heredan las evaluaciones.

Con reiniciar=True para y vuelve a arrancar el servidor antes. En Foundry Local 0.14 el proveedor WebGPU
se degrada tras varios minutos alternando generador y juez: falla con «WebGPU validation failed» y el proceso
se cae (0xc0000409). Reiniciar antes de cada demo evita que una demo herede ese estado.
"""
import os
import re
import subprocess
from pathlib import Path

GENERADOR = "Phi-4-mini-instruct-generic-gpu:5"
JUEZ = "qwen2.5-14b-instruct-generic-gpu:4"
ENV_FILE = Path(__file__).parent / ".env"
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


def foundry(*args: str) -> str:
    out = subprocess.run(["foundry", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return _ANSI.sub("", out.stdout + out.stderr).strip()


def estado() -> tuple[bool, str | None]:
    """(¿está listo?, puerto)"""
    s = foundry("server", "status")
    port = re.search(r"Web URLs\s+http://[\d.]+:(\d+)", s)
    return bool(re.search(r"State\s+Ready", s)), (port.group(1) if port else None)


def _escribir_env(url: str) -> None:
    if not ENV_FILE.exists():
        ENV_FILE.write_text((ENV_FILE.parent / ".env.example").read_text(encoding="utf-8"), encoding="utf-8")
    text = ENV_FILE.read_text(encoding="utf-8")
    valores = {"LLM_BASE_URL": url, "LOCAL_MODEL_BASE_URL": url, "LLM_MODEL": f'"{GENERADOR}"', "LOCAL_MODEL_NAME": JUEZ}
    for var, val in valores.items():
        text = re.sub(rf"^{var}=.*$", f"{var}={val}", text, flags=re.M)
        os.environ[var] = val.strip('"')
    ENV_FILE.write_text(text, encoding="utf-8")


def preparar(reiniciar: bool = False, verbose: bool = True) -> str:
    """Arranca (o reinicia) Foundry Local, carga los dos modelos y actualiza .env. Devuelve la URL base."""
    listo, _ = estado()
    if listo and reiniciar:
        foundry("server", "stop")
        listo = False
    if not listo:
        foundry("server", "start")
    listo, port = estado()
    if not (listo and port):
        raise RuntimeError("Foundry Local no arranca:\n" + foundry("server", "status"))
    for model in (GENERADOR, JUEZ):
        foundry("model", "load", model)
    url = f"http://127.0.0.1:{port}/v1"
    _escribir_env(url)
    if verbose:
        print(f"Foundry Local {'reiniciado' if reiniciar else 'listo'} en {url} con {GENERADOR} y {JUEZ}")
    return url
