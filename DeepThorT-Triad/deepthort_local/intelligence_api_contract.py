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
    from schemathesis.openapi.checks import JsonSchemaError,response_schema_conformance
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
