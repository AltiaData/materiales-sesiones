"""Offline preparation and acceptance-oracle tests; no agents or credentials."""
import csv
from decimal import Decimal
import importlib.util
import io
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import types
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('codex_demo', Path(__file__).resolve().parents[1] / 'prepare_codex_routing_demo.py')
demo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(demo)


def reference_occupancy(hotels):
    if any(rooms <= 0 or occupied < 0 or occupied > rooms for occupied, rooms in hotels):
        raise ValueError()
    return 100 * sum(o for o, _ in hotels) / sum(r for _, r in hotels) if hotels else 0.0


def reference_allocation(capacity):
    if type(capacity) is not int or capacity < 0:
        raise ValueError()
    candidates = []
    for group in (0, 6):
        for direct in range(9):
            for ota in range(11):
                if group + direct + ota <= capacity:
                    net = (Decimal(800 if group else 0) + direct * Decimal(140)
                           + ota * Decimal(130) * Decimal('0.88'))
                    candidates.append((net, -ota, -group, direct))
    net, neg_ota, neg_group, direct = max(candidates)
    return dict(group=-neg_group, direct=direct, ota=-neg_ota, net_usd=net)


class PreparationTests(unittest.TestCase):
    def test_isolated_equal_inputs_without_fake_observations(self):
        with TemporaryDirectory() as tmp:
            bundle = demo.prepare(Path(tmp))
            manifest = json.loads((bundle / 'manifest.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['harness'], 'Codex')
            self.assertEqual(len(manifest['sessions']), 4)
            for case in demo.CASES:
                folders = [Path(s['directory']) for s in manifest['sessions'] if s['case'] == case]
                for name in ('hotel.py', 'checks.py', 'PROMPT.txt', 'AGENTS.md'):
                    self.assertEqual((folders[0] / name).read_bytes(), (folders[1] / name).read_bytes())
                source = demo.SOURCE / case / 'hotel.py'
                self.assertEqual((folders[0] / 'hotel.py').read_bytes(), source.read_bytes())
                (folders[0] / 'hotel.py').write_text('modified', encoding='utf-8')
                self.assertEqual((folders[1] / 'hotel.py').read_bytes(), source.read_bytes())
            self.assertFalse(list(bundle.rglob('.git')))
            with (bundle / 'observations.csv').open(encoding='utf-8', newline='') as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 4)
            for row in rows:
                for key in demo.FIELDS[3:]:
                    self.assertEqual(row[key], '')

    def test_repeat_preparation_does_not_overwrite(self):
        with TemporaryDirectory() as tmp:
            first, second = demo.prepare(Path(tmp)), demo.prepare(Path(tmp))
            self.assertNotEqual(first, second)
            self.assertTrue((first / 'manifest.json').exists())

    def test_plan_and_check_do_not_launch_tools(self):
        with patch('subprocess.run', side_effect=AssertionError('No processes')), \
                patch.object(demo.shutil, 'which', return_value=None):
            self.assertEqual(demo.plan()['inference_calls'], 0)
            self.assertEqual(demo.check()['inference_calls'], 0)

    def test_exercise_checks_accept_reference_solutions(self):
        hotel = types.ModuleType('hotel')
        hotel.occupancy_pct = reference_occupancy
        hotel.allocate_rooms = reference_allocation
        for case in demo.CASES:
            with self.subTest(case=case), patch.dict('sys.modules', {'hotel': hotel}):
                namespace = runpy.run_path(str(demo.SOURCE / case / 'checks.py'))
                suite = unittest.TestSuite()
                for obj in namespace.values():
                    if isinstance(obj, type) and issubclass(obj, unittest.TestCase):
                        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(obj))
                result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
                self.assertTrue(result.wasSuccessful(), str(result.errors) + str(result.failures))


if __name__ == '__main__':
    unittest.main()
