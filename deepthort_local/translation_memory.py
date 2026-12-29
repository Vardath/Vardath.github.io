"""Offline, curated translation difficulty memory, never an answer cache.

Only reviewed lexical/grammar facts enter the shipped memory. A model's
unverified translation, round trip, or evaluator verdict cannot promote text
into this resource. Add general, independently checked cues as knowledge grows;
fresh translations still undergo the normal source-bound review.
"""
from functools import lru_cache
import json
from pathlib import Path
import re

MEMORY = Path(__file__).resolve().with_name("translation_memory.json")


@lru_cache(maxsize=1)
def _load():
    data = json.loads(MEMORY.read_text(encoding="utf8"))
    if data.get("schema") != 1 or not isinstance(data.get("languages"), dict):
        raise ValueError("Invalid local translation memory schema")
    reviewed = {}
    for code, rows in data["languages"].items():
        if not re.fullmatch(r"[a-z]{2,3}", code) or not isinstance(rows, list):
            raise ValueError("Invalid translation memory language")
        cues = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"pattern", "cue"}:
                raise ValueError("Invalid translation memory entry")
            pattern, cue = row["pattern"], row["cue"]
            if not isinstance(pattern, str) or not 1 <= len(pattern) <= 250:
                raise ValueError("Invalid translation memory pattern")
            if not isinstance(cue, str) or not 1 <= len(cue) <= 400:
                raise ValueError("Invalid translation memory cue")
            re.compile(pattern, re.I)
            cues.append((pattern, cue))
        reviewed[code] = tuple(cues)
    return reviewed


def reviewed_cues(code):
    """Get context-dependent advice only for an established source language."""
    try:
        return _load().get(code, ())
    except (OSError, ValueError, TypeError, re.error):
        # A damaged optional memory must not prevent ordinary translation.
        # Independent checks remain active; no unknown entries are trusted.
        return ()


@lru_cache(maxsize=1)
def _load_handling():
    data = json.loads(MEMORY.read_text(encoding="utf8"))
    if data.get("schema") != 1 or not isinstance(data.get("handling", {}), dict):
        raise ValueError("Invalid local translation handling schema")
    result = {}
    for key, rows in data.get("handling", {}).items():
        if not isinstance(key, str) or not re.fullmatch(r"(?:classical|target|modern)\.[a-z0-9 ()-]{1,100}", key) or not isinstance(rows, list):
            raise ValueError("Invalid translation handling scope")
        if any(not isinstance(cue, str) or not 1 <= len(cue) <= 400 for cue in rows):
            raise ValueError("Invalid translation handling cue")
        result[key] = tuple(rows)
    return result


def handling_cues(*scopes):
    """Return reviewed advice only for explicitly requested handling scopes."""
    try:
        table = _load_handling()
        return tuple(dict.fromkeys(cue for scope in scopes if isinstance(scope, str) for cue in table.get(scope.casefold(), ())))
    except (OSError, ValueError, TypeError, re.error):
        return ()
