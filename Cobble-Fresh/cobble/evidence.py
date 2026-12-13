"""Local, explicit build evidence ledger; a model reply is never a test receipt."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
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


SCENARIOS = tuple("ABCDEFGHIJKLMNO")
SCENARIO_GATE_KEY = 'required_windows_scenario_receipts'


def verify_scenarios(scope, receipts, *, original_brief_sha256, app_archive_sha256):
    """Require an individual native receipt for each mandatory scenario.

    The trusted test integration supplies the two expected identities independently
    of the receipt files. A digest checks the reopened file, not its provenance:
    callers must still supply receipts captured by the actual test integration.
    """
    expected = (original_brief_sha256, app_archive_sha256)
    if not all(isinstance(value,str) and re.fullmatch(r'[a-f0-9]{64}',value)
               for value in expected):
        return ()
    scope=Path(scope).resolve()
    passed=set()
    for receipt in receipts:
        if receipt.key not in {f'windows_scenario_{i}' for i in SCENARIOS}:
            continue
        if receipt.system!='windows-native' or not verify_receipt(scope,receipt):
            continue
        try:
            with (scope/receipt.path).open('rb') as stream:
                raw=stream.read(16385)
            if len(raw)>16384 or sha256(raw).hexdigest()!=receipt.expected_sha256:
                continue
            value=json.loads(raw)
        except (OSError,ValueError,RecursionError):
            continue
        scenario=receipt.key[-1]
        if (isinstance(value,dict) and value.get('scenario')==scenario
            and value.get('passed') is True and value.get('scope')=='full_scenario'
            and (value.get('original_brief_sha256'),value.get('app_archive_sha256'))==expected):
            passed.add(scenario)
    return tuple(i for i in SCENARIOS if i in passed)


def gate_report(scope, receipts, *, original_brief_sha256=None, app_archive_sha256=None):
    """Receipts are supplied by a trusted integration, not model-generated JSON."""
    receipts=tuple(receipts)
    accepted={r.key for r in receipts if r.key!=SCENARIO_GATE_KEY and verify_receipt(scope,r)}
    passed=verify_scenarios(scope,receipts,original_brief_sha256=original_brief_sha256,
                            app_archive_sha256=app_archive_sha256)
    if passed==SCENARIOS:
        accepted.add(SCENARIO_GATE_KEY)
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
                verified_windows_scenarios=passed,
                missing_windows_scenarios=tuple(i for i in SCENARIOS if i not in passed),
                windows_release_verified='windows_release' in satisfied)
