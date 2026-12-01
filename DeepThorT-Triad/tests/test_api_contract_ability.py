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
