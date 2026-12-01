import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from codex_inference_binding import bind_codex, DEFAULT_MODEL


class BindingTests(unittest.TestCase):
    def test_scoped_binding_preserves_other_configuration(self):
        original = {'providers': {'other': {'kind': 'local'}}, 'inference': {
            'harnesses': {'other-agent': {'provider': 'other'}}}, 'server': 'existing'}
        result = bind_codex(original)
        self.assertNotIn('codex-native', original['inference']['harnesses'])
        self.assertEqual(result['providers'], original['providers'])
        self.assertEqual(result['inference']['harnesses']['other-agent'],
                         original['inference']['harnesses']['other-agent'])
        self.assertEqual(result['server'], 'existing')

    def test_only_uc_default_is_allowed_and_restarts_are_idempotent(self):
        result = bind_codex({})
        binding = result['inference']['harnesses']['codex-native']
        self.assertEqual(binding['default_model'], DEFAULT_MODEL)
        self.assertEqual(binding['model_allowlist'], [DEFAULT_MODEL])
        self.assertEqual(bind_codex(result), result)


if __name__ == '__main__':
    unittest.main()
