from pathlib import Path
import json,sys,xml.etree.ElementTree as E
ROOT=Path(__file__).resolve().parents[1]
errors=[]
for path in ROOT.rglob('*'):
    if not path.is_file() or any(p in ('.git','.venv','node_modules','generated','__pycache__') for p in path.parts):continue
    if path.suffix=='.json':
        try:json.loads(path.read_text(encoding='utf-8'))
        except Exception:errors.append(str(path.relative_to(ROOT)))
    if path.suffix=='.drawio':
        try:E.parse(path)
        except Exception:errors.append(str(path.relative_to(ROOT)))
for name in ['README.md','AGENTS.md','.env.example','powerbi/queries/Forecast.pq','apps/fabric/feature/Scenario.ts']:
    if not (ROOT/name).is_file():errors.append('Falta '+name)
pq=(ROOT/'powerbi/queries/Forecast.pq').read_text(encoding='utf-8')
if '\\"' in pq:errors.append('Escapado de comillas M incorrecto')
if 'SNOWFLAKE_PASSWORD' in pq:errors.append('Credencial en Power Query')
print(json.dumps({'errors':errors,'status':'failed' if errors else 'passed'}))
sys.exit(bool(errors))
