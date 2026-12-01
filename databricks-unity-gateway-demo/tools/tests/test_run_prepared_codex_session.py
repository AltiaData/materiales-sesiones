from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import run_prepared_codex_session as runner


class PreflightTests(unittest.TestCase):
    def api(self, *documents):
        api = Mock()
        api.http.get.side_effect = [Mock(json=Mock(return_value=d)) for d in documents]
        return api

    def test_unsupported_routes_block_before_any_prompt(self):
        api = self.api({'smart_routing_enabled': True, 'smart_routing_sources': {'external': True}})
        api.call.return_value = {'is_supported': False}
        with self.assertRaisesRegex(ValueError, 'no eligible Codex routes'):
            runner.preflight(api)
        api.http.post.assert_not_called()

    def test_disabled_routing_blocks(self):
        api = self.api({'smart_routing_enabled': False})
        with self.assertRaisesRegex(ValueError, 'Smart Routing unavailable'):
            runner.preflight(api)
        api.http.post.assert_not_called()

    def test_missing_routing_source_blocks(self):
        api = self.api({
            'smart_routing_enabled': True, 'smart_routing_sources': {'external': False, 'oss': False}})
        with self.assertRaises(ValueError):
            runner.preflight(api)

    def test_available_route_checks_validation_without_inference(self):
        api = self.api({
            'smart_routing_enabled': True, 'smart_routing_sources': {'oss': True}})
        api.call.return_value = {'is_supported': True}
        runner.preflight(api)
        api.http.post.assert_not_called()
        self.assertEqual(api.call.call_args.args[1], '/ai-gateway/routing/v1/routes:validate')

    def test_published_fixed_model_does_not_require_picker(self):
        api = self.api({'coding_agent_configs': [{'enabled_agents': [{
            'agent': 'CODING_AGENT_CODEX', 'config': {'models': {'model_services': ['system.ai.test']}}}]}]})
        runner.preflight(api, strategy='fixed', model='system.ai.test')
        api.http.post.assert_not_called()

    def test_fixed_model_cannot_use_unpublished_fallback(self):
        api = self.api({'coding_agent_configs': []})
        with self.assertRaisesRegex(ValueError, 'not published'):
            runner.preflight(api, strategy='fixed', model='gpt-default')
        api.http.post.assert_not_called()

    def test_fixed_model_is_required(self):
        api = self.api()
        with self.assertRaisesRegex(ValueError, 'explicit model'):
            runner.preflight(api, strategy='fixed')
        api.http.get.assert_not_called()


if __name__ == '__main__':
    unittest.main()
