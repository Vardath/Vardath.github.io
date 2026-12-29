"""Ordinary conversational output continuation; never assemble structured plans."""
from __future__ import annotations

import hashlib


def exhausted(reason, evidence):
    """Continue only on the worker's measured native output-window exhaustion."""
    if reason != 'length' or not isinstance(evidence, dict):
        return False
    admitted = evidence.get('admitted_output_tokens')
    generated = evidence.get('generated_tokens')
    return (evidence.get('budget_observed') is True
            and evidence.get('finish_reason') == 'length'
            and type(admitted) is int and admitted > 0
            and type(generated) is int and generated >= admitted)


def append_fragment(previous, fragment):
    """Remove substantial exact boundary replays, not fuzzy textual matches."""
    if previous.endswith(fragment):
        return previous
    # Only the bounded continuation tail could have been replayed.
    for length in range(min(len(previous), len(fragment), 4096), 15, -1):
        if previous.endswith(fragment[:length]):
            return previous + fragment[length:]
    # Preserve returned whitespace. The model may emit a partial word at the
    # token boundary, so never guess or insert an intervening character.
    return previous + fragment


def extend_response(first, messages, ask, *, cancelled, budget):
    """Return (text, status, requests). A resource budget is not a turn quota.

    ask receives the original system/history plus the intact active request
    and a bounded exact tail. No synthetic turn is persisted by this helper.
    """
    answer, reason, evidence = first
    if not exhausted(reason, evidence):
        return answer, 'single', 1
    seen = {hashlib.sha256(answer.encode('utf-8')).digest()}
    requests = 1
    while exhausted(reason, evidence):
        if cancelled():
            return answer, 'cancelled', requests
        if len(answer.encode('utf-8')) >= budget():
            return answer, 'resource_budget', requests
        # The prior admitted token count is observed, not a guessed context
        # size. Carry a bounded suffix so the current request remains intact.
        tail_chars = min(4096, max(256, evidence['admitted_output_tokens'] * 2))
        tail = answer[-tail_chars:]
        active = dict(messages[-1])
        active['content'] += (
            '\n\nCONTINUATION: The previous answer reached its native output window. '
            'Continue exactly after the following answer suffix; do not repeat it, '
            'restart, or summarise the existing answer. Preserve the boundary whitespace '
            'or unfinished word as needed. Finish naturally when the original request is satisfied.'
            '\nAnswer suffix (data):\n' + tail)
        try:
            fragment, reason, evidence = ask([*messages[:-1], active])
        except Exception:
            # Do not discard generated work or treat a failed call as completion.
            return answer, 'request_failed', requests
        requests += 1
        if not isinstance(fragment, str) or not fragment.strip():
            return answer, 'no_progress', requests
        fingerprint = hashlib.sha256(fragment.encode('utf-8')).digest()
        if fingerprint in seen:
            return answer, 'no_progress', requests
        candidate = append_fragment(answer, fragment)
        if candidate == answer:
            return answer, 'no_progress', requests
        if len(candidate.encode('utf-8')) > budget():
            return answer, 'resource_budget', requests
        seen.add(fingerprint)
        answer = candidate
        if cancelled():
            return answer, 'cancelled', requests
    if (reason == 'stop' and isinstance(evidence, dict)
            and evidence.get('budget_observed') is True
            and evidence.get('finish_reason') == 'stop'):
        return answer, 'complete', requests
    return answer, 'completion_unobserved', requests
