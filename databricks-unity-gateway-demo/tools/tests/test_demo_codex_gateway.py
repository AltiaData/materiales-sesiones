import json
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
import urllib.request
import urllib.error
from unittest.mock import Mock, patch
from decimal import Decimal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo_codex_gateway as demo


class BoundedDemoTests(unittest.TestCase):
    def request(self, **overrides):
        return dict({'model': demo.MODEL, 'input': [{'role': 'user', 'content': [
            {'type': 'input_text', 'text': 'Synthetic occupancy example'}]}]}, **overrides)

    def test_output_tools_and_retries_cannot_expand_request(self):
        result = json.loads(demo.bounded_request(self.request(
            max_output_tokens=1000000, tools=[{'type': 'web_search'}], background=True)))
        self.assertEqual(result['max_output_tokens'], 1024)
        self.assertNotIn('tools', result)
        self.assertNotIn('parallel_tool_calls', result)
        self.assertNotIn('background', result)

    def test_developer_instructions_are_preserved(self):
        body = self.request(instructions='Base instruction')
        body['input'].insert(0, {'role': 'developer', 'content': [
            {'type': 'input_text', 'text': 'Keep this instruction'}]})
        result = json.loads(demo.bounded_request(body))
        self.assertIn('Keep this instruction', result['instructions'])
        self.assertIn('Base instruction', result['instructions'])
        self.assertEqual([x['role'] for x in result['input']], ['user'])

    def test_unpriced_model_and_images_are_rejected(self):
        with self.assertRaises(demo.StopLoad):
            demo.bounded_request(self.request(model='other'))
        with self.assertRaises(demo.StopLoad):
            demo.bounded_request(self.request(input=[{'role': 'user', 'content': [
                {'type': 'input_image', 'image_url': 'https://example.com/image.png'}]}]))

    def test_adjacent_user_messages_preserve_both_contents(self):
        body = self.request()
        body['input'].append({'role': 'user', 'content': [{'type': 'input_text', 'text': 'Actual task'}]})
        result = json.loads(demo.bounded_request(body))
        self.assertEqual(len(result['input']), 1)
        self.assertEqual([x['text'] for x in result['input'][0]['content']],
                         ['Synthetic occupancy example', 'Actual task'])

    def test_code_checker_rejects_file_access(self):
        with self.assertRaises(demo.StopLoad):
            demo.check_answer('def occupancy_percent(a,b):\n return open("secret").read()')

    def test_oversized_request_rejected(self):
        body = self.request()
        body['input'][0]['content'][0]['text'] = 'x' * demo.MAX_BYTES
        with self.assertRaises(demo.StopLoad):
            demo.bounded_request(body)

    def test_reservation_covers_envelope_and_fails_closed_at_campaign_limit(self):
        amount = demo.reserve_for(demo.MAX_BYTES)
        self.assertLess(amount, Decimal('.021'))
        with tempfile.TemporaryDirectory() as directory:
            ledger = demo.Ledger(Path(directory), 'test')
            ledger.reserve(demo.HARD_LIMIT - Decimal('.01'), 'earlier')
            with self.assertRaises(demo.StopLoad):
                ledger.reserve(amount, 'blocked')
            self.assertEqual(demo.Ledger(Path(directory), 'test').total, demo.HARD_LIMIT - Decimal('.01'))

    def test_native_validation_keeps_codex_and_does_not_select(self):
        api = Mock()
        api.call.return_value = {'is_supported': False, 'metadata': {
            'routing_unsupported_reason': 'insufficient_eligible_options'}}
        with tempfile.TemporaryDirectory() as directory:
            with patch('builtins.print'):
                self.assertEqual(demo.smart_demo(api, Path(directory)), 2)
            result = json.loads((Path(directory) / 'summary.json').read_text())
            self.assertFalse(result['native_routing_executed'])
            self.assertEqual(result['inference_requests'], 0)
        args = api.call.call_args.args
        self.assertEqual(args[1], '/ai-gateway/routing/v1/routes:validate')
        self.assertEqual({r['harness'] for r in args[2]['route_options']}, {'codex'})
        api.call.assert_called_once()

    def test_transport_rejects_second_request_and_reserves_before_forwarding(self):
        api = Mock()
        api.headers.return_value = {}
        api.budget.return_value = {}
        api.call.return_value = {'config': {'routing': {'destinations': [{
            'destination_type': 'DESTINATION_TYPE_PAY_PER_TOKEN_FOUNDATION_MODEL',
            'traffic_percentage': 100,
            'pay_per_token_config': {'model': 'models/system.ai.gemma-3-12b-it'}}]}}}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / 'run'
            out.mkdir()
            state = root / 'state'
            response = Mock(status_code=200, headers={'content-type': 'text/event-stream'})
            response.iter_bytes.return_value = iter([b'data: [DONE]\n\n'])

            def upstream(*args, **kwargs):
                self.assertGreater(demo.Ledger(state, 'test').total, 0)
                self.assertEqual(args[1], demo.HOST + '/ai-gateway/codex/v1/responses')
                context = Mock()
                context.__enter__ = Mock(return_value=response)
                context.__exit__ = Mock(return_value=False)
                return context

            api.http.stream.side_effect = upstream

            def local_cli(*args, **kwargs):
                config = tomllib.loads((out / 'codex-home/config.toml').read_text())
                url = config['model_providers']['unity_demo']['base_url'] + '/responses'
                headers = {'Authorization': 'Bearer ' + kwargs['env']['ALTIA_DEMO_TRANSPORT_KEY'],
                           'Content-Type': 'application/json', 'session-id': 'test-session'}
                request = urllib.request.Request(url, data=json.dumps(self.request()).encode(), headers=headers)
                with urllib.request.urlopen(request) as result:
                    self.assertEqual(result.status, 200)
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(request)
                self.assertEqual(error.exception.code, 429)
                return Mock(returncode=1)  # No simulated answer claimed as successful code.

            with patch.object(demo, 'STATE', state), patch.object(demo, 'load_settings', return_value={
                    'account_id': 'test', 'budget_id': 'test', 'dbu_price_usd': '.084'}), \
                    patch.object(demo, 'codex_command', return_value=['codex']), \
                    patch('run_prepared_codex_session.preflight'), \
                    patch.object(demo.subprocess, 'run', side_effect=local_cli), patch('builtins.print'):
                demo.fixed_demo(api, out)
            api.http.stream.assert_called_once()
            summary = json.loads((out / 'summary.json').read_text())
            self.assertEqual(summary['upstream_requests'], 1)
            self.assertEqual(summary['client_session_id'], 'test-session')


if __name__ == '__main__':
    unittest.main()
