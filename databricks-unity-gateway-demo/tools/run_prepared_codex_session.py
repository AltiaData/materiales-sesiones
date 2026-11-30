"""Send one prompt to an already reserved, policy-protected demo session.

Never creates a session or retries inference. Evidence and the prompt-attempt
marker are persisted before sending. Stops the session after at most 120 s.
"""
import argparse
import json
from pathlib import Path
import time

from generate_gateway_load import Api, TENANT, HOST, ROOT, save_json, now, money, Ledger, STATE, exclusive_state


def preflight(api, *, strategy='smart', model=None):
    """Require discovery for routing, or an explicitly published fixed model.

    A model can serve Responses even when the native picker is empty. Fixed
    runs must name an admin-published model; never fall back to Codex defaults.
    """
    if strategy == 'fixed':
        if not model:
            raise ValueError('Fixed strategy requires an explicit model')
        response = api.http.get(HOST + '/api/ai-gateway/v2/coding-agent-configs', headers=api.headers())
        response.raise_for_status()
        configs = response.json().get('coding_agent_configs', [])
        allowed = [m for c in configs for a in c.get('enabled_agents', [])
                   if a.get('agent') == 'CODING_AGENT_CODEX'
                   for m in a.get('config', {}).get('models', {}).get('model_services', [])]
        if model not in allowed:
            raise ValueError('Fixed model is not published for Codex')
        return
    if strategy != 'smart':
        raise ValueError('Unknown strategy')
    response = api.http.get(HOST + '/ai-gateway/codex/v1/models', headers=api.headers())
    response.raise_for_status()
    if not response.json().get('models'):
        raise ValueError('Gateway exposes no Codex models; no prompt sent')
    response = api.http.get(HOST + '/api/2.0/omnigent/v1/info', headers=api.headers())
    response.raise_for_status()
    info = response.json()
    if not info.get('smart_routing_enabled') or not any(info.get('smart_routing_sources', {}).values()):
        raise ValueError('Smart Routing unavailable; no prompt sent')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', type=Path, required=True)
    args = parser.parse_args()
    out = args.run_dir.resolve()
    if not out.is_relative_to((ROOT / 'runs').resolve()):
        raise ValueError('Evidence must be inside runs/')
    summary = json.loads((out / 'summary.json').read_text())
    if summary.get('prompt_sent') or summary.get('prompt_attempted_at_utc'):
        raise ValueError('Prompt already attempted: inspect evidence, never blindly retry')
    with exclusive_state(STATE):
        ledger = json.loads((STATE / 'ledger.json').read_text())
        Ledger(STATE, ledger['account_id'])
        if ledger['last_run_id'] != summary['run_id'] or money(summary['reserved_usd']) < 1:
            raise ValueError('Missing current campaign reservation')
        api = Api(TENANT)
        preflight(api, strategy=summary['strategy'], model=summary.get('model'))
        headers = api.headers()
        headers['X-Databricks-Omnigent-Slice-Key'] = summary['host_id']
        url = HOST + '/api/2.0/omnigent/v1/sessions/' + summary['session_id']
        response = api.http.get(url, headers=headers)
        response.raise_for_status()
        session = response.json()
        if summary['strategy'] == 'fixed' and (session.get('model_override') != summary['model']
                                               or session.get('cost_control_mode_override') != 'off'):
            raise ValueError('Session does not match the explicit fixed model')
        response = api.http.get(url + '/policies', headers=headers)
        response.raise_for_status()
        policies = response.json()['data']
        cost = any(p.get('enabled') and p.get('handler') == 'omnigent.policies.builtins.cost.cost_budget'
                   and p.get('factory_params') == {'max_cost_usd': 0.25, 'expensive_models': []} for p in policies)
        calls = any(p.get('enabled') and p.get('handler') == 'omnigent.policies.builtins.safety.max_tool_calls_per_session'
                    and p.get('factory_params') == {'limit': 6} for p in policies)
        if not cost or not calls:
            raise ValueError('Required server policies are absent')
        if summary['case'] not in ('occupancy', 'allocation'):
            raise ValueError('Unknown synthetic fixture')
        prompt = (ROOT / 'demo_unity_gateway/smart_routing_codex' / summary['case'] / 'PROMPT.txt').read_text(encoding='utf-8')
        summary['prompt_attempted_at_utc'] = now()
        save_json(out / 'summary.json', summary)
        try:
            response = api.http.post(url + '/events', headers=headers, json={
                'type': 'message', 'data': {'role': 'user', 'content': [{'type': 'input_text', 'text': prompt}]}})
            response.raise_for_status()
            summary['prompt_sent'] = True
            save_json(out / 'prompt-response.json', response.json())
            start = time.monotonic()
            seen_work = False
            while time.monotonic() - start < 120:
                response = api.http.get(url, headers=headers)
                response.raise_for_status()
                detail = response.json()
                save_json(out / 'latest-session.json', detail)
                status = detail.get('status')
                seen_work |= status not in ('idle', None) or bool(detail.get('items'))
                print(json.dumps({k: detail.get(k) for k in ('status', 'llm_model', 'total_cost_usd', 'last_task_error')}), flush=True)
                if any(i.get('type') == 'routing_decision' and i.get('data', {}).get('applied') is False
                       for i in detail.get('items', [])):
                    summary['stop_reason'] = 'routing_not_applied'
                    break
                if detail.get('last_task_error') or detail.get('pending_elicitations'):
                    summary['stop_reason'] = 'error_or_approval_required'
                    break
                if seen_work and status == 'idle' and time.monotonic() - start > 15:
                    summary['stop_reason'] = 'idle_after_prompt'
                    break
                time.sleep(5)
            else:
                summary['stop_reason'] = '120_second_watchdog'
        finally:
            response = api.http.post(url + '/events', headers=headers, json={'type': 'stop_session', 'data': {}})
            summary['stop_http_status'] = response.status_code
            summary['ended_at_utc'] = now()
            save_json(out / 'summary.json', summary)
            response.raise_for_status()
            print('Stopped demo session; evidence: ' + str(out), flush=True)


if __name__ == '__main__':
    main()
