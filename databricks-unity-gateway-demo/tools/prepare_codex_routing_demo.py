"""Prepare an offline Codex + Omnigent Smart Routing demo; never launch agents.

Only Python's standard library is needed. Four independent, synthetic exercises
avoid sharing a modified working tree or conversation between comparison arms.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import uuid

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'demo_unity_gateway/smart_routing_codex'
HOST = 'https://adb-7405608238709314.14.azuredatabricks.net'
CASES = ('occupancy', 'allocation')
# Counterbalance order; use a NEW session and an untouched copy for each arm.
SESSIONS = (('occupancy', 'fixed'), ('occupancy', 'smart'),
            ('allocation', 'smart'), ('allocation', 'fixed'))
FIELDS = ('session_label', 'case', 'strategy', 'session_id', 'started_utc',
          'ended_utc', 'harness_observed', 'model_observed', 'child_models_observed',
          'input_tokens', 'output_tokens', 'cost_usd', 'cost_source',
          'checks_passed', 'evidence_reference', 'notes')


def plan():
    return {
        'harness': 'Codex', 'gateway': HOST,
        'route': 'Omnigent: select Codex, then Smart Routing as the model',
        'compatibility_reviewed': '2026-11-29',
        'ug_codex_smart_routing': 'paused; do not substitute ug codex',
        'sessions': [{'case': case, 'strategy': strategy} for case, strategy in SESSIONS],
        'network_calls': 0, 'inference_calls': 0,
        'cost_control': 'Preparation is offline. Live agent costs are NOT capped by this script.',
        'guide': str(ROOT / 'docs/Smart_Routing_Codex.md'),
    }


def prepare(destination_root):
    """Create new directories only. Never overwrite an exercise or create .git."""
    # Check source completeness before writing the bundle.
    shared = ('INSTRUCTIONS.txt',)
    for case in CASES:
        for filename in ('hotel.py', 'checks.py', 'PROMPT.txt'):
            if not (SOURCE / case / filename).is_file():
                raise ValueError(f'Missing demo fixture: {case}/{filename}')
    for filename in shared:
        if not (SOURCE / filename).is_file():
            raise ValueError(f'Missing demo fixture: {filename}')
    run_id = 'codex_routing_' + uuid.uuid4().hex[:12]
    destination = destination_root / run_id
    destination.mkdir(parents=True, exist_ok=False)
    manifest = dict(plan(), run_id=run_id, prepared_utc=datetime.now(timezone.utc).isoformat())
    manifest['sessions'] = []
    with (destination / 'observations.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for index, (case, strategy) in enumerate(SESSIONS, start=1):
            label = f'{index:02}_{case}_{strategy}'
            exercise = destination / label
            shutil.copytree(SOURCE / case, exercise)
            shutil.copyfile(SOURCE / 'INSTRUCTIONS.txt', exercise / 'AGENTS.md')
            manifest['sessions'].append(dict(label=label, case=case, strategy=strategy,
                                             directory=str(exercise.resolve())))
            # Empty observations are intentional: no fictional runs or savings.
            writer.writerow(dict(session_label=label, case=case, strategy=strategy))
    (destination / 'manifest.json').write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    (destination / 'GUIA.md').write_text(
        '# Demo de Smart Routing con Codex\n\n'
        'Consulta el [guion actualizado](../../docs/Smart_Routing_Codex.md).\n\n'
        'Las carpetas de ejercicio y su orden figuran en `manifest.json`.\n'
        '`observations.csv` contiene celdas vacias hasta observar sesiones reales.\n'
        'Esta preparacion no ha ejecutado agentes ni consumido inferencias.\n', encoding='utf-8')
    return destination


def check():
    # Discover executables without executing them, logging in or changing setup.
    result = {name: shutil.which(name) for name in ('omni', 'codex', 'node', 'git', 'databricks', 'uv')}
    return {'executables': result,
            'verified': 'PATH only; versions, authentication, previews and routing are unverified',
            'windows': 'Use the Omnigent web UI; tmux terminal wrappers are unavailable on native Windows',
            'inference_calls': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('plan', 'prepare', 'check'), nargs='?', default='plan')
    args = parser.parse_args()
    if args.mode == 'prepare':
        print(prepare(ROOT / 'runs'))
    else:
        print(json.dumps(plan() if args.mode == 'plan' else check(), indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
