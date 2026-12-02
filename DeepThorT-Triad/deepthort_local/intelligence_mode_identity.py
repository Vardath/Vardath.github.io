"""Independent scoped dependency identity; not a runtime readiness claim.

Called inside the existing private interpreter in a later integration pass.
No installation, imports of optional libraries, network or readiness mutations.
"""
import hashlib
import json
import re
from importlib import metadata

ROOTS={
    '--verify-refactoring':('libcst','pyyaml'),
    '--unit-conversion':('pint','flexcache','flexparser','platformdirs'),
    '--vector-search':('sqlite-vec',),
    '--google-drive-list-plan':('google-api-python-client',),
    '--calendar-recurrence':('python-dateutil',),
    '--cron-recurrence':('croniter',),
    '--structural-source':('ast-grep-py',),
    '--api-get-cases':('schemathesis','hypothesis'),
}
from .intelligence_mode_reasoning_fixtures import PROFILES as REASONING_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in REASONING_PROFILES.items()})
from .intelligence_mode_logic_fixtures import PROFILES as LOGIC_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in LOGIC_PROFILES.items()})
from .intelligence_mode_planning_fixtures import PROFILES as PLANNING_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in PLANNING_PROFILES.items()})
from .intelligence_mode_scientific_fixtures import PROFILES as SCIENTIFIC_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in SCIENTIFIC_PROFILES.items()})
from .intelligence_mode_core_fixtures import PROFILES as CORE_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in CORE_PROFILES.items()})
from .intelligence_mode_probability_fixtures import PROFILES as PROBABILITY_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in PROBABILITY_PROFILES.items()})
from .intelligence_mode_platform_fixtures import PROFILES as PLATFORM_PROFILES
ROOTS.update({mode:roots for mode,(roots,_) in PLATFORM_PROFILES.items()})
# diagnose explicitly verifies typing-extensions on Python <3.13, even if
# dependency metadata does not expose it via an applicable edge.
HASH=re.compile(r'[0-9a-f]{64}')

def scoped_identity(mode,source,*,distribution=None,environment=None):
    """Return exact selected manifest/installed metadata closure for this mode.

    Missing or incompatible packages in unrelated modes do not affect identity.
    This only establishes metadata consistency, never successful native execution.
    """
    if mode not in ROOTS:raise ValueError('Unknown independent mode profile')
    try:
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.utils import canonicalize_name
    distribution=distribution or metadata.distribution
    environment=dict(environment or {})
    def applies(req,extras=()):
        return not req.marker or any(req.marker.evaluate({**environment,'extra':e})
                                     for e in ('',*extras))
    pins={}
    for line in source.splitlines():
        if not line.strip() or line.lstrip().startswith('#'):continue
        parts=line.strip().split('--hash=sha256:')
        req=Requirement(parts[0].strip())
        if not applies(req):continue
        name=canonicalize_name(req.name)
        pins.setdefault(name,[]).append((req,tuple(sorted(p.strip() for p in parts[1:]))))
    pending=[Requirement(name) for name in ROOTS[mode]]
    if mode=='--memory-contract-feedback':
        conditional=Requirement('typing-extensions; python_version < "3.13"')
        if applies(conditional):pending.append(conditional)
    seen=set();packages={};issues=[]
    while pending:
        req=pending.pop()
        name=canonicalize_name(req.name)
        key=(name,tuple(sorted(req.extras)),str(req.specifier))
        if key in seen:continue
        seen.add(key)
        rows=pins.get(name,[])
        if name=='numpy' and not rows:
            from .intelligence_shared_runtime_identity import numpy_identity
            observed=numpy_identity(req,distribution=distribution,environment=environment)
            if observed['status']!='metadata_consistent':
                issues.append({'package':name,'status':observed['status']});continue
            # Retain every requesting specifier; repeated paths must not
            # overwrite evidence of an earlier requirement.
            packages.setdefault(name,{'provider':'openvino-runtime','observations':{}})
            packages[name]['observations'][str(req)]=observed
            continue
        if len(rows)!=1:
            issues.append({'package':name,'status':'missing_or_ambiguous_pin'});continue
        pin,hashes=rows[0]
        specs=list(pin.specifier)
        if (pin.url or req.url or len(specs)!=1 or specs[0].operator!='=='
                or '*' in specs[0].version or not hashes or any(not HASH.fullmatch(h) for h in hashes)):
            issues.append({'package':name,'status':'invalid_pin'});continue
        try:dist=distribution(name)
        except metadata.PackageNotFoundError:
            issues.append({'package':name,'status':'missing'});continue
        if not pin.specifier.contains(dist.version,prereleases=True) or (req.specifier and not req.specifier.contains(dist.version,prereleases=True)):
            issues.append({'package':name,'status':'incompatible','installed':dist.version});continue
        declared=sorted(dist.requires or ())
        packages[name]={'version':dist.version,'pin':str(pin),'hashes':list(hashes),'requires':declared}
        for raw in declared:
            child=Requirement(raw)
            if applies(child,tuple(sorted(set(req.extras)|set(pin.extras)))):pending.append(child)
    if issues:return {'status':'inconsistent','issues':issues}
    body={'mode':mode,'packages':packages}
    digest=hashlib.sha256(json.dumps(body,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return {'status':'metadata_consistent','identity_sha256':digest,**body}
