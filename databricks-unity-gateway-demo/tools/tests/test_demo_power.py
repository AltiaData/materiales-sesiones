import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('demo_power', Path(__file__).parents[1] / 'demo_power.py')
power = importlib.util.module_from_spec(spec)
spec.loader.exec_module(power)


def inventory():
    return dict(app_compute='ACTIVE', app_status='RUNNING', warehouse_state='STOPPED',
                warehouse_auto_stop_mins=10, containers={name: dict(
                    name=name, latest=name + '--r1', mode='Single', min_replicas=1,
                    revisions=[dict(name=name + '--r1', active=True),
                               dict(name=name + '--old', active=False)]) for name in power.CONTAINERS})


class FakeCloud:
    def __init__(self):
        self.current = inventory()
        self.calls = []
        self.fail = False

    def inventory(self):
        return copy.deepcopy(self.current)

    def revision(self, name, revision, active):
        self.calls.append(('revision', name, revision, active))
        if self.fail:
            raise RuntimeError('Simulated network failure')
        for r in self.current['containers'][name]['revisions']:
            if r['name'] == revision:
                r['active'] = active

    def app(self, active):
        self.calls.append(('app', active))
        self.current.update(app_compute='ACTIVE' if active else 'STOPPED',
                            app_status='RUNNING' if active else 'STOPPED')

    def warehouse(self, active):
        self.calls.append(('warehouse', active))
        self.current['warehouse_state'] = 'RUNNING' if active else 'STOPPED'


class PowerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'state.json'
        self.cloud = FakeCloud()

    def run_action(self, action, **kwargs):
        power.operate(self.cloud, action, self.path, **kwargs)

    def test_stop_and_restore_exact_active_revisions_and_compute(self):
        initial = self.cloud.inventory()
        self.run_action('Detener')
        self.assertEqual(self.cloud.calls[0][1], 'mallorca-demo-portal')
        self.assertEqual(self.cloud.current['app_compute'], 'STOPPED')
        self.run_action('Arrancar')
        self.assertEqual(self.cloud.inventory(), initial)
        self.assertEqual(self.cloud.calls[-1][1], 'mallorca-demo-portal')
        self.assertFalse(any(c[0] == 'warehouse' for c in self.cloud.calls))
        self.assertEqual(json.loads(self.path.read_text())['phase'], 'restored')

    def test_repeat_stop_does_not_overwrite_original_snapshot(self):
        self.run_action('Detener')
        before = json.loads(self.path.read_text())['before']
        count = len(self.cloud.calls)
        self.run_action('Detener')
        self.assertEqual(len(self.cloud.calls), count)
        self.assertEqual(json.loads(self.path.read_text())['before'], before)
        self.run_action('Arrancar')
        self.assertEqual(self.cloud.current['app_compute'], 'ACTIVE')

    def test_dry_run_and_status_do_not_write_or_mutate(self):
        self.run_action('Estado')
        self.run_action('Detener', dry_run=True, include_warehouse=True)
        self.assertFalse(self.path.exists())
        self.assertEqual(self.cloud.calls, [])

    def test_running_shared_warehouse_untouched_by_default(self):
        self.cloud.current['warehouse_state'] = 'RUNNING'
        self.run_action('Detener')
        self.assertEqual(self.cloud.current['warehouse_state'], 'RUNNING')

    def test_optional_running_warehouse_is_restored_first(self):
        self.cloud.current['warehouse_state'] = 'RUNNING'
        self.run_action('Detener', include_warehouse=True)
        self.assertEqual(self.cloud.calls[-1], ('warehouse', False))
        self.cloud.calls.clear()
        self.run_action('Arrancar')
        self.assertEqual(self.cloud.calls[0], ('warehouse', True))

    def test_already_stopped_app_and_warehouse_are_not_started(self):
        self.cloud.current.update(app_compute='STOPPED', app_status='STOPPED')
        self.run_action('Detener', include_warehouse=True)
        self.run_action('Arrancar')
        self.assertFalse(any(c[0] in ('warehouse', 'app') for c in self.cloud.calls))

    def test_start_requires_snapshot(self):
        with self.assertRaisesRegex(RuntimeError, 'No hay estado'):
            self.run_action('Arrancar')
        self.assertEqual(self.cloud.calls, [])

    def test_failed_stop_preserves_snapshot_for_resume(self):
        self.cloud.fail = True
        with self.assertRaises(RuntimeError):
            self.run_action('Detener')
        self.assertEqual(json.loads(self.path.read_text())['phase'], 'stopping')
        self.cloud.fail = False
        self.run_action('Detener')
        self.run_action('Arrancar')
        self.assertEqual(self.cloud.inventory(), inventory())

    def test_new_deployment_blocks_restore_before_any_write(self):
        self.run_action('Detener')
        self.cloud.calls.clear()
        self.cloud.current['containers']['booking-mcp']['latest'] = 'booking-mcp--new'
        with self.assertRaisesRegex(RuntimeError, 'otra revision'):
            self.run_action('Arrancar')
        self.assertEqual(self.cloud.calls, [])

    def test_partial_start_is_resumable_without_replacing_snapshot(self):
        self.run_action('Detener')
        self.cloud.fail = True
        with self.assertRaises(RuntimeError):
            self.run_action('Arrancar')
        self.assertEqual(json.loads(self.path.read_text())['phase'], 'starting')
        with self.assertRaisesRegex(RuntimeError, 'Arranque incompleto'):
            self.run_action('Detener')
        self.cloud.fail = False
        self.run_action('Arrancar')
        self.assertEqual(self.cloud.inventory(), inventory())

    def test_unapplied_cloud_change_is_not_reported_as_success(self):
        self.cloud.revision = lambda *args: None
        with self.assertRaisesRegex(RuntimeError, 'Estado final aun no confirmado'):
            self.run_action('Detener')
        self.assertEqual(json.loads(self.path.read_text())['phase'], 'stopping')

    def test_invalid_scope_blocks_restore(self):
        self.run_action('Detener')
        s = json.loads(self.path.read_text())
        s['scope']['group'] = 'foreign-group'
        self.path.write_text(json.dumps(s))
        self.cloud.calls.clear()
        with self.assertRaisesRegex(RuntimeError, 'no corresponde'):
            self.run_action('Arrancar')
        self.assertEqual(self.cloud.calls, [])

    def test_cannot_change_warehouse_scope_mid_cycle(self):
        self.run_action('Detener')
        with self.assertRaisesRegex(RuntimeError, 'misma opcion'):
            self.run_action('Detener', include_warehouse=True)

    def test_lock_excludes_second_operator(self):
        with power.exclusive(self.path):
            with self.assertRaisesRegex(RuntimeError, 'bloqueo'):
                with power.exclusive(self.path):
                    self.fail('lock was not exclusive')
        self.assertFalse(self.path.with_suffix('.lock').exists())

    def test_transitional_compute_does_not_create_snapshot(self):
        self.cloud.current['app_compute'] = 'STARTING'
        with self.assertRaisesRegex(RuntimeError, 'transicion'):
            self.run_action('Detener')
        self.assertFalse(self.path.exists())

    def test_completed_start_does_not_reactivate_later_stopped_app(self):
        self.run_action('Detener')
        self.run_action('Arrancar')
        self.cloud.current.update(app_compute='STOPPED', app_status='STOPPED')
        self.cloud.calls.clear()
        self.run_action('Arrancar')
        self.assertEqual(self.cloud.calls, [])


if __name__ == '__main__':
    unittest.main()
