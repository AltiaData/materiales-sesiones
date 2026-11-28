"""Whitelist runtime files into an isolated context before uploading to ACR."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[2]
target = root / ".local" / "mcp" / "build-context"
files = list((root / "demo_unity_gateway").glob("*.py"))
files += [root / "demo_unity_gateway" / "requirements.txt"]
files += [root / "services" / "booking-mcp" / name for name in
          ("Dockerfile", "requirements.txt", "backend.py", "proxy.py")]
files += [root / ".dockerignore"]
for source in files:
    destination = target / source.relative_to(root)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
allowed = {source.relative_to(root).as_posix() for source in files}
unexpected = [p for p in target.rglob("*") if p.is_file() and p.relative_to(target).as_posix() not in allowed]
if unexpected:
    raise RuntimeError("Staging contains unexpected files; choose a clean directory before uploading")
print(f"Staged {len(files)} whitelisted files in {target}")
