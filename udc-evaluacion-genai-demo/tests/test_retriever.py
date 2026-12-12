"""Tests deterministas (sin LLM): rápidos, gratis, se ejecutan antes de la evaluación LLM."""
import json
from pathlib import Path

from rag_app import retrieve

EXPECTED_DOC = {"vac-dias": "VAC-02", "tel-almacen": "TEL-01", "gas-km": "GAS-03", "hor-julio": "HOR-06"}


def test_hit_rate_at_2():
    goldens = {g["id"]: g for g in map(json.loads, Path("evals/qa.jsonl").read_text(encoding="utf-8").splitlines())}
    hits = [EXPECTED_DOC[i] in " ".join(retrieve(goldens[i]["input"], top_k=2)) for i in EXPECTED_DOC]
    assert sum(hits) / len(hits) >= 0.75
