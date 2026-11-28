"""Hash only the explicitly reviewed source files; never traverse configuration/secrets."""
from pathlib import Path
import argparse
import hashlib
import json

parser=argparse.ArgumentParser()
parser.add_argument('--source',type=Path,default=Path(r'C:\Repos\sfguide-liquidity-risk-agent'))
args=parser.parse_args()
files=['README.md','LICENSE','scripts/setup.sql','notebooks/prod_calculations.py',
       'demo/sql/08_consultas_demo.sql','demo/sql/03_vista_semantica.sql','altia-liquidity/server/app.py']
head=(args.source/'.git/HEAD').read_text().strip()
if head.startswith('ref: '):
    reference=head[5:]
    if not reference.startswith('refs/') or '..' in reference.split('/'):
        raise ValueError('Invalid git reference')
    commit=(args.source/'.git'/reference).read_text().strip()
else:commit=head
manifest={'review_date':'2026-11-21','source_path':str(args.source),'head_commit':commit,
          'scope':'Working-tree files read only. Hashes identify reviewed content, not a clean-tree assertion.',
          'files':[{'path':name,'sha256':hashlib.sha256((args.source/name).read_bytes()).hexdigest()} for name in files]}
out=Path(__file__).resolve().parents[1]/'docs/source-manifest.json'
out.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print(f'Recorded {len(files)} source file hashes')
