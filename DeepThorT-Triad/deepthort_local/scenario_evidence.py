"""Source-bound, read-only selection of finite scientific scenario libraries.

The model selects a tool; owner-supplied structured assumptions are not
retyped by the model. Every result still comes from the original local tools.
"""
import json
import re
from .structured_source import strict_json

PREFIX='COBBLE_SCIENTIFIC_LIBRARY_SELECTION\n'
GUIDANCE=('Select a read-only evidence library for the supplied question. '
          'This is selection only, not calculation. Choose none if unsuitable.')
UNCHECKED='I could not verify the supplied scenario using the local evidence libraries. No verified result was produced.'
DESCRIPTIONS={
    'bayesian-query':'conditional probability on explicit binary Bayesian assumptions',
    'resource-simulation':'simulate the supplied jobs in FIFO order',
    'resource-optimization':'find an improved feasible schedule for supplied jobs',
    'none':'no appropriate evidence tool',
}
DATA_LABEL=re.compile(r'\binput\s*:\s*(?=\{)',re.I)

def source_input(role,query):
    # Only explicit, bounded JSON input is eligible. Natural language or
    # ambiguous multiple inputs continue through the ordinary library path.
    if role not in ('janus','receptionist') or len(query)>3200:
        return None
    labels=list(DATA_LABEL.finditer(query))
    if len(labels)!=1:
        return None
    label=labels[0]
    prefix=query[:label.start()]
    if not re.search(r'\b(?:calculate|check|verify|validate|use|simulate|optimi[sz]e)\b',prefix,re.I):
        return None
    raw=query[label.end():]
    try:
        _,end=json.JSONDecoder().raw_decode(raw)
        data=strict_json(raw[:end])
        if '{' in raw[end:] or not isinstance(data,dict):
            return None
        from .role_library import _data
        _data(data)
        if set(data)=={'nodes','evidence','query'} and re.search(r'bayesian|conditional probabilit',prefix,re.I):
            from .intelligence_bayesian import validate
            validate(data)
            return data,('bayesian-query',)
        if set(data)=={'capacity','jobs'} and re.search(r'simulat|optim|resource allocat|queue time',prefix,re.I):
            from .intelligence_simulation import validate
            validate(**data)
            return data,('resource-simulation','resource-optimization')
    except (ValueError,TypeError,RecursionError,OverflowError):
        return None
    return None

def selection_prompt(query,scenario,retry=False):
    _,options=scenario
    ops=list(options)+['none']
    # No model-provided arguments are accepted in this phase.
    return (PREFIX+'OPTIONS: '+json.dumps(ops,separators=(',',':'))+'\n'+
            '\n'.join(name+': '+DESCRIPTIONS[name] for name in ops)+
            '\nQUESTION: '+query+'\nReturn only {"operation":"<selected id>"}. '
            'Do not calculate an answer.'+(' Select the evidence library now.' if retry else ''))

def selection_schema(prompt):
    if prompt.startswith(FINAL_PREFIX):return result_schema(prompt)
    match=re.match(re.escape(PREFIX)+r'OPTIONS: ([^\n]+)\n',prompt)
    if not match:
        return None
    try:options=strict_json(match[1])
    except ValueError:return None
    if options not in [['bayesian-query','none'],['resource-simulation','resource-optimization','none']]:
        return None
    return json.dumps({'type':'object','properties':{'operation':{'enum':options}},
                       'required':['operation'],'additionalProperties':False},separators=(',',':'))

def selected_request(answer,scenario):
    from .chat_action_router import typed_model_json
    from .role_library import MARKER
    data,options=scenario
    try:value=typed_model_json(answer)
    except (ValueError,TypeError,RecursionError):return ''
    if not isinstance(value,dict) or set(value)!={'operation'} or value['operation'] not in options:
        return ''
    return MARKER+json.dumps({'operation':value['operation'],'input':data},separators=(',',':'))

def checked_summary(evidence,scenario):
    """Verify native results and summarize exact fields without invented data."""
    data,options=scenario
    try:
        for operation in options:
            prefix=operation+' output on the supplied data only: '
            if not evidence.startswith(prefix):continue
            raw=strict_json(evidence[len(prefix):])
            if operation=='bayesian-query':
                from .intelligence_bayesian import checked_backends
                return checked_backends(data,raw)
            if operation=='resource-simulation':
                from .intelligence_simulation import checked_result
                result=checked_result(**data,result=raw)
                return result
            from .intelligence_resource_optimization import checked
            result=checked(**data,receipt=raw)
            return {'status':result['status'],'fifo_finish':result['fifo_finish'],
                    'optimized_finish':result['schedule']['finish'],'schedule':result['schedule'],
                    'feasibility_checked':result['feasibility_checked'],
                    'independent_optimality_verified':result['independent_optimality_verified'],
                    'assumptions_only':result['assumptions_only'],'authority':False}
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        pass
    return None

# Explicit JSON-only scientific replies use syntax constraints, not answer
# constraints. The model still has to read the independently checked result.
FINAL_PREFIX=PREFIX+'RESULT\n'
FINAL_FIELDS={
    'posterior':('string','null'), 'status':('string',),
    'assumptions_only':('boolean',), 'causal_claim_verified':('boolean',),
    'authority':('boolean',), 'independent_exact_check':('boolean',),
    'claims_verified':('boolean',),'finish':('integer',),'total_wait':('integer',),
    'fifo_finish':('integer',),'optimized_finish':('integer',),
    'feasibility_checked':('boolean',),'independent_optimality_verified':('boolean',),
}
FINAL_INVALID=('The local calculation was independently checked, but the model '
               'could not present the requested JSON result accurately.')
def requested_fields(query,verified):
    match=re.search(r'\b(?:return|output|reply with)\s+(?:only\s+JSON|JSON\s+only)\s+with\s+keys\s+'
                    r'([a-z_]+(?:\s*,\s*[a-z_]+)*)(?=[\s.,]|$)', query,re.I)
    if not match:return None
    keys=[k.strip() for k in match[1].split(',')]
    # A trailing instruction such as ", using the checked result" is not
    # another output key. Only exact recognized fields are supported.
    if keys[-1]=='using':keys.pop()
    if not keys or len(set(keys))!=len(keys):return None
    types={str:'string',bool:'boolean',int:'integer',type(None):'null'}
    fields={}
    for key in keys:
        typ=types.get(type(verified.get(key)))
        if key not in verified or typ not in FINAL_FIELDS.get(key,()):return None
        fields[key]=typ
    return fields

def result_prompt(written,fields,retry=False):
    return (FINAL_PREFIX+'FIELDS: '+json.dumps(fields,separators=(',',':'))+'\n'+written+
            '\nReturn exactly these JSON fields with their declared types. '
            'The exact posterior is a JSON string including quotation marks, never an unquoted fraction. '
            'Copy the checked values; do not add other keys.'+
            (' Your previous response did not preserve the verified JSON fields. Correct it now.' if retry else ''))

def result_schema(prompt):
    match=re.match(re.escape(FINAL_PREFIX)+r'FIELDS: ([^\n]+)\n',prompt)
    if not match:return None
    try:fields=strict_json(match[1])
    except ValueError:return None
    if not isinstance(fields,dict) or not fields or any(
            not isinstance(typ,str) or typ not in FINAL_FIELDS.get(k,()) for k,typ in fields.items()):
        return None
    return json.dumps({'type':'object','properties':{k:{'type':v} for k,v in fields.items()},
                       'required':list(fields),'additionalProperties':False},separators=(',',':'))

def checked_final(answer,fields,verified):
    from .chat_action_router import typed_model_json
    try:value=typed_model_json(answer)
    except (ValueError,TypeError,RecursionError):return None
    if not isinstance(value,dict) or set(value)!=set(fields):return None
    if any(type(value[key]) is not type(verified[key]) or value[key]!=verified[key] for key in fields):
        return None
    return json.dumps(value,separators=(',',':'),ensure_ascii=False)
