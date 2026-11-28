from pathlib import Path
import re


class DemoError(ValueError):
    pass


def read_env(path: Path) -> dict[str, str]:
    """Subset deliberately literal: no expansion, eval, multiline or shell syntax."""
    result = {}
    if not path.exists():
        return result
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if not separator or not re.fullmatch(r"[A-Z][A-Z0-9_]*", key):
            raise DemoError(f"Formato env inválido: {path.name}:{number}")
        if key in result:
            raise DemoError(f"Variable duplicada: {key}, {path.name}:{number}")
        if value.startswith(('"', "'")):
            if len(value) < 2 or value[-1] != value[0]:
                raise DemoError(f"Comillas sin cerrar: {path.name}:{number}")
            value = value[1:-1]
        result[key] = value
    return result


def settings(root: Path) -> dict[str, str]:
    """Read project configuration only from the repository's root .env."""
    path = root.resolve() / ".env"
    if not path.is_file():
        raise DemoError("Falta .env en la raíz del repositorio; ejecuta scripts/Initialize-Environment.ps1")
    return read_env(path)


def required(config, key):
    value = config.get(key, "").strip()
    if not value:
        raise DemoError(f"Falta {key}; configura el fichero de entorno")
    return value


def identifier(value):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise DemoError("Utiliza identificadores SQL simples (letras, números y guion bajo)")
    return value


def source_table(config):
    return ".".join(identifier(config.get(k, default)) for k, default in [
        ("SNOWFLAKE_DATABASE", "LIQUIDITY_RISK_DB"),
        ("SNOWFLAKE_SOURCE_SCHEMA", "PRESENTATION"),
        ("SNOWFLAKE_SOURCE_TABLE", "LCR")])
