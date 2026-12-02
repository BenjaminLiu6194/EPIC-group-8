"""Model providers behind one call: complete_json(system, user, schema, role) -> dict.

MODEL_PROVIDER=anthropic (default)
    ANTHROPIC_API_KEY, ANTHROPIC_MODEL (default claude-opus-5-5). Structured outputs, adaptive thinking,
    effort per role, refusal fallback. This is the path every logged experiment used.

MODEL_PROVIDER=fireworks
    FIREWORKS_API_KEY, FIREWORKS_MODEL (default accounts/fireworks/models/kimi-k3p1-pro),
    FIREWORKS_NOTES_MODEL (optional, for the pipeline's note writing; defaults to FIREWORKS_MODEL),
    FIREWORKS_REASONING (default low): 'none' uses Fireworks' schema-enforced JSON mode, which disables the
    model's reasoning; any other value ('low', 'high', 'max' for Kimi) keeps reasoning on, puts the schema in
    the prompt, and parses the JSON from the reply. OpenAI-compatible chat completions over httpx.

Roles: 'grade' (scores), 'feedback' (student feedback), 'notes' (pipeline). They pick effort and max tokens.
"""
import json, os, re

try:  # the Anthropic SDK 2.x ships httpx2; plain httpx works too
    import httpx2 as httpx
except ImportError:  # pragma: no cover
    import httpx


class GradingError(Exception):
    """The model declined or stopped early; the message is safe to show the user."""


ROLE_SETTINGS = {
    'grade': {'anthropic_effort': 'medium', 'max_tokens': 16000, 'fireworks_reasoning_default': 'low'},
    'feedback': {'anthropic_effort': 'low', 'max_tokens': 8000, 'fireworks_reasoning_default': 'none'},
    'notes': {'anthropic_effort': 'high', 'max_tokens': 16000, 'fireworks_reasoning_default': 'high'},
}


def provider():
    return os.getenv('MODEL_PROVIDER', 'anthropic').lower()


def has_credentials():
    if provider() == 'fireworks':
        return bool(os.getenv('FIREWORKS_API_KEY'))
    return bool(os.getenv('ANTHROPIC_API_KEY') or os.getenv('ANTHROPIC_AUTH_TOKEN'))


def model_name(role='grade'):
    if provider() == 'fireworks':
        if role == 'notes' and os.getenv('FIREWORKS_NOTES_MODEL'):
            return os.getenv('FIREWORKS_NOTES_MODEL')
        return os.getenv('FIREWORKS_MODEL', 'accounts/fireworks/models/kimi-k3p1-pro')
    return os.getenv('ANTHROPIC_MODEL', 'claude-opus-5-5')


def model_label():
    """Short label for logs and the UI, e.g. 'claude-opus-5-5' or 'fireworks:kimi-k3p1-pro'."""
    if provider() == 'fireworks':
        return 'fireworks:' + model_name().split('/')[-1]
    return model_name()


def missing_credentials_message():
    if provider() == 'fireworks':
        return 'Live grading requires FIREWORKS_API_KEY (MODEL_PROVIDER=fireworks).'
    return 'Live grading requires ANTHROPIC_API_KEY.'


def complete_json(system, user, schema, role='grade', timeout=180, max_retries=1):
    """One model call that must return a JSON object matching `schema`. Returns the parsed dict.
    Raises GradingError for refusals or early stops, and lets API errors propagate."""
    if provider() == 'fireworks':
        return _fireworks(system, user, schema, role, timeout, max_retries)
    return _anthropic(system, user, schema, role, timeout, max_retries)


# ------------------------------------------------------------------ anthropic

def _anthropic(system, user, schema, role, timeout, max_retries):
    import anthropic
    s = ROLE_SETTINGS[role]
    result = anthropic.Anthropic(timeout=timeout, max_retries=max_retries).beta.messages.create(
        model=model_name(role), max_tokens=s['max_tokens'],
        betas=['server-side-fallback-2026-07-01'], fallbacks='default',
        output_config={'effort': s['anthropic_effort'], 'format': {'type': 'json_schema', 'schema': schema}},
        system=system,
        messages=[{'role': 'user', 'content': user}])
    if result.stop_reason == 'refusal':
        raise GradingError('The model declined to grade this response.')
    if result.stop_reason != 'end_turn':
        raise GradingError(f'Grading stopped early ({result.stop_reason}). Retry.')
    return json.loads(next(b.text for b in result.content if b.type == 'text'))


# ------------------------------------------------------------------ fireworks

FIREWORKS_URL = 'https://api.fireworks.ai/inference/v1/chat/completions'


def _fireworks_reasoning(role):
    return os.getenv('FIREWORKS_REASONING', ROLE_SETTINGS[role]['fireworks_reasoning_default']).lower()


def _extract_json(text):
    """Parse the JSON object from a reply, tolerating code fences or prose around it."""
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.S).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find('{'), text.rfind('}')
        if start < 0 or end <= start:
            raise
        return json.loads(text[start:end + 1])


def _fireworks(system, user, schema, role, timeout, max_retries):
    s = ROLE_SETTINGS[role]
    reasoning = _fireworks_reasoning(role)
    body = {'model': model_name(role), 'max_tokens': s['max_tokens'], 'temperature': 0.2,
            'messages': [{'role': 'system', 'content': system + '\n\nReply with a single JSON object matching this JSON schema and nothing else:\n' + json.dumps(schema)},
                         {'role': 'user', 'content': user}]}
    if reasoning == 'none':
        body['reasoning_effort'] = 'none'
        body['response_format'] = {'type': 'json_schema', 'json_schema': {'name': 'output', 'schema': schema}}
    else:
        body['reasoning_effort'] = reasoning
    headers = {'Authorization': f'Bearer {os.getenv("FIREWORKS_API_KEY", "")}', 'Content-Type': 'application/json'}
    last = None
    for attempt in range(max_retries + 1):
        try:
            r = httpx.post(FIREWORKS_URL, json=body, headers=headers, timeout=timeout)
        except httpx.HTTPError as e:
            last = e; continue
        if r.status_code >= 500 or r.status_code == 429:
            last = RuntimeError(f'Fireworks {r.status_code}: {r.text[:200]}'); continue
        if r.status_code >= 400:
            raise RuntimeError(f'Fireworks {r.status_code}: {r.text[:300]}')
        data = r.json()
        choice = data['choices'][0]
        if choice.get('finish_reason') == 'length':
            raise GradingError('Grading stopped early (length). Retry.')
        content = choice['message'].get('content') or ''
        if not content.strip():
            raise GradingError('The model returned no answer.')
        return _extract_json(content)
    raise last
