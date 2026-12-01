"""Pin the isolated Omnigent host to published UC model identities.

This fixes stale native defaults. It does NOT certify native protocol support
or enable a managed routing backend that has no eligible Codex candidates.
"""
from copy import deepcopy

DEFAULT_MODEL = 'system.ai.qwen35-122b-a10b'


def bind_codex(config):
    result = deepcopy(config)
    inference = result.setdefault('inference', {})
    harnesses = inference.setdefault('harnesses', {})
    harnesses['codex-native'] = {
        'provider': 'demo',
        'default_model': DEFAULT_MODEL,
        # Qwen accepts Responses function definitions; Gemma needs the separate
        # tool-free demo adapter and is not a native agent candidate here.
        'model_allowlist': [DEFAULT_MODEL],
    }
    return result
