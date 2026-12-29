"""Exact source/runtime binding for independent native fixture receipts.

Preparation only: no changes to current installation or dispatch gates.
A receipt must be produced by an actual verified native fixture, not merely
by a metadata scan. A stale receipt never authorizes an operation.
"""
from pathlib import Path
import hashlib
import json
import re

from .intelligence_mode_identity import ROOTS
from .triad_profiles import RUNTIME_VERSION,runtime_path

COMMON=('intelligence_library_probe.py','deepthort_local/intelligence_mode_identity.py',
        'deepthort_local/intelligence_mode_fixtures.py','deepthort_local/intelligence_mode_receipts.py',
        'deepthort_local/intelligence_mode_readiness.py','deepthort_local/intelligence_mode_reasoning_fixtures.py','deepthort_local/intelligence_mode_logic_fixtures.py','deepthort_local/intelligence_mode_planning_fixtures.py','deepthort_local/intelligence_mode_scientific_fixtures.py','deepthort_local/intelligence_shared_runtime_identity.py',
        'deepthort_local/intelligence_runtime.py','deepthort_local/triad_profiles.py','deepthort_local/intelligence_mode_core_fixtures.py','deepthort_local/intelligence_mode_probability_fixtures.py','deepthort_local/intelligence_mode_platform_fixtures.py')
SOURCES={
    '--verify-refactoring':('deepthort_local/intelligence_refactoring.py',),
    '--unit-conversion':('deepthort_local/intelligence_units.py','deepthort_local/mathematics.py'),
    '--vector-search':('deepthort_local/intelligence_vector_search.py',),
    '--google-drive-list-plan':('deepthort_local/intelligence_google.py','deepthort_local/drive_storage.py'),
    '--api-get-cases':('deepthort_local/intelligence_api_contract.py','deepthort_local/api_contract.py','deepthort_local/api_testing.py'),
    '--calendar-recurrence':('deepthort_local/intelligence_calendar.py',),
    '--cron-recurrence':('deepthort_local/intelligence_cron.py','deepthort_local/intelligence_calendar.py'),
    '--structural-source':('deepthort_local/intelligence_structural_source.py','deepthort_local/repository_formats.py'),
}
from .intelligence_mode_reasoning_fixtures import PROFILES as REASONING_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in REASONING_PROFILES.items()})
from .intelligence_mode_logic_fixtures import PROFILES as LOGIC_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in LOGIC_PROFILES.items()})
from .intelligence_mode_planning_fixtures import PROFILES as PLANNING_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in PLANNING_PROFILES.items()})
from .intelligence_mode_scientific_fixtures import PROFILES as SCIENTIFIC_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in SCIENTIFIC_PROFILES.items()})
from .intelligence_mode_core_fixtures import PROFILES as CORE_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in CORE_PROFILES.items()})
from .intelligence_mode_probability_fixtures import PROFILES as PROBABILITY_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in PROBABILITY_PROFILES.items()})
from .intelligence_mode_platform_fixtures import PROFILES as PLATFORM_PROFILES
SOURCES.update({mode:sources for mode,(_,sources) in PLATFORM_PROFILES.items()})
SCHEMA='triad-mode-fixture-v1'
DIGEST=re.compile(r'[0-9a-f]{64}')

def digest_file(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda:handle.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def binding(root,mode,identity):
    if mode not in ROOTS or mode not in SOURCES:raise ValueError('Unknown independent operation')
    if (not isinstance(identity,dict) or identity.get('mode')!=mode
            or identity.get('status')!='metadata_consistent'
            or not isinstance(identity.get('identity_sha256'),str)
            or not DIGEST.fullmatch(identity['identity_sha256'])):
        raise ValueError('Missing scoped metadata identity')
    root=Path(root).resolve()
    marker=root/'runtime/openvino-verified.json'
    observed=json.loads(marker.read_text('utf-8'))
    if not isinstance(observed,dict) or observed.get('version')!=RUNTIME_VERSION:
        raise ValueError('Missing exact private runtime version')
    exe=runtime_path(root)
    return {'mode':mode,'dependency_identity':identity['identity_sha256'],
            'runtime_version':RUNTIME_VERSION,'runtime_marker_sha256':digest_file(marker),
            'interpreter_sha256':digest_file(exe),
            'sources':{name:digest_file(root/name) for name in (*COMMON,*SOURCES[mode])}}

def receipt(before,after,fixture):
    mode=before.get('mode') if isinstance(before,dict) else None
    if mode not in ROOTS or before!=after:
        raise ValueError('Operation identity changed during verification')
    if fixture!={'mode':mode,'status':'passed','fixture_only':True}:
        raise ValueError('Missing successful native fixture evidence')
    return {'schema':SCHEMA,'binding':before,'fixture':fixture}

def matches(record,expected):
    if not isinstance(record,dict) or not isinstance(expected,dict):return False
    mode=expected.get('mode')
    return (mode in ROOTS and record=={'schema':SCHEMA,'binding':expected,
                                     'fixture':{'mode':mode,'status':'passed','fixture_only':True}})

def receipt_path(root,mode):
    if mode not in ROOTS:raise ValueError('Unknown independent operation')
    return Path(root)/'runtime'/'intelligence-mode-receipts'/(mode[2:]+'.json')

def load(root,mode):
    try:return json.loads(receipt_path(root,mode).read_text('utf-8'))
    except (OSError,ValueError,TypeError):return None

def publish(root,mode,record,current):
    """Publish only a receipt matching a freshly observed identity."""
    if not isinstance(current,dict) or current.get('mode')!=mode or not matches(record,current):
        raise ValueError('Cannot publish stale or unsuccessful fixture receipt')
    import os
    import tempfile
    path=receipt_path(root,mode)
    path.parent.mkdir(parents=True,exist_ok=True)
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=path.parent,
                                         prefix=path.stem+'-',suffix='.tmp',delete=False) as out:
            name=out.name
            json.dump(record,out,sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name,path)
    finally:
        if name is not None:Path(name).unlink(missing_ok=True)
    return record
