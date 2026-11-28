"""Revenue agent on Databricks Apps; a fixed workflow exposed through MCP.

Databricks Apps authenticates callers and enforces CAN USE before this server.
The app's injected service principal credentials are used for SQL/model calls.
"""
import asyncio
import logging
import os
from pathlib import Path
import sys
import time
import uuid

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.routing import Route

CORE = Path(__file__).with_name('core')
if not CORE.exists():
    CORE = Path(__file__).resolve().parents[2] / 'demo_unity_gateway'
sys.path.insert(0, str(CORE))
from revenue_demo import build_report
from gateway_client import DemoError

logger = logging.getLogger('revenue_agent')
logging.basicConfig(level=logging.INFO)
logging.getLogger('httpx').setLevel(logging.WARNING)
logging.getLogger('databricks').setLevel(logging.WARNING)


def runtime_values(env=None):
    env = os.environ if env is None else env
    # Credentials are generated/injected by Databricks Apps, never by callers.
    host = env['DATABRICKS_HOST']
    if not host.startswith('https://'):
        host = 'https://' + host
    values = {
        'MALLORCA_AUTH_MODE': 'oauth-m2m',
        'MALLORCA_CATALOG': 'mallorca_hospitality',
        'REVENUE_MODEL_SERVICE': 'mallorca_hospitality.ai.revenue_llm',
        'REVENUE_DB_HOST': host,
        'REVENUE_DB_CLIENT_ID': env['DATABRICKS_CLIENT_ID'],
        'REVENUE_DB_CLIENT_SECRET': env['DATABRICKS_CLIENT_SECRET'],
        'REVENUE_SQL_WAREHOUSE_ID': env['REVENUE_SQL_WAREHOUSE_ID'],
    }
    if any(not v for v in values.values()):
        raise ValueError('Missing Databricks Apps runtime configuration')
    return values


class RevenueRuntime:
    def __init__(self, *, runner=build_report, configuration=runtime_values):
        self.runner, self.configuration = runner, configuration
        self.capacity = asyncio.Semaphore(2)

    async def invoke(self, request_id):
        run_id = str(uuid.uuid4())
        started = time.monotonic()
        result = dict(status=400, body={'error': 'INVALID_REQUEST', 'agent': 'revenue', 'run_id': run_id},
                      runtime='databricks_apps', invocation_id=run_id, session_id=None,
                      session_cleanup='not_applicable', request_id=None, elapsed_ms=0)
        try:
            if not isinstance(request_id, str) or str(uuid.UUID(request_id)) != request_id:
                raise ValueError
        except (ValueError, TypeError, AttributeError):
            return result
        result['request_id'] = request_id
        phase = 'configuration'
        try:
            async with self.capacity:
                values = self.configuration()
                phase = 'analysis'
                report = await asyncio.to_thread(self.runner, offline=False, env=values, run_id=run_id)
            report['agent_runtime'] = 'databricks_apps'
            report['gateway_governance'] = 'Agent exposed as MCP through Unity Gateway; its model call also uses Unity Gateway. SQL uses Unity Catalog and the warehouse.'
            result.update(status=200, body={'agent': 'revenue', 'run_id': run_id, 'report': report})
        except Exception as error:
            category = type(error).__name__
            if isinstance(error, DemoError):
                safe_categories = {'Host no válido': 'INVALID_WORKSPACE_HOST',
                    'No se pudo configurar OAuth': 'OAUTH_CONFIGURATION',
                    'No se pudo obtener o renovar': 'OAUTH_TOKEN',
                    'La consulta SQL': 'SQL_EXECUTION', 'HTTP ': 'UPSTREAM_HTTP',
                    'Error de conexión': 'UPSTREAM_TRANSPORT'}
                category = next((code for prefix, code in safe_categories.items() if str(error).startswith(prefix)), 'ANALYSIS_CONTRACT')
            result.update(status=502, body={'error': 'DEPENDENCY_FAILED', 'agent': 'revenue', 'run_id': run_id,
                'failure_phase': phase, 'failure_category': category})
            logger.warning('request_id=%s failure_phase=%s failure_category=%s', request_id, phase, category)
        result['elapsed_ms'] = round((time.monotonic() - started) * 1000)
        logger.info('request_id=%s run_id=%s runtime=databricks_apps status=%s elapsed_ms=%s',
                    request_id, run_id, result['status'], result['elapsed_ms'])
        return result


def create_app(*, runtime=None, public_host=None):
    runtime = runtime or RevenueRuntime()
    public_host = public_host or os.environ.get('REVENUE_PUBLIC_HOST', 'localhost')
    server = FastMCP('Mallorca Revenue Agent', stateless_http=True, json_response=True,
                     streamable_http_path='/api/mcp',
                     transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
                         allowed_hosts=[public_host, public_host + ':443', 'localhost:*', '127.0.0.1:*'],
                         allowed_origins=['https://' + public_host]))

    @server.tool(name='ejecutar_revenue')
    async def ejecutar_revenue(request_id: str) -> dict:
        """Run the fixed Revenue analysis of the installed synthetic Mallorca scenario.

        request_id must be a lowercase UUID correlation identifier. No custom
        SQL, model endpoint, user credentials or instructions are accepted.
        """
        return await runtime.invoke(request_id)

    app = server.streamable_http_app()

    async def health(request):
        return JSONResponse({'status': 'ok', 'agent': 'revenue', 'runtime': 'databricks_apps'})

    app.routes.extend([Route('/', health), Route('/api/healthz', health)])
    return app


app = create_app()

if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=int(os.environ.get('DATABRICKS_APP_PORT', '8000')), access_log=False)
