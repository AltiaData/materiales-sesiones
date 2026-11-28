import importlib.util
from copy import deepcopy
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('gateway_limits_checks',
    Path(__file__).resolve().parents[1] / 'test_gateway_limits_remote.py')
checks = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(checks)


class FakeAdmin:
    def __init__(self):
        self.resources = {service: {'etag': '1', 'config': {'routing': {'untouched': True}}}
                          for service in checks.SERVICES.values()}
        self.calls = []
        self.fail_second_after_apply = False

    def get(self, service):
        return deepcopy(self.resources[service])

    def patch(self, service, rules, etag):
        current = self.resources[service]
        assert current['etag'] == etag
        self.calls.append((service, deepcopy(rules)))
        current['config']['rate_limits'] = deepcopy(rules)
        current['etag'] = str(int(etag) + 1)
        if self.fail_second_after_apply and len(self.calls) == 2:
            raise TimeoutError('Response lost after mutation')


class LimitTransactionTests(unittest.TestCase):
    principals = {'revenue': 'rev-id', 'atencion': 'att-id'}

    def test_rest_string_int64_quotas_are_equivalent_but_conflicts_are_not(self):
        self.assertTrue(checks.equal_rules([{'requests': '3', 'tokens': '5000'}],
                                           [{'requests': 3, 'tokens': 5000}]))
        self.assertFalse(checks.equal_rules([{'requests': '4'}], [{'requests': 3}]))
        self.assertFalse(checks.equal_rules([{'principal': '123'}], [{'principal': 123}]))

    def test_preserves_unrelated_and_token_limits(self):
        original = [{'key': 'RATE_LIMIT_KEY_SERVICE', 'requests': 90},
                    {'key': checks.SP_KEY, 'principal': 'rev-id',
                     'renewal_period': checks.MINUTE, 'requests': 8, 'tokens': 5000}]
        result = checks.with_qpm(original, 'rev-id', 3)
        self.assertEqual(result[0], original[0])
        self.assertEqual(result[1]['tokens'], 5000)
        self.assertEqual(result[1]['requests'], 3)
        self.assertEqual(original[1]['requests'], 8)

    def test_success_restores_empty_rules_and_preserves_routing(self):
        admin = FakeAdmin()
        evidence = {}
        result = checks.temporary_limits(admin, self.principals, lambda: {'attempts': 5},
                                         lambda name, body: evidence.update({name: body}))
        self.assertEqual(result['probe']['attempts'], 5)
        self.assertEqual(len(admin.calls), 4)
        self.assertTrue(all(x['verified'] for x in result['restoration'].values()))
        for resource in admin.resources.values():
            self.assertEqual(resource['config']['rate_limits'], [])
            self.assertTrue(resource['config']['routing']['untouched'])
        self.assertIn('revenue-before', evidence)
        self.assertIn('atencion-restored', evidence)

    def test_uncertain_second_patch_restores_both_services(self):
        admin = FakeAdmin()
        admin.fail_second_after_apply = True
        result = checks.temporary_limits(admin, self.principals,
            lambda: self.fail('Must not probe partial configuration'), lambda *_: None)
        self.assertEqual(result['error_type'], 'TimeoutError')
        self.assertTrue(all(x['verified'] for x in result['restoration'].values()))
        self.assertEqual(len(admin.calls), 4)

    def test_probe_exception_still_restores(self):
        admin = FakeAdmin()
        def probe():
            raise ConnectionError('Do not print credential-bearing transport errors')
        result = checks.temporary_limits(admin, self.principals, probe, lambda *_: None)
        self.assertEqual(result['error_type'], 'ConnectionError')
        self.assertTrue(all(x['verified'] for x in result['restoration'].values()))

    def test_concurrent_rate_edit_is_preserved_and_reported(self):
        admin = FakeAdmin()
        def probe():
            admin.resources[checks.SERVICES['revenue']]['config']['rate_limits'][0]['requests'] = 17
            return {'attempts': 1}
        result = checks.temporary_limits(admin, self.principals, probe, lambda *_: None)
        self.assertFalse(result['restoration']['revenue']['verified'])
        self.assertTrue(result['restoration']['atencion']['verified'])
        self.assertEqual(admin.resources[checks.SERVICES['revenue']]['config']['rate_limits'][0]['requests'], 17)

    def test_no_etag_means_no_mutations(self):
        admin = FakeAdmin()
        admin.resources[checks.SERVICES['revenue']]['etag'] = None
        with self.assertRaises(ValueError):
            checks.temporary_limits(admin, self.principals, lambda: None, lambda *_: None)
        self.assertEqual(admin.calls, [])


if __name__ == '__main__':
    unittest.main()
