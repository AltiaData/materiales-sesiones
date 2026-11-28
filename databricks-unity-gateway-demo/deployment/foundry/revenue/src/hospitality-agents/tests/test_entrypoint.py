"""Real Foundry SDK route tests; no network services or credentials."""
import importlib
import importlib.util
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_runtime import environment

try:
    SDK_AVAILABLE = importlib.util.find_spec('azure.ai.agentserver.invocations') is not None
except ModuleNotFoundError:
    SDK_AVAILABLE = False


@unittest.skipUnless(SDK_AVAILABLE, 'Run with the isolated hospitality-agents .venv for SDK tests')
class EntrypointTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, {**environment(), 'OTEL_SDK_DISABLED': 'true'}, clear=True):
            cls.module = importlib.import_module('main')

    async def test_real_sdk_dispatches_invocation_and_sets_context_headers(self):
        with patch.object(self.module.runtime, 'invoke', AsyncMock(return_value=(200, {'agent': 'revenue'}))) as invoke:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(self.module.app), base_url='http://test') as client:
                response = await client.post('/invocations?agent_session_id=local-test', json={})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['agent'], 'revenue')
            from azure.ai.agentserver.invocations._constants import InvocationConstants
            self.assertEqual(response.headers[InvocationConstants.SESSION_ID_HEADER], 'local-test')
            invoke.assert_awaited_once_with({})

    async def test_invalid_json_does_not_dispatch(self):
        with patch.object(self.module.runtime, 'invoke', AsyncMock()) as invoke:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(self.module.app), base_url='http://test') as client:
                response = await client.post('/invocations', content='{invalid')
            self.assertEqual(response.status_code, 400)
            invoke.assert_not_awaited()

    async def test_oversize_body_is_rejected_before_dispatch(self):
        with patch.object(self.module.runtime, 'invoke', AsyncMock()) as invoke:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(self.module.app), base_url='http://test') as client:
                response = await client.post('/invocations', content=b'x' * 16385)
            self.assertEqual(response.status_code, 413)
            invoke.assert_not_awaited()

    async def test_health_probes_do_not_load_secrets(self):
        with patch.object(self.module.runtime, '_configuration') as config:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(self.module.app), base_url='http://test') as client:
                response = await client.get('/readiness')
            self.assertEqual(response.status_code, 200)
            config.assert_not_called()
