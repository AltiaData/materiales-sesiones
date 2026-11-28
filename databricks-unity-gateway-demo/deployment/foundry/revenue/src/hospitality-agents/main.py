"""Microsoft Foundry Invocations 2.0.0 entrypoint."""
import json
import os

from azure.ai.agentserver.invocations import InvocationAgentServerHost
from starlette.requests import Request
from starlette.responses import JSONResponse

from runtime import Runtime, Settings

runtime = Runtime(Settings.from_env(os.environ))
app = InvocationAgentServerHost()


@app.invoke_handler
async def handle_invoke(request: Request):
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > 16384:
            return JSONResponse({'error': 'REQUEST_TOO_LARGE'}, status_code=413)
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        return JSONResponse({'error': 'INVALID_JSON'}, status_code=400)
    status, result = await runtime.invoke(payload)
    return JSONResponse(result, status_code=status)


if __name__ == '__main__':
    app.run()
