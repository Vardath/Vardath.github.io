"""Fixed local contract comparison preparation; no project or network execution."""
import hashlib
import json

VERSION='4.30.1'
ROUTE='/health'
SPEC={'title':'Local verification fixture','version':'1.0','endpoints':[
    {'path':ROUTE,'method':'get','id':'health','summary':'Read health','request':[],
     'response':[{'name':'count','type':'integer','required':True}],'status':200}]}

def fixture(*,valid):
    from .api_contract import contract
    if type(valid) is not bool:raise ValueError('Expected explicit fixture variant')
    document=json.dumps(contract(SPEC),sort_keys=True,ensure_ascii=True).encode('ascii')
    observed=[]
    def app(environ,start_response):
        method=environ.get('REQUEST_METHOD')
        path=environ.get('PATH_INFO')
        observed.append((method,path))
        if method=='GET' and path=='/openapi.json':
            status='200 OK';body=document
        elif method=='GET' and path==ROUTE:
            status='200 OK';body=b'{"count":2}' if valid else b'{"count":"2"}'
        else:
            status='404 Not Found';body=b'{}'
        start_response(status,[('Content-Type','application/json'),('Content-Length',str(len(body)))])
        return [body]
    return app,observed,hashlib.sha256(document).hexdigest()

def compare(*,check=None,check_version=None):
    """Compare exact same reviewed contract with valid and invalid responses."""
    from importlib.metadata import version
    if (check_version or version)('schemathesis')!=VERSION:
        raise RuntimeError('Unexpected Schemathesis version')
    if check is None:check=native_check
    evidence={}
    for label,valid in (('valid',True),('invalid',False)):
        app,calls,digest=fixture(valid=valid)
        result=check(app)
        if result not in ('conforms','schema_violation'):
            raise ValueError('Unexpected validation evidence')
        if calls!=[('GET','/openapi.json'),('GET',ROUTE)]:
            raise ValueError('Unexpected fixture request trace')
        evidence[label]={'result':result,'contract_sha256':digest}
    if evidence['valid']['contract_sha256']!=evidence['invalid']['contract_sha256']:
        raise ValueError('Contract changed between comparisons')
    if evidence['valid']['result']!='conforms' or evidence['invalid']['result']!='schema_violation':
        raise ValueError('Contract negative control not detected')
    return {'status':'observed','backend':'schemathesis','fixture_only':True,
            'generated_cases':0,'production_changed':False,'evidence':evidence}

def native_check(app):
    import schemathesis
    from schemathesis.config import SchemathesisConfig
    from schemathesis.core.failures import FailureGroup
    from schemathesis.openapi.checks import JsonSchemaError
    from schemathesis.specs.openapi.checks import response_schema_conformance
    schema=schemathesis.openapi.from_wsgi('/openapi.json',app,config=SchemathesisConfig())
    case=schema[ROUTE]['GET'].Case()
    try:
        case.call_and_validate(checks=[response_schema_conformance])
    except JsonSchemaError:
        return 'schema_violation'
    except FailureGroup as error:
        if error.exceptions and all(isinstance(item,JsonSchemaError) for item in error.exceptions):
            return 'schema_violation'
        raise
    return 'conforms'

GENERATED_ROUTE='/calculate'
MAX_GENERATED=5

def generated_fixture():
    """Pure, fixed WSGI endpoint: no writes, network or user-provided code."""
    from .api_contract import contract
    spec={'title':'Local generated fixture','version':'1.0','endpoints':[
        {'path':GENERATED_ROUTE,'method':'post','id':'calculate','summary':'Return value',
         'request':[{'name':'count','type':'integer','required':True}],
         'response':[{'name':'count','type':'integer','required':True}],'status':200}]}
    document=json.dumps(contract(spec),sort_keys=True,ensure_ascii=True).encode('ascii')
    trace=[];values=[]
    def app(environ,start_response):
        method=environ.get('REQUEST_METHOD');path=environ.get('PATH_INFO')
        trace.append((method,path))
        if (method,path)==('GET','/openapi.json'):
            status='200 OK';body=document
        elif (method,path)==('POST',GENERATED_ROUTE):
            size=int(environ.get('CONTENT_LENGTH') or 0)
            if not 0<size<=8192:raise ValueError('Unexpected fixture payload size')
            data=json.loads(environ['wsgi.input'].read(size))
            if not isinstance(data,dict) or set(data)!={'count'} or type(data['count']) is not int:
                raise ValueError('Generated positive request violates reviewed fixture contract')
            values.append(data['count'])
            body=json.dumps(data,ensure_ascii=True).encode('ascii');status='200 OK'
        else:
            status='404 Not Found';body=b'{}'
        start_response(status,[('Content-Type','application/json'),('Content-Length',str(len(body)))])
        return [body]
    return app,trace,values,hashlib.sha256(document).hexdigest()

def generated_evidence(trace,values,checked,digest):
    if (type(checked) is not int or not 2<=checked<=MAX_GENERATED
            or len(values)!=checked or len(set(values))<2
            or any(type(value) is not int for value in values)
            or trace!=[('GET','/openapi.json')]+[('POST',GENERATED_ROUTE)]*checked):
        raise ValueError('Missing or inconsistent generated case evidence')
    return {'generated_cases':checked,'distinct_inputs':len(set(values)),
            'contract_sha256':digest,'fixture_only':True,'production_changed':False}

def generated_check():
    import schemathesis
    from schemathesis.config import SchemathesisConfig
    from schemathesis.specs.openapi.checks import response_schema_conformance
    from hypothesis import given,settings,Phase
    app,trace,values,digest=generated_fixture()
    schema=schemathesis.openapi.from_wsgi('/openapi.json',app,config=SchemathesisConfig())
    checked=0
    @settings(max_examples=MAX_GENERATED,derandomize=True,database=None,
              deadline=None,phases=(Phase.generate,))
    @given(case=schema[GENERATED_ROUTE]['POST'].as_strategy())
    def verify(case):
        nonlocal checked
        response=case.call_and_validate(checks=[response_schema_conformance])
        if response.status_code!=200:raise ValueError('Unexpected fixture response status')
        checked+=1
    verify()
    return generated_evidence(trace,values,checked,digest)


def reviewed_get_domain(spec,endpoint,parameters,port):
    """Project contract plus explicitly supplied finite path values, no network.

    Returns the only concrete paths eligible for generated GET cases.
    """
    import itertools
    import re
    from .api_contract import checked
    from .api_testing import target,MAX_CASES
    checked(spec)
    found=[e for e in spec['endpoints'] if e['id']==endpoint and e['method']=='get']
    if len(found)!=1:raise ValueError('Choose one declared GET endpoint')
    e=found[0]
    names=re.findall(r'\{([^}]+)\}',e['path'])
    if not names or not isinstance(parameters,dict) or set(parameters)!=set(names):
        raise ValueError('Supply the finite domain for every path parameter')
    total=1
    for name in names:
        values=parameters[name]
        if (not isinstance(values,list) or not 1<=len(values)<=MAX_CASES
                or any(not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9_~-]{1,80}',v) for v in values)
                or len(set(values))!=len(values)):
            raise ValueError('Invalid explicit path parameter domain')
        total*=len(values)
        if total>MAX_CASES:raise ValueError('Explicit GET domain exceeds existing case bound')
    paths={}
    for values in itertools.product(*(parameters[n] for n in names)):
        path=e['path'].format(**dict(zip(names,values)))
        target(port,path)
        paths[tuple(values)]=path
    return e,names,paths

def generate_reviewed_get_cases(spec,endpoint,parameters,port):
    """Generate concrete existing API-test specifications offline for review.

    Native Schemathesis only sees a host-owned contract document. No project
    imports, network requests, credentials, or execution of generated cases.
    """
    from importlib.metadata import version
    from .api_contract import contract
    from .api_testing import checked
    if version('schemathesis')!=VERSION:raise RuntimeError('Unexpected Schemathesis version')
    e,names,paths=reviewed_get_domain(spec,endpoint,parameters,port)
    import schemathesis
    from schemathesis.config import SchemathesisConfig
    from hypothesis import given,settings,Phase
    document=contract(spec)
    operation=document['paths'][e['path']]['get']
    for param in operation['parameters']:
        param['schema']['enum']=parameters[param['name']]
    schema=schemathesis.openapi.from_dict(document,config=SchemathesisConfig())
    observed=set()
    @settings(max_examples=32,derandomize=True,database=None,deadline=None,phases=(Phase.generate,))
    @given(case=schema[e['path']]['GET'].as_strategy())
    def generate(case):
        if case.method.upper()!='GET' or case.path!=e['path'] or set(case.path_parameters or {})!=set(names):
            raise ValueError('Unexpected generated operation')
        values=tuple(case.path_parameters[n] for n in names)
        if values not in paths:raise ValueError('Generated path outside explicit domain')
        observed.add(values)
    generate()
    if not observed:raise ValueError('No generated GET cases')
    # Stable ordering; no unsupported claim that sampling covers every value.
    cases=[{'id':'generated_'+str(i+1),'path':paths[key],'status':e['status'],'json_fields':{},'response_fields':e['response']}
           for i,key in enumerate(sorted(observed))]
    return {'spec':checked({'port':port,'cases':cases}),'generated_cases':len(cases),
            'domain_size':len(paths),'domain_complete':len(observed)==len(paths),
            'contract_sha256':hashlib.sha256(json.dumps(document,sort_keys=True,ensure_ascii=True).encode()).hexdigest(),
            'requests_executed':0,'response_schema_verified':False}

def checked_generated_get(spec,endpoint,parameters,port,result):
    """Independently check every generated path and contract binding before export."""
    from .api_contract import contract
    from .api_testing import checked
    e,names,paths=reviewed_get_domain(spec,endpoint,parameters,port)
    document=contract(spec)
    for param in document['paths'][e['path']]['get']['parameters']:
        param['schema']['enum']=parameters[param['name']]
    digest=hashlib.sha256(json.dumps(document,sort_keys=True,ensure_ascii=True).encode()).hexdigest()
    if (not isinstance(result,dict) or set(result)!={'spec','generated_cases','domain_size','domain_complete',
            'contract_sha256','requests_executed','response_schema_verified'}
            or result['contract_sha256']!=digest or type(result['requests_executed']) is not int
            or result['requests_executed']!=0 or result['response_schema_verified'] is not False
            or type(result['domain_size']) is not int or result['domain_size']!=len(paths)):
        raise ValueError('Invalid generated API contract evidence')
    generated=checked(result['spec'])
    cases=generated['cases']
    if (generated['port']!=port or type(result['generated_cases']) is not int
            or result['generated_cases']!=len(cases) or len(cases)>len(paths)
            or result['domain_complete'] is not (len(cases)==len(paths))):
        raise ValueError('Invalid generated API domain coverage')
    permitted=set(paths.values());seen=set()
    for i,c in enumerate(cases):
        if (c['id']!='generated_'+str(i+1) or c['path'] not in permitted or c['path'] in seen
                or c['status']!=e['status'] or c['json_fields']!={}
                or c.get('response_fields')!=e['response']):
            raise ValueError('Generated case differs from reviewed contract')
        seen.add(c['path'])
    return generated
