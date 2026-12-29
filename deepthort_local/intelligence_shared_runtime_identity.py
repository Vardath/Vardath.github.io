"""Dependency identity for the explicitly shared OpenVINO NumPy installation.

Unlike intelligence manifest wheels, these runtime distributions were installed
by the existing OpenVINO installer. Metadata consistency is not wheel hash or
installed file integrity verification. No package installation or imports.
"""
import sys
from importlib import metadata
from .triad_profiles import RUNTIME_VERSION

def numpy_identity(requirement,*,distribution=None,environment=None):
    """Only accept NumPy through the pinned runtime's actual dependency graph."""
    try:
        from packaging.requirements import Requirement
        from packaging.utils import canonicalize_name
        from packaging.markers import default_environment
    except ImportError:
        from pip._vendor.packaging.requirements import Requirement
        from pip._vendor.packaging.utils import canonicalize_name
        from pip._vendor.packaging.markers import default_environment
    distribution=distribution or metadata.distribution
    env={**default_environment(),**(environment or {}),'extra':''}
    wanted=Requirement(str(requirement))
    if canonicalize_name(wanted.name)!='numpy' or wanted.url or wanted.extras:
        raise ValueError('Only the shared NumPy dependency is supported')
    def fail(status,package):
        return {'status':status,'package':package}
    def read(req):
        name=canonicalize_name(req.name)
        if req.url:raise ValueError('Direct URL runtime dependency unsupported')
        dist=distribution(name)
        if not req.specifier.contains(dist.version,prereleases=True):
            raise ValueError('Incompatible shared runtime version: '+name)
        return dist
    # Traverse only the declared runtime chain leading to NumPy, never allow
    # arbitrary unpinned packages into an intelligence dependency profile.
    permitted={'openvino-genai','openvino','openvino-tokenizers','numpy'}
    records={};links=[];pending=[('runtime',Requirement('openvino-genai=='+RUNTIME_VERSION))]
    seen=set();found=False
    try:
        while pending:
            parent,req=pending.pop()
            name=canonicalize_name(req.name)
            if name not in permitted:continue
            key=(parent,str(req))
            if key in seen:continue
            seen.add(key)
            dist=read(req)
            links.append({'parent':parent,'requirement':str(req),'package':name})
            records[name]={'version':dist.version,'requires':sorted(dist.requires or ())}
            if name=='numpy':
                read(wanted)
                found=True
                continue
            for raw in dist.requires or ():
                child=Requirement(raw)
                if canonicalize_name(child.name) in permitted and (not child.marker or child.marker.evaluate(env)):
                    pending.append((name,child))
    except metadata.PackageNotFoundError as exc:
        return fail('missing',str(exc.name or 'shared runtime'))
    except (ValueError,TypeError):
        return fail('incompatible','shared runtime')
    if not found:return fail('unproven_runtime_dependency','numpy')
    return {'status':'metadata_consistent','provider':'openvino-runtime',
            'runtime_version':RUNTIME_VERSION,'requested':str(wanted),
            'packages':records,'links':sorted(links,key=lambda row:(row['parent'],row['requirement'])),
            'wheel_hash_verified':False,'installed_files_verified':False}
