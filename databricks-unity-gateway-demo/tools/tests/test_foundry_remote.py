import importlib.util
from pathlib import Path
import sys
import unittest

PATH = Path(__file__).resolve().parents[1] / 'test_foundry_remote.py'
SPEC = importlib.util.spec_from_file_location('foundry_remote_checks', PATH)
checks = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = checks
SPEC.loader.exec_module(checks)


class RemoteCheckHelpersTests(unittest.TestCase):
    def test_raw_http_parser_keeps_only_safe_headers(self):
        raw = 'HTTP/2.0 200 OK\r\nContent-Type: application/json\r\nSet-Cookie: sensitive\r\nX-Request-Id: safe-id\r\n\r\n{"agent":"revenue"}\n'
        status, headers, body = checks.parse_raw_response(raw)
        self.assertEqual(status, 200)
        self.assertEqual(headers['x-request-id'], 'safe-id')
        self.assertNotIn('set-cookie', headers)
        self.assertEqual(body, {'agent': 'revenue'})

    def test_cli_failure_is_not_interpreted_as_success(self):
        status, _, body = checks.parse_raw_response('ERROR: authentication failed')
        failures = checks.validate_body(checks.CASES[0], status, body)
        self.assertTrue(failures)

    def test_missing_booking_requires_specific_application_failure(self):
        case = next(c for c in checks.CASES if c.name == 'atencion-inexistente')
        self.assertFalse(checks.validate_body(case, 502, {'error': 'MCP_TOOL_ERROR'}))
        self.assertTrue(checks.validate_body(case, 502, {'error': 'DEPENDENCY_FAILED'}))
        self.assertTrue(checks.validate_body(case, 502, {'error': 'MCP_TOOL_ERROR', 'draft': 'fake'}))

    def test_redaction_covers_nested_secrets_and_bearer(self):
        result = checks.sanitized({'client_secret': 'secret', 'items': [{'authorization': 'token'}], 'text': 'Bearer supersecret'})
        self.assertEqual(result['client_secret'], '[REDACTED]')
        self.assertEqual(result['items'][0]['authorization'], '[REDACTED]')
        self.assertNotIn('supersecret', result['text'])

    def test_endpoint_requires_foundry_https_invocations(self):
        endpoint = 'https://test.services.ai.azure.com/api/projects/p/agents/a/endpoint/protocols/invocations?api-version=v1'
        self.assertEqual(checks.valid_endpoint(endpoint), endpoint)
        for value in ['http://test.services.ai.azure.com/protocols/invocations', 'https://evil.example/protocols/invocations',
                      'https://test.services.ai.azure.com/protocols/responses', 'https://u:p@test.services.ai.azure.com/protocols/invocations']:
            with self.assertRaises(ValueError):
                checks.valid_endpoint(value)


if __name__ == '__main__':
    unittest.main()
