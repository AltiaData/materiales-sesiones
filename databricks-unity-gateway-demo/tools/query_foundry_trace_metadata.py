"""Prepare (default) or execute a bounded, metadata-only App Insights query.

Display the generated KQL to the operator before passing --execute. This tool
never invokes an agent or changes monitoring configuration. Match returned
invocation IDs rather than treating a locally generated run_id as a trace ID.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import uuid

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_APP_ID = '1943c593-6a1d-4632-9a09-e8549d9dbf3f'


def safe_id(value):
    if not re.fullmatch(r'[A-Za-z0-9_:.-]{1,160}', value):
        raise argparse.ArgumentTypeError('Expected a plain agent or correlation identifier')
    return value


def utc(value):
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('UTC offset is required')
    return parsed.astimezone(timezone.utc)


def build_query(agent, start, end, invocation_id=None, session_id=None, include_invocations=()):
    safe_id(agent)
    start, end = utc(start), utc(end)
    if not 0 < (end - start).total_seconds() <= 3600:
        raise ValueError('Query window must be positive and at most one hour')
    match = ''
    if invocation_id:
        match += f'\n| where invocationId == "{safe_id(invocation_id)}"'
    if session_id:
        match += f'\n| where sessionId == "{safe_id(session_id)}"'
    selection = f'| where agentName == "{agent}"{match}'
    if include_invocations:
        if not invocation_id or session_id or len(include_invocations) > 9:
            raise ValueError('Batch query requires invocation ID, no session ID, maximum ten calls')
        pairs = [(agent, invocation_id)] + list(include_invocations)
        selection = '| where ' + ' or '.join(
            f'(agentName == "{safe_id(name)}" and invocationId == "{safe_id(identifier)}")'
            for name, identifier in pairs)
    begin, finish = start.isoformat(), end.isoformat()
    return f'''let selectedRequests = materialize(
requests
| where timestamp between (datetime({begin}) .. datetime({finish}))
| extend agentId = tostring(customDimensions["gen_ai.agent.id"])
| extend agentName = coalesce(tostring(customDimensions["gen_ai.agent.name"]), tostring(customDimensions["azure.ai.agentserver.agent_name"]), tostring(split(agentId, ":")[0])),
    agentVersion = coalesce(tostring(customDimensions["gen_ai.agent.version"]), tostring(split(agentId, ":")[1])),
    invocationId = coalesce(tostring(customDimensions["azure.ai.agentserver.invocations.invocation_id"]), tostring(customDimensions["azure.ai.agentserver.invocation_id"])),
    sessionId = coalesce(tostring(customDimensions["microsoft.session.id"]), tostring(customDimensions["azure.ai.agentserver.session_id"])),
    conversationId = coalesce(tostring(customDimensions["gen_ai.conversation.id"]), tostring(customDimensions["azure.ai.agentserver.conversation_id"]), operation_Id)
{selection}
| project timestamp, operation_Id, id, agentName, agentVersion, invocationId, sessionId, conversationId, success, resultCode, duration
);
let childCounts = dependencies
| where timestamp between (datetime({begin}) .. datetime({finish}))
| where operation_Id in (selectedRequests | project operation_Id)
| summarize dependencyCount=count(), dependencyFailures=countif(success == false) by operation_Id;
selectedRequests
| join kind=leftouter childCounts on operation_Id
| project timestamp, agentName, agentVersion, invocationId, sessionId, conversationId, operation_Id, id, success, resultCode, duration, dependencyCount, dependencyFailures
| order by timestamp asc
| take 100'''


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agent', required=True, type=safe_id)
    parser.add_argument('--start', required=True, help='ISO8601 UTC start, including allowance for clock skew')
    parser.add_argument('--end', required=True, help='ISO8601 UTC end, at most one hour after start')
    parser.add_argument('--invocation-id', type=safe_id)
    parser.add_argument('--session-id', type=safe_id)
    parser.add_argument('--include-invocation', action='append', default=[], metavar='AGENT:INVOCATION_ID',
                        help='Additional exact agent/invocation pair, maximum nine')
    parser.add_argument('--app-id', default=DEFAULT_APP_ID, type=lambda s: str(uuid.UUID(s)))
    parser.add_argument('--execute', action='store_true', help='Execute only after displaying/reviewing this KQL')
    args = parser.parse_args(argv)
    additional = [value.split(':', 1) for value in args.include_invocation]
    query = build_query(args.agent, args.start, args.end, args.invocation_id, args.session_id, additional)
    print(query, flush=True)
    if not args.execute:
        return 0
    import httpx
    from azure.identity import AzureCliCredential
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    folder = ROOT / 'runs' / ('foundry-traces-' + stamp)
    folder.mkdir(parents=True)
    (folder / 'query.kql').write_text(query + '\n', encoding='utf-8')
    context = {'app_id': args.app_id, 'agent': args.agent, 'start': args.start, 'end': args.end,
               'invocation_id': args.invocation_id, 'session_id': args.session_id,
               'additional_invocations': additional}
    try:
        with AzureCliCredential(process_timeout=20) as credential, httpx.Client(timeout=30) as client:
            token = credential.get_token('https://api.applicationinsights.io/.default')
            response = client.get(f'https://api.applicationinsights.io/v1/apps/{args.app_id}/query',
                params={'query': query}, headers={'Authorization': 'Bearer ' + token.token})
        body = response.json()
        context.update(http_status=response.status_code,
                       request_id=response.headers.get('x-ms-request-id'))
        if response.status_code == 200:
            # Query explicitly projects only operational metadata, never messages.
            (folder / 'metadata.json').write_text(json.dumps(body, indent=2) + '\n', encoding='utf-8')
            context['rows'] = sum(len(t.get('rows', [])) for t in body.get('tables', []))
            context['partial_error'] = bool(body.get('error'))
        else:
            context['error_code'] = body.get('error', {}).get('code')
    except Exception as exc:
        context['error_type'] = type(exc).__name__
    context['evidence'] = str(folder)
    (folder / 'summary.json').write_text(json.dumps(context, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(context))
    return 0 if context.get('http_status') == 200 and not context.get('partial_error') else 2


if __name__ == '__main__':
    raise SystemExit(main())
