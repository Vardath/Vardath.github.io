"""Fixed JSON Schema contracts for existing Memory/Sentinel correction prompts."""
import sys
from importlib.metadata import version

VERSIONS={'jsonschema':'4.25.1','attrs':'25.3.0','referencing':'0.36.2',
          'jsonschema-specifications':'2025.4.1','rpds-py':'0.27.1'}
ROLES=frozenset(('MEMORY_SELECT','SENTINEL_MEMORY_SELECT','SENTINEL_MEMORY_CHALLENGE'))
# No raw validation errors, unexpected property names, IDs, or model text
# are copied into corrective instructions.
MESSAGES={
    'required':'Supply every required field.',
    'additionalProperties':'Remove all extra fields.',
    'type':'Use the required JSON value types.',
    'enum':'Use only offered IDs or the specified basis values.',
    'uniqueItems':'Do not repeat selected records.',
    'maxItems':'Respect the existing selection contract.',
    'minItems':'Include every offered record in the checklist.',
    'minLength':'Give a nonempty reason.',
    'maxLength':'Keep the reason within the existing length contract.',
    'pattern':'Give a reason containing non-whitespace text.',
    'false':'Do not invent records when none were offered.',
    'coverage':'Checklist must contain every offered ID exactly once.',
    'json':'Return one complete JSON object only.',
}

def object_schema(properties):
    return {'type':'object','properties':properties,
            'required':list(properties),'additionalProperties':False}

def schema_for(role,offered):
    if role not in ROLES or not isinstance(offered,list) or any(not isinstance(i,str) for i in offered) or len(set(offered))!=len(offered):
        raise ValueError('Invalid memory contract identity')
    ids={'type':'string','enum':offered} if offered else False
    if role=='SENTINEL_MEMORY_CHALLENGE':
        row=object_schema({'id':ids,'basis':{'enum':['OBSERVATION','DECISION','PROCEDURE','PROPOSAL','UNKNOWN']},
                           'direct':{'type':'boolean'},'compatible':{'type':'boolean'}})
        return object_schema({'checks':{'type':'array','items':row,
                              'minItems':len(offered),'maxItems':len(offered)}})
    return object_schema({'keep':{'type':'array','items':ids,'uniqueItems':True,'maxItems':3},
                          'reason':{'type':'string','minLength':1,'maxLength':400,'pattern':r'\S'}})

def diagnose(role,answer,offered):
    from jsonschema import Draft202012Validator
    from .memory_governor import review_json
    pins=dict(VERSIONS)
    if sys.version_info<(3,13):pins['typing-extensions']='4.15.0'
    if any(version(name)!=pin for name,pin in pins.items()):
        raise RuntimeError('Unexpected JSON Schema dependency version')
    schema=schema_for(role,offered)
    try:obj=review_json(answer)
    except (ValueError,TypeError,RecursionError):return {'codes':['json']}
    codes=set()
    for error in Draft202012Validator(schema).iter_errors(obj):
        code=error.validator
        if code is None and error.schema is False:code='false'
        if code in MESSAGES:codes.add(code)
    if role=='SENTINEL_MEMORY_CHALLENGE' and not codes:
        if isinstance(obj,dict) and isinstance(obj.get('checks'),list):
            ids=[row['id'] for row in obj['checks']]
            if len(ids)!=len(set(ids)) or set(ids)!=set(offered):codes.add('coverage')
    return {'codes':sorted(codes)}

def correction_feedback(role,answer,offered):
    """On a rejected reply only, obtain bounded host-authored format advice."""
    from .intelligence_runtime import invoke
    try:
        result=invoke('--memory-contract-feedback',{'role':role,'answer':answer,'offered':sorted(offered)},timeout=5)
        codes=result.get('codes')
        if not isinstance(codes,list) or any(not isinstance(c,str) or c not in MESSAGES for c in codes):
            return ''
        return ' '.join(MESSAGES[c] for c in sorted(set(codes)))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        return ''
