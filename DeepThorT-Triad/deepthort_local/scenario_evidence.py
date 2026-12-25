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
