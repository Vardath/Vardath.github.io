"""Bounded, non-sensitive snapshots of read-only engine inspection for support ZIPs.

Do not copy the raw inventory: it contains hostnames, disk layout, absolute local
paths and potentially project-supplied document text.  Only record actual
inspection states, counts and explicit unknowns. These
snapshots never certify successful gameplay or execution.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path, PureWindowsPath
from typing import Any

_MAX_READ = 96_000


def _display_path(raw: Any) -> dict:
    if not isinstance(raw, str) or not raw.strip():
        return {'selected': False, 'basename': '', 'fingerprint': ''}
    path = PureWindowsPath(raw) if ('\\' in raw or (len(raw) >= 2 and raw[1] == ':')) else Path(raw)
    return {'selected': True, 'basename': path.name[:110],
            'fingerprint': hashlib.sha256(raw.encode('utf-8', errors='replace')).hexdigest()[:16]}


def summarize_inventory(inventory: dict | None) -> dict:
    if not isinstance(inventory, dict):
        return {'scanned': False, 'interpretation': 'No completed Computer & Tools scan available'}
    tools = inventory.get('tools') or []
    preflight = inventory.get('engine_preflight')
    result = {'scanned': True,
              'tools_detected': sum(bool(x.get('found')) for x in tools if isinstance(x, dict)),
              'drive_count': len(inventory.get('drives') or []),
              'project': _display_path(inventory.get('project_folder')),
              'interpretation': 'Read-only detection, not execution or build success'}
    if isinstance(preflight, dict):
        result['engine_preflight'] = {
            'engine': str(preflight.get('engine','unknown'))[:60],
            'static_issues': preflight.get('static_issues'),
            'static_pending': preflight.get('static_pending'),
            'static_clean': preflight.get('static_clean') is True,
            'missing_prerequisites': [str(s)[:280] for s in (preflight.get('missing_prerequisites') or [])[:12]],
            'tool_presence': {str(k)[:70]: bool(v) for k, v in (preflight.get('tools') or {}).items()},
        }
    return result


def matches_project(snapshot: dict | None, project_dir) -> bool:
    return bool(isinstance(snapshot, dict) and snapshot.get('project') == _display_path(str(project_dir or '')))


def save_snapshot(path: Path, data: dict) -> bool:
    """Persist only scrubbed, non-sensitive inspection metadata across restarts."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix('.tmp')
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        temp.replace(path)
        return True
    except OSError:
        # A read-only or full disk must not break the desktop event queue.
        return False


def read_snapshot(path: Path) -> dict | None:
    try:
        if not path.is_file() or path.stat().st_size > _MAX_READ:
            return None
        data = json.loads(path.read_text('utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None
