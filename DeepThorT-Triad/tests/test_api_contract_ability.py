import copy
import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.api_contract import contract,review,execute
S={'title':'Project API','version':'1.0','endpoints':[
    {'path':'/items/{item_id}','method':'get','id':'get_item','summary':'Read item','request':[],
     'response':[{'name':'name','type':'string','required':True}],'status':200},
    {'path':'/items','method':'post','id':'create_item','summary':'Create item',
     'request':[{'name':'name','type':'string','required':True}],'response':[],'status':201}]}
class ContractTests(unittest.TestCase):
    def test_routes_parameters_and_schemas(self):
        result=contract(S);self.assertEqual(result['openapi'],'3.1.0')
        get=result['paths']['/items/{item_id}']['get']
        self.assertEqual(get['parameters'][0]['name'],'item_id')
        self.assertEqual(get['responses']['200']['content']['application/json']['schema']['required'],['name'])
        self.assertTrue(result['paths']['/items']['post']['requestBody']['required'])
    def test_ambiguous_routes_and_invalid_body(self):
        s=copy.deepcopy(S);s['endpoints'][1]['path']='/items/{other}'
        with self.assertRaises(ValueError):contract(s)
        s=copy.deepcopy(S);s['endpoints'][0]['status']=204
        with self.assertRaises(ValueError):contract(s)
        s=copy.deepcopy(S);s['endpoints'][0]['request']=S['endpoints'][1]['request']
        with self.assertRaises(ValueError):contract(s)
    def test_approved_export(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'spec.json').write_text(json.dumps(S),encoding='utf-8')
            plan,_=review(root,'spec.json','openapi.json')
            r=execute(root,plan);self.assertFalse(r['server_started'])
            self.assertEqual(json.loads((root/'openapi.json').read_text()),contract(S))
            plan,_=review(root,'spec.json','later.json')
            (root/'spec.json').write_text(json.dumps(dict(S,title='changed')),encoding='utf-8')
            with self.assertRaises(ValueError):execute(root,plan)

class ContractComparisonPreparationTests(unittest.TestCase):
    def test_fixed_in_process_fixture_and_exact_negative_control(self):
        from deepthort_local.intelligence_api_contract import compare,ROUTE
        def check(app):
            def request(path):
                status=[]
                body=b''.join(app({'REQUEST_METHOD':'GET','PATH_INFO':path},
                                  lambda s,h:status.append(s)))
                self.assertEqual(status,['200 OK'])
                return json.loads(body)
            schema=request('/openapi.json')
            self.assertEqual(schema['paths'][ROUTE]['get']['responses']['200']['content']
                             ['application/json']['schema']['properties']['count']['type'],'integer')
            return 'conforms' if type(request(ROUTE)['count']) is int else 'schema_violation'
        result=compare(check=check,check_version=lambda name:'4.30.1')
        self.assertTrue(result['fixture_only'])
        self.assertEqual(result['generated_cases'],0)
        self.assertFalse(result['production_changed'])
        with self.assertRaisesRegex(ValueError,'request trace'):
            compare(check=lambda app:'conforms',check_version=lambda name:'4.30.1')
        with self.assertRaisesRegex(RuntimeError,'version'):
            compare(check=check,check_version=lambda name:'4.34.4')

    def test_generated_fixture_evidence_checks(self):
        from io import BytesIO
        from deepthort_local.intelligence_api_contract import generated_fixture,generated_evidence,GENERATED_ROUTE
        app,trace,values,digest=generated_fixture()
        def request(method,path,body=b''):
            status=[]
            result=b''.join(app({'REQUEST_METHOD':method,'PATH_INFO':path,
                                 'CONTENT_LENGTH':str(len(body)),'wsgi.input':BytesIO(body)},
                                lambda s,h:status.append(s)))
            self.assertEqual(status,['200 OK'])
            return json.loads(result)
        contract=request('GET','/openapi.json')
        self.assertIn('post',contract['paths'][GENERATED_ROUTE])
        for value in (0,123):
            self.assertEqual(request('POST',GENERATED_ROUTE,json.dumps({'count':value}).encode()),{'count':value})
        self.assertEqual(generated_evidence(trace,values,2,digest)['distinct_inputs'],2)
        for invalid in (0,1,3,6):
            with self.assertRaises(ValueError):generated_evidence(trace,values,invalid,digest)
        with self.assertRaises(ValueError):generated_evidence(trace,[0,0],2,digest)
        with self.assertRaises(ValueError):generated_evidence(trace+[('GET','/other')],values,2,digest)

class GeneratedProjectContractTests(unittest.TestCase):
    def test_reviewed_export_binds_native_paths_and_response_schema(self):
        import hashlib
        from unittest.mock import patch
        from deepthort_local.intelligence_api_contract import checked_generated_get
        spec=copy.deepcopy(S)
        options={'endpoint':'get_item','parameters':{'item_id':['one','two']},'port':18080}
        request={'contract':spec,'generate_get':options}
        document=contract(spec)
        document['paths']['/items/{item_id}']['get']['parameters'][0]['schema']['enum']=['one','two']
        result={'spec':{'port':18080,'cases':[{'id':'generated_1','path':'/items/one','status':200,
                    'json_fields':{},'response_fields':spec['endpoints'][0]['response']}]},
                'generated_cases':1,'domain_size':2,'domain_complete':False,
                'contract_sha256':hashlib.sha256(json.dumps(document,sort_keys=True,ensure_ascii=True).encode()).hexdigest(),
                'requests_executed':0,'response_schema_verified':False}
        self.assertEqual(checked_generated_get(spec,result=result,**options),result['spec'])
        bad=copy.deepcopy(result);bad['spec']['cases'][0]['path']='/unreviewed'
        with self.assertRaises(ValueError):checked_generated_get(spec,result=bad,**options)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'spec.json').write_text(json.dumps(request),encoding='utf-8')
            plan,preview=review(root,'spec.json','tests.json')
            self.assertEqual(preview['eligible_paths'],['/items/one','/items/two'])
            with patch('deepthort_local.intelligence_runtime.invoke',return_value=result) as native:
                receipt=execute(root,plan)
            native.assert_called_once_with('--api-get-cases',dict(spec=spec,**options),timeout=30)
            self.assertEqual(json.loads((root/'tests.json').read_text()),result['spec'])
            self.assertEqual(receipt['requests_executed'],0)
