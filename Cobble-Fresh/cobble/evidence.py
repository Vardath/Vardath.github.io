"""Local, explicit build evidence ledger; a model reply is never a test receipt."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re

from .requirements_graph import GATES


NATIVE_WINDOWS_KEYS={
    'native_windows_gui_launch','required_windows_scenario_receipts',
    'fresh_windows_install','verified_updater_preserves_data','installed_app_launch',
}


@dataclass(frozen=True)
class Receipt:
    key: str
    actor: str
    system: str
    success: bool
    path: str
    expected_sha256: str


def verify_receipt(scope, receipt):
    if receipt.actor != 'trusted_local_test_harness' or receipt.success is not True:
        return False
    if receipt.key in NATIVE_WINDOWS_KEYS and receipt.system != 'windows-native':
        # A PE header and Wine aren't native desktop acceptance.
        return False
    if not re.fullmatch(r'[a-f0-9]{64}',receipt.expected_sha256):
        return False
    root=Path(scope).resolve(strict=True)
    raw=Path(receipt.path)
    if raw.is_absolute() or '..' in raw.parts:
        return False
    try:
        path=(root/raw).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file():
            return False
        digest=sha256()
        with path.open('rb') as source:
            while block:=source.read(1024*1024):
                digest.update(block)
        return digest.hexdigest()==receipt.expected_sha256
    except (OSError,ValueError):
        return False


def gate_report(scope, receipts):
    """Receipts are supplied by a trusted integration, not model-generated JSON."""
    accepted={r.key for r in receipts if verify_receipt(scope,r)}
    satisfied=set()
    blockers={}
    for stage in GATES:
        missing_scope=set(stage.depends_on)-satisfied
        missing_proof=set(stage.required_evidence)-accepted
        if not missing_scope and not missing_proof:
            satisfied.add(stage.name)
        else:
            blockers[stage.name]=dict(missing_gates=sorted(missing_scope),
                                     missing_evidence=sorted(missing_proof))
    return dict(verified_gates=sorted(satisfied),open_gates=blockers,
                windows_release_verified='windows_release' in satisfied)
