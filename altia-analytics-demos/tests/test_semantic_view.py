"""Offline definition checks; do not claim Fabric compilation or DAX execution."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

HAS_YAML = importlib.util.find_spec("yaml") is not None
spec = importlib.util.spec_from_file_location("semantic_view", Path(__file__).resolve().parents[1] / "scripts/validate_semantic_view.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@unittest.skipUnless(HAS_YAML, "optional semanticview dependencies not installed")
class SemanticViewTests(unittest.TestCase):
    def documents(self):
        import yaml
        return {p.name: yaml.safe_load(p.read_text(encoding="utf-8")) for p in module.VIEW.glob("*.yaml")}

    def check_documents(self, documents):
        import yaml
        with tempfile.TemporaryDirectory() as directory:
            for name, value in documents.items():
                (Path(directory) / name).write_text(yaml.safe_dump(value), encoding="utf-8")
            return module.load_definition(Path(directory))

    def test_definition_resolves_dataset_and_measure_references(self):
        definition = module.load_definition()
        self.assertEqual(len(definition["datasets"]), 8)
        self.assertEqual(len(definition["relationships"]), 9)
        self.assertEqual(len(definition["metrics"]), 14)

    def test_duplicate_metric_names_are_rejected(self):
        documents = self.documents()
        documents['metrics.yaml']['metrics'].append(documents['metrics.yaml']['metrics'][0])
        with self.assertRaisesRegex(ValueError, "Duplicate names"):
            self.check_documents(documents)

    def test_sql_endpoint_schema_prefix_is_rejected_for_this_lakehouse(self):
        documents = self.documents()
        documents['schema.yaml']['datasets'][0]['source'] = 'dbo.fact_positions'
        with self.assertRaisesRegex(ValueError, "requires unqualified table sources"):
            self.check_documents(documents)

    def test_ignored_column_metadata_cannot_silently_enter_definition(self):
        documents = self.documents()
        documents['schema.yaml']['datasets'][0]['fields'] = [{'name': 'invented'}]
        with self.assertRaisesRegex(ValueError, "Invalid properties"):
            self.check_documents(documents)

    def test_missing_measure_dependency_is_rejected(self):
        documents = self.documents()
        documents['metrics.yaml']['metrics'][0]['expression']['dialects'][0]['expression'] = '[Missing Metric]'
        with self.assertRaisesRegex(ValueError, "Unknown DAX measure"):
            self.check_documents(documents)

    def test_cyclic_dependency_is_rejected(self):
        documents = self.documents()
        documents['metrics.yaml']['metrics'][0]['expression']['dialects'][0]['expression'] = '[Estado de seleccion]'
        with self.assertRaisesRegex(ValueError, "Cyclic measure"):
            self.check_documents(documents)
