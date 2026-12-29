"""Independent per-role context/cache admission. Estimates are not measured KV usage."""
import json
from dataclasses import dataclass
from pathlib import Path

GIB=1024**3
BASE_CONTEXT=4096
# Targets, not guarantees. The fallback preserves the previous installed profile.
TARGETS={'janus':32768,'sentinel':16384,'implementation':32768,'memory':32768,
         'multimedia':16384,'receptionist':4096}
TEXT_ROLES=('janus','sentinel','implementation','memory')
LEVELS=(4096,8192,16384,32768)

@dataclass(frozen=True)
class CacheProfile:
    context:int
    blocks:int
    estimated_extra_bytes:int
    def receipt(self):
        return {'context_tokens':self.context,'kv_blocks':self.blocks,
                'estimated_extra_bytes':self.estimated_extra_bytes,
                'prefix_caching':False,'precision':'u8'}

def valid_context(role,context):
    return (role in (*TEXT_ROLES,'receptionist') and type(context) is int and
            context in LEVELS and context<=TARGETS[role])

def profile(role,context=BASE_CONTEXT,extra=0):
    if not valid_context(role,context):raise ValueError('Invalid role cache context')
    # Scale established 256-block/4096-token profile proportionally.
    # No dependence on an unverified runtime block size.
    return CacheProfile(context,256*context//BASE_CONTEXT,extra)

def config_geometry(data):
    if not isinstance(data,dict):return None
    data=data.get('text_config',data)
    if not isinstance(data,dict):return None
    layers=data.get('num_hidden_layers')
    heads=data.get('num_key_value_heads',data.get('num_attention_heads'))
    dim=data.get('head_dim')
    if dim is None:
        size,attention=data.get('hidden_size'),data.get('num_attention_heads')
        if type(size) is int and type(attention) is int and attention>0 and size%attention==0:
            dim=size//attention
    maximum=data.get('max_position_embeddings')
    if any(type(x) is not int or x<1 for x in (layers,heads,dim,maximum)):return None
    # 2 tensors * 2 bytes conservative per element (twice nominal u8).
    # Extra padding, hybrid/linear cache and runtime overhead remain unmeasured.
    return maximum,4*layers*heads*dim

def installed_geometry(path):
    try:
        path=Path(path)
        if path.stat().st_size>1024*1024:return None
        return config_geometry(json.loads(path.read_text('utf-8')))
    except (OSError,ValueError,TypeError):return None

def allocate(sample, geometries, weights, memory_child_limit=3*GIB):
    """Reserve for weights, normal runtime, future Gemma and OS physical headroom.
    Divide remaining estimated expansion budget between four text roles.
    Missing metadata or low headroom keeps baseline. Never modify OS limits.
    """
    out={r:profile(r) for r in TEXT_ROLES}
    try:cap,available,total,cpu_rate=sample
    except (TypeError,ValueError):return out
    if any(type(x) is not int for x in (cap,available,total,cpu_rate)) or not (
            0<cap<=total and 0<=available<=total and 0<cpu_rate<=8500):return out
    # CPU scheduling and context memory are different resources. Medium
    # may admit a larger cache when its actual cooperative RAM budget fits.
    from .resource_policy import admission_budget
    cap,available,total=admission_budget(cap,available,total,cpu_rate)
    if any(type(weights.get(r)) is not int or weights[r]<=0 for r in TEXT_ROLES):return out
    # Reserve 2 GiB per text worker, 1 GiB desktop/broker, 6 GiB Gemma.
    baseline=sum(weights[r] for r in TEXT_ROLES)+15*GIB
    extra=max(0,min(cap,available-total//10)-baseline)
    remaining=extra
    # One modest floor for reading adjacent document sections before dividing
    # optional cache growth. It stays inside the same measured budget.
    janus=geometries.get('janus')
    if janus:
        maximum,per_token=janus
        if type(maximum) is int and maximum>=8192 and type(per_token) is int and per_token>0:
            added=(8192-BASE_CONTEXT)*per_token
            if added<=remaining:
                out['janus']=profile('janus',8192,added)
                remaining-=added
    for i,role in enumerate(TEXT_ROLES):
        geometry=geometries.get(role)
        if not geometry:continue
        maximum,per_token=geometry
        if type(maximum) is not int or type(per_token) is not int or per_token<=0:continue
        share=remaining//(len(TEXT_ROLES)-i)
        if role=='memory':
            # Existing dedicated nested 3 GiB hard limit remains unchanged.
            share=min(share,max(0,memory_child_limit-weights[role]-2*GIB))
        for level in reversed(LEVELS):
            if level<=BASE_CONTEXT:break
            if level<=out[role].context:break
            added=(level-BASE_CONTEXT)*per_token
            growth=added-out[role].estimated_extra_bytes
            if level<=min(maximum,TARGETS[role]) and growth<=share:
                out[role]=profile(role,level,added);remaining-=growth;break
    return out

def fallback_profiles(role,selected):
    """Try intermediate admitted cache sizes before abandoning expansion."""
    return [profile(role,level,selected.estimated_extra_bytes*(level-BASE_CONTEXT)//max(1,selected.context-BASE_CONTEXT))
            for level in reversed(LEVELS) if BASE_CONTEXT<=level<=selected.context and valid_context(role,level)]

def installed_profiles(sample):
    from .triad_profiles import ALL_PROFILES,model_path,installed_files
    geometries={};weights={}
    for role,p in ALL_PROFILES.items():
        geometries[role]=installed_geometry(model_path(role)/'config.json')
        try:weights[role]=sum(x['size'] for x in installed_files(role).values())
        except (OSError,ValueError,TypeError,KeyError):weights[role]=p[3]+256*1024**2
    return allocate(sample,geometries,weights)
