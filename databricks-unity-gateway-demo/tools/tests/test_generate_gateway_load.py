"""Offline tests for real cost-control failure modes. No network or credentials."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from decimal import Decimal
import importlib.util
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('load_demo', Path(__file__).resolve().parents[1] / 'generate_gateway_load.py')
demo = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(demo)


def budget_fixture():
    return {'budget_configuration_id': 'budget', 'display_name': 'test',
        'resource_type': 'BUDGET_RESOURCE_TYPE_UNITY_AI_GATEWAY',
        'filter': {'workspace_id': {'operator': 'IN', 'values': [int(demo.WORKSPACE)]}},
        'alert_configurations': [{'scope_type': 'ALERT_CONFIGURATION_SCOPE_TYPE_SHARED',
            'time_period': 'MONTH', 'quantity_type': 'LIST_PRICE_DOLLARS_USD', 'quantity_threshold': '50',
            'action_configurations': [{'action_type': 'BLOCK_USAGE'}]}]}


def spend_fixture(percent='0.0'):
    return {'alert_spend_statuses': [{'scope_type': 'ALERT_CONFIGURATION_SCOPE_TYPE_SHARED',
                                    'time_period': 'MONTH', 'percent_consumed': percent}]}


def route_fixture(service):
    return {'config': {'routing': {'destinations': [{
        'destination_type': 'DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL', 'traffic_percentage': 100,
        'pay_per_token_config': {'model': demo.MODELS[service][0]}, 'is_deleted': False}]}}}


class FakeApi:
    def __init__(self, state, fail_at=None, missing_usage=False):
        self.state, self.fail_at, self.missing_usage = state, fail_at, missing_usage
        self.calls = 0

    def routes(self):
        pass

    def budget(self, *_):
        return demo.budget_summary(budget_fixture(), spend_fixture())

    def chat(self, item, run_id):
        self.calls += 1
        # Prove a reservation is durable before an attempted paid request.
        ledger = json.loads((self.state / 'ledger.json').read_text())
        assert ledger['attempts'] >= self.calls
        assert Decimal(ledger['reserved_usd']) > 0
        if self.calls == self.fail_at:
            raise TimeoutError('PRIVATE_TOKEN_MUST_NOT_APPEAR')
        result = {'choices': [{'finish_reason': 'stop', 'message': {
            'content': json.dumps({'answer': item['expected_answer']})}}]}
        if not self.missing_usage:
            result['usage'] = {'prompt_tokens': 100, 'completion_tokens': 60}
        return result, {'latency_ms': 20, 'http_status': 200}


class LoadControlsTests(unittest.TestCase):
    def test_plan_is_offline_and_defaults_to_no_inference(self):
        with patch.object(demo, 'Api', side_effect=AssertionError('network')), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(demo.main([]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data['maximum_requests'], 120)
        self.assertEqual(data['network_calls'], 0)
        self.assertLess(Decimal(data['reserved_upper_estimate_usd']), Decimal('2'))

    def test_nonfinite_money_and_over_five_are_rejected(self):
        for value in ['NaN', 'Infinity', '-0.01']:
            with self.assertRaises(demo.StopLoad):
                demo.money(value)
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            demo.main(['run', '--max-usd', '5'])

    def test_same_prompt_in_both_strategies_and_cheap_model_only_for_easy(self):
        for i in range(4):
            a, b = demo.task_pair(i, 384)
            self.assertEqual(a['messages'], b['messages'])
            routed = next(x for x in (a, b) if x['strategy'] == 'rule_routed')
            self.assertEqual(routed['service'], demo.CHEAP if i < 3 else demo.STRONG)

    def test_routes_reject_external_model_fallbacks_and_added_policies(self):
        valid = route_fixture(demo.STRONG)
        demo.check_service(demo.STRONG, valid)
        variants = []
        x = deepcopy(valid)
        x['config']['routing']['destinations'].append(deepcopy(x['config']['routing']['destinations'][0]))
        variants.append(x)
        x = deepcopy(valid)
        x['config']['routing']['destinations'][0]['pay_per_token_config']['model'] = 'expensive'
        variants.append(x)
        x = deepcopy(valid)
        x['config']['guardrails'] = {'enabled': True}
        variants.append(x)
        for x in variants:
            with self.assertRaises(demo.StopLoad):
                demo.check_service(demo.STRONG, x)

    def test_budget_rounding_is_an_interval_not_zero_spend(self):
        result = demo.budget_summary(budget_fixture(), spend_fixture())
        self.assertEqual(list(map(Decimal, result['reported_spend_interval_usd'])), [Decimal('0'), Decimal('.05')])
        self.assertEqual(Decimal(result['remaining_lower_estimate_usd']), Decimal('49.95'))

    def test_tag_filtered_other_workspace_and_exhausted_budgets_stop(self):
        for filt in [{'tags': [{'key': 'team'}]}, {'workspace_id': {'operator': 'IN', 'values': [123]}}]:
            b = budget_fixture()
            b['filter'] = filt
            with self.assertRaises(demo.StopLoad):
                demo.budget_summary(b, spend_fixture())
        with self.assertRaises(demo.StopLoad):
            demo.budget_summary(budget_fixture(), spend_fixture('100'))

    def test_ledger_survives_restart_and_cannot_cross_campaign_limit(self):
        with TemporaryDirectory() as directory:
            state = Path(directory)
            demo.Ledger(state, 'account').reserve(Decimal('3.99'), 'r1')
            ledger = demo.Ledger(state, 'account')
            with self.assertRaises(demo.StopLoad):
                ledger.reserve(Decimal('.02'), 'r2')
            self.assertEqual(demo.Ledger(state, 'account').total, Decimal('3.99'))

    def test_lock_prevents_concurrent_runs(self):
        with TemporaryDirectory() as directory:
            state = Path(directory)
            with demo.exclusive_state(state):
                with self.assertRaises(demo.StopLoad):
                    with demo.exclusive_state(state):
                        pass
            self.assertFalse((state / 'load.lock').exists())

    def test_failed_reservation_persistence_cannot_send_inference(self):
        with TemporaryDirectory() as directory:
            state = Path(directory)
            ledger = demo.Ledger(state, 'account')
            with patch.object(demo.os, 'replace', side_effect=PermissionError()), patch.object(demo.time, 'sleep'):
                with self.assertRaises(PermissionError):
                    ledger.reserve(Decimal('.01'), 'run')
            self.assertFalse((state / 'ledger.json').exists())

    def execute_fake(self, directory, **kwargs):
        state = Path(directory) / 'state'
        output = Path(directory) / 'output'
        api = FakeApi(state, **kwargs)
        args = SimpleNamespace(pairs=5, max_tokens=384, max_usd=Decimal('.07'), interval=1)
        settings = {'account_id': 'account', 'budget_id': 'budget', 'dbu_price_usd': '0.084'}
        with redirect_stdout(io.StringIO()):
            code = demo.run_load(api, args, settings, directory=output, state=state, sleep=lambda _: None)
        return api, code, output, state

    def test_timeout_keeps_reservation_stops_without_retry_and_sanitizes_error(self):
        with TemporaryDirectory() as directory:
            api, code, output, state = self.execute_fake(directory, fail_at=2)
            self.assertEqual(api.calls, 2)
            self.assertEqual(code, 2)
            self.assertGreater(demo.Ledger(state, 'account').total, Decimal('.02'))
            self.assertNotIn('PRIVATE_TOKEN', (output / 'summary.json').read_text())
            comparison = json.loads((output / 'comparison.json').read_text())
            self.assertEqual(comparison['strategies']['fixed']['completed_pairs'], 0)

    def test_missing_usage_stops_after_one_request(self):
        with TemporaryDirectory() as directory:
            api, code, *_ = self.execute_fake(directory, missing_usage=True)
            self.assertEqual((api.calls, code), (1, 2))

    def test_run_cap_stops_on_pair_boundary_and_never_reclaims_reservations(self):
        with TemporaryDirectory() as directory:
            api, code, output, state = self.execute_fake(directory)
            self.assertEqual(code, 0, (output / 'summary.json').read_text())
            self.assertEqual(api.calls % 2, 0)
            self.assertLess(api.calls, 10)
            self.assertLessEqual(demo.Ledger(state, 'account').total, Decimal('.07'))
            summary = json.loads((output / 'summary.json').read_text())
            self.assertEqual(summary['status'], 'run_limit_reached')
            self.assertTrue((output / 'report.md').is_file())

    def test_tokens_above_cap_and_boolean_counts_stop(self):
        item = demo.task_pair(0, 384)[0]
        for inputs, outputs in [(True, 1), (100, 385), (100000, 1)]:
            with self.assertRaises(demo.StopLoad):
                demo.observe_response(item, {'usage': {'prompt_tokens': inputs, 'completion_tokens': outputs}}, '.084')


if __name__ == '__main__':
    unittest.main()
