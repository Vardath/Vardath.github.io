"""Optional outbound GPT diagnostic advice. Never executes model output.

The API key exists only in the explicitly started session; no network, key,
or cloud model is needed for normal Cobble operation. Only host-owned counts
and fixed diagnostic labels cross the boundary, not raw logs or project files.
"""
from collections import Counter
from datetime import datetime, timezone, timedelta
import http.client
import json
from pathlib import Path
import re
import threading

HOST = 'api.openai.com'
ENDPOINT = '/v1/responses'
MAX_LOG = 256_000
MAX_RESPONSE = 256_000
OUTPUT_TOKENS = 1200
COMPONENTS = ('desktop', 'memory', 'broker', 'triad', 'janus', 'worker')
EVENTS = frozenset((
    'uncaught_exception', 'uncaught_thread_exception', 'tk_callback_failed',
    'chat_action_failed', 'council_tick_failed', 'conversation_retry_not_admitted',
    'conversation_retry_admitted', 'hierarchical_milestone_approval_error',
    'invalid_draft_blocked', 'plan_approval_failed', 'chat_agent_deferred',
    'semantic_work_routing_failed', 'project_work_scheduler_error',
    'repair_model_error', 'verifier_recovery', 'creative_delegation_failed',
    'technical_preparation_deferred', 'gemma_preparation_deferred',
    'self_development_deferred', 'queued_prompt_preparation_deferred',
    'janus_automatic_planning_recovery', 'memory_conversation_failed',
    'useful_memory_assessment_deferred', 'latest_test_failed',
    'latest_test_completed', 'creative_task_completed',
    'team_delegation_completed', 'creative_delegation_completed',
))
LEVELS = ('WARNING', 'ERROR', 'CRITICAL')
INSTRUCTIONS = (
    'You are an independent read-only software reliability reviewer for Cobble. '
    'The input contains only aggregated observations, not source code, prompts, '
    'or actual project output. Do not invent causes or claim that a defect is '
    'confirmed by counts alone. Distinguish normal long work, temporary deferrals, '
    'and repeated failures. Give a short assessment and, only if warranted, '
    'a concrete next local diagnostic or regression check. Explain uncertainty. '
    'Do not provide commands to run automatically, request secrets, or instruct '
    'the application to install or execute changes. Advice is for human/local '
    'review only.'
)


def _recent_counts(state, now):
    result = {}
    folder = Path(state) / 'logs'
    if folder.is_symlink() or not folder.is_dir():
        return result
    for component in COMPONENTS:
        counts = Counter()
        for suffix in ('', '.1'):
            log = folder / (component + '.jsonl' + suffix)
            try:
                if log.is_symlink() or not log.is_file():
                    continue
                with log.open('rb') as stream:
                    size = stream.seek(0, 2)
                    stream.seek(max(0, size - MAX_LOG))
                    if size > MAX_LOG:
                        stream.readline()
                    raw = stream.read(MAX_LOG)
                for line in raw.splitlines():
                    try:
                        row = json.loads(line)
                        if not isinstance(row, dict) or row.get('component') != component:
                            continue
                        stamp = datetime.fromisoformat(row.get('utc', '').replace('Z', '+00:00'))
                        if stamp.tzinfo is None or not now - timedelta(minutes=30) <= stamp <= now:
                            continue
                        level = row.get('level')
                        event = row.get('event')
                        if level in LEVELS:
                            counts[level] += 1
                        if isinstance(event, str) and event in EVENTS:
                            counts[event] += 1
                    except (AttributeError, TypeError, ValueError, OverflowError):
                        continue
            except OSError:
                continue
        if counts:
            result[component] = dict(sorted(counts.items()))
    return result


def snapshot(state, scope_status=None, *, now=None):
    """No raw paths, project/chat IDs, prompt text, file data or log strings."""
    from .job_queue import STATES as job_states
    from .conversation_workflow import VALID_STATES as request_states
    now = now or datetime.now(timezone.utc)
    counts = {}
    for key, allowed in (('jobs', job_states), ('conversation_requests', request_states)):
        data = (scope_status or {}).get(key, {})
        if not isinstance(data, dict):
            continue
        rows = data.get('rows', [])
        if not isinstance(rows, list):
            continue
        states = Counter(row['state'] for row in rows[:50] if isinstance(row, dict)
                         and isinstance(row.get('state'), str) and row['state'] in allowed)
        if states or data.get('more_omitted'):
            counts[key] = {'states': dict(sorted(states.items())),
                           'sample_limited': data.get('more_omitted') is True}
    return {'schema': 'cobble-watchdog-summary-v1', 'window_minutes': 30,
            'diagnostics': _recent_counts(state, now), 'selected_scope': counts}


def active(summary):
    for row in summary['selected_scope'].values():
        if any(count for name, count in row['states'].items()
               if name in ('running', 'in_progress', 'executing', 'working', 'planning', 'building', 'queued', 'pending', 'processing')):
            return True
    return False


def needs_review(summary):
    return any(any(label in LEVELS or 'failed' in label or 'error' in label
                   or 'deferred' in label or 'blocked' in label or 'retry' in label
                   for label in counts) for counts in summary['diagnostics'].values())


def validate_settings(key, model, interval, limit):
    if not isinstance(key, str) or not re.fullmatch(r'sk-[A-Za-z0-9_-]{12,250}', key):
        raise ValueError('Enter a valid OpenAI API key locally.')
    if not isinstance(model, str) or not re.fullmatch(r'gpt-[A-Za-z0-9._-]{1,80}', model):
        raise ValueError('Enter an OpenAI GPT model ID available to your API project.')
    if type(interval) is not int or not 1 <= interval <= 1440:
        raise ValueError('Choose a check interval between 1 and 1440 minutes.')
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError('Choose a request allowance from 1 to 1000 for this session.')


def _validate_summary(summary):
    from .job_queue import STATES as job_states
    from .conversation_workflow import VALID_STATES as request_states
    if (not isinstance(summary, dict) or set(summary) !=
            {'schema', 'window_minutes', 'diagnostics', 'selected_scope'}
            or summary['schema'] != 'cobble-watchdog-summary-v1'
            or summary['window_minutes'] != 30):
        raise ValueError('Only a host diagnostic summary can be sent.')
    for component, counts in summary['diagnostics'].items():
        if component not in COMPONENTS or not isinstance(counts, dict):
            raise ValueError('Unknown diagnostic component.')
        if any(label not in EVENTS and label not in LEVELS or
               type(count) is not int or not 0 <= count <= MAX_LOG
               for label, count in counts.items()):
            raise ValueError('Unknown or invalid diagnostic count.')
    for key, row in summary['selected_scope'].items():
        allowed = {'jobs': job_states, 'conversation_requests': request_states}.get(key)
        if allowed is None or not isinstance(row, dict) or set(row) != {'states', 'sample_limited'}:
            raise ValueError('Unknown scope summary.')
        if type(row['sample_limited']) is not bool or not isinstance(row['states'], dict):
            raise ValueError('Invalid scope summary.')
        if any(label not in allowed or type(count) is not int or not 0 <= count <= 50
               for label, count in row['states'].items()):
            raise ValueError('Invalid state count.')


class WatchdogError(RuntimeError):
    pass


def review(key, model, summary, *, connection_factory=None):
    """One explicit request. No redirects, tools, stored conversations or retries."""
    validate_settings(key, model, 1, 1)
    _validate_summary(summary)
    connection_factory = connection_factory or http.client.HTTPSConnection
    body = json.dumps({'model': model, 'instructions': INSTRUCTIONS,
                       'input': json.dumps(summary, ensure_ascii=True, sort_keys=True),
                       'store': False, 'max_output_tokens': OUTPUT_TOKENS},
                      ensure_ascii=True).encode('ascii')
    if len(body) > 32_000:
        raise WatchdogError('Diagnostic summary exceeded its size bound.')
    conn = None
    try:
        conn = connection_factory(HOST, timeout=60)
        conn.request('POST', ENDPOINT, body, headers={
            'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json',
            'Accept': 'application/json', 'Connection': 'close'})
        response = conn.getresponse()
        if response.status != 200:
            # Never display remote error bodies or credentials.
            raise WatchdogError('OpenAI API returned HTTP %d; check model, key or API budget.' % response.status)
        if response.getheader('Content-Type', '').split(';')[0] != 'application/json':
            raise WatchdogError('Unexpected API response format.')
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise WatchdogError('API response exceeded its size bound.')
        value = json.loads(raw)
        if not isinstance(value, dict) or value.get('status') != 'completed':
            raise WatchdogError('API review did not complete.')
        parts = []
        for item in value.get('output', []):
            if not isinstance(item, dict) or item.get('type') != 'message' or item.get('role') != 'assistant':
                continue
            for part in item.get('content', []):
                if isinstance(part, dict) and part.get('type') == 'output_text' and isinstance(part.get('text'), str):
                    parts.append(part['text'])
        advice = '\n'.join(parts).strip()
        if not advice or len(advice) > 12_000:
            raise WatchdogError('API did not return a usable advisory review.')
        usage = value.get('usage') or {}
        return {'advice': advice.replace(key, '[REDACTED]'),
                'input_tokens': usage.get('input_tokens') if type(usage.get('input_tokens')) is int else None,
                'output_tokens': usage.get('output_tokens') if type(usage.get('output_tokens')) is int else None}
    except WatchdogError:
        raise
    except Exception:
        raise WatchdogError('GPT review unavailable; local work continues. No automatic retry.') from None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


class Session:
    """One opt-in session with a per-session request allowance and stop control."""
    def __init__(self, key, model, interval, limit, *, reviewer=review):
        validate_settings(key, model, interval, limit)
        self._key, self.model, self.interval, self.limit = key, model, interval, limit
        self._reviewer = reviewer
        self.attempts = 0
        self._stopped = threading.Event()
        self._lock = threading.Lock()
        self._last = None
        self._unchanged = 0

    def stop(self):
        self._stopped.set()
        self._key = None

    @property
    def stopped(self):
        return self._stopped.is_set()

    def check(self, summary, *, manual=False):
        with self._lock:
            if self.stopped or self.attempts >= self.limit:
                return None
            key = self._key
            if key is None:
                return None
            if not manual:
                if not active(summary) and not needs_review(summary):
                    self._last, self._unchanged = None, 0
                    return None
                if summary == self._last:
                    self._unchanged += 1
                    # Avoid repeatedly paying for an unchanged fault summary.
                    # An active queue receives a periodic second opinion.
                    if not active(summary) or self._unchanged < 3:
                        return None
            self._last, self._unchanged = summary, 0
            if self.stopped:
                return None
            self.attempts += 1
            try:
                result = self._reviewer(key, self.model, summary)
            except Exception:
                self.stop()
                raise
            return None if self.stopped else result
