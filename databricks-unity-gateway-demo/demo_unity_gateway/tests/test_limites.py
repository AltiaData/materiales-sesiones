import unittest
import contextlib
import io
from unittest.mock import patch
from gateway_client import DemoError
from prueba_limites import run_probe, SEQUENCE

class FakeClient:
    def __init__(self, statuses):
        self.statuses = iter(statuses)
        self.calls = 0
    def chat(self, *args, **kwargs):
        self.calls += 1
        status = next(self.statuses)
        evidence = {"http_status": status}
        if status != 200:
            raise DemoError("simulated test response", evidence=evidence)
        return {"evidence": evidence}

class LimitProbeTests(unittest.TestCase):
    def test_shared_user_mode_never_sends_limit_probe(self):
        from prueba_limites import main
        with patch('prueba_limites.load_demo_environment'), patch('prueba_limites.get_auth_mode', return_value='azure-cli-user'), patch('prueba_limites.GatewayClient') as factory, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([]), 2)
            factory.assert_not_called()
    def test_stop_after_revenue_rejection_and_attention_success(self):
        revenue = FakeClient([200, 200, 200, 429])
        attention = FakeClient([200])
        result = run_probe({"revenue": revenue, "atencion": attention},
                           {"revenue": "a.b.r", "atencion": "a.b.a"}, "test", clock=lambda: 0)
        self.assertEqual(result["attempts"], 5)
        self.assertTrue(result["attention_succeeded_after_rejection"])
        self.assertFalse(result["cause_verified"])
    def test_at_most_twelve_attempts_when_no_limit(self):
        revenue = FakeClient([200] * 10)
        attention = FakeClient([200] * 2)
        result = run_probe({"revenue": revenue, "atencion": attention},
                           {"revenue": "a.b.r", "atencion": "a.b.a"}, "test", clock=lambda: 0)
        self.assertEqual(result["attempts"], len(SEQUENCE))
        self.assertFalse(result["revenue_429_observed"])
    def test_auth_failure_stops_without_retry(self):
        revenue = FakeClient([403])
        attention = FakeClient([200])
        result = run_probe({"revenue": revenue, "atencion": attention},
                           {"revenue": "a.b.r", "atencion": "a.b.a"}, "test", clock=lambda: 0)
        self.assertEqual(result["attempts"], 1)
        self.assertEqual(attention.calls, 0)
    def test_expired_window_sends_nothing(self):
        clock = iter([0.0, 56.0])
        result = run_probe({}, {}, "test", clock=lambda: next(clock))
        self.assertEqual(result["attempts"], 0)

if __name__ == "__main__":
    unittest.main()
