import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local import owned_webview_search as search
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_generation_schema
SPEC={'query':search.FIXTURE_QUERY,'count':2}
ROWS=[{'title':'Synthetic moon atlas','url':'https://first.example.org/moon','snippet':'Owned fixture atlas.'},
      {'title':'Synthetic library catalogue','url':'https://second.example.org/library','snippet':'Owned catalogue.'}]
def result(spec=SPEC,fixture=True):
    return {'status':'observed','results':ROWS[:spec['count']],'query':spec['query'],'count':spec['count'],
            'provider':'bing','runtime_version':'142.0.1000.1','separate_profile':True,
            'owned_offline_fixture':fixture,'network_search_attempted':not fixture,
            'personal_tabs_used':False,'sources_opened':False,'claims_verified':False}
class SearchProofTests(unittest.TestCase):
    def test_result_verifier_fails_closed(self):
        self.assertEqual(search.verify_result(result(),SPEC,fixture=True),result())
        for change in ({'network_search_attempted':True},{'personal_tabs_used':True},{'query':'changed'},
                       {'results':[dict(ROWS[0],url='https://www.bing.com/ck/a?x=1'),ROWS[1]]},
                       {'results':[ROWS[1],ROWS[0]]},{'status':'needs_user'},{'claims_verified':True}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                search.verify_result(dict(result(),**change),SPEC,fixture=True)
        blocked=dict(result(fixture=False),status='needs_user',results=[])
        self.assertEqual(search.verify_result(blocked,SPEC)['status'],'needs_user')
    def test_model_plans_local_review_without_context_leak(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);private=root/'private-notes.txt';private.write_text('PRIVATE_FILE_BODY')
            request='Search public web in built-in browser for synthetic moon library, two results. Save search.json.'
            row=resolve(request);self.assertEqual(row['id'],'tool.owned_webview_search')
            client=Mock();draft={'spec':SPEC,'output':'search.json'};client.chat.return_value=json.dumps(draft)
            r=prepare_typed(client,'search',row,request,root,[private.name],
                attachment_paths=[private],history=[{'role':'user','content':'PRIVATE_HISTORY'}])
            self.assertEqual(r,draft)
            prompt=client.chat.call_args.args[1]
            self.assertTrue(prompt.startswith('COBBLE_TYPED_PUBLIC_WEBVIEW_SEARCH'))
            for secret in (private.name,'PRIVATE_FILE_BODY','PRIVATE_HISTORY'):self.assertNotIn(secret,prompt)
            self.assertIsNotNone(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertFalse((root/'search.json').exists())
            (root/'spec.json').write_text(json.dumps(r['spec']))
            plan,preview=search.review(root,'spec.json','search.json')
            self.assertIn('exact query',preview['network_consent'])
            receipt=search.execute(root,plan,run=lambda spec:result(spec),fixture=True)
            self.assertEqual(receipt['result_count'],2);self.assertFalse(receipt['network_search_attempted'])
            output=json.loads((root/'search.json').read_text())
            self.assertEqual(output['supplied_results']['results'],ROWS)
            self.assertFalse(output['browser']['claims_verified'])
            with self.assertRaises(ValueError):search.execute(root,plan,run=lambda spec:result(spec),fixture=True)
    def test_only_real_search_report_can_feed_model_reference_retrieval(self):
        from deepthort_local.reference_discovery import candidate_context
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            r={'schema':search.SCHEMA,'query':SPEC['query'],'provider':'bing','status':'observed',
               'supplied_results':{'query':SPEC['query'],'results':ROWS},'browser':result(fixture=False)}
            (root/'candidates.json').write_text(json.dumps(r))
            self.assertEqual([x['url'] for x in candidate_context(root,'candidates.json',[])],[x['url'] for x in ROWS])
            # An existing folder expressed with a noncanonical path is still
            # the same selected root, but the relative input guard remains strict.
            (root/'sub').mkdir()
            self.assertEqual(candidate_context(root/'sub'/'..','candidates.json',[]),candidate_context(root.resolve(),'candidates.json',[]))
            with self.assertRaises(ValueError):candidate_context(root,'sub/../candidates.json',[])
            client=Mock()
            draft={'spec':{'question':'moon library','urls':[x['url'] for x in ROWS]},'output':'evidence.json'}
            client.chat.return_value=json.dumps(draft)
            self.assertEqual(prepare_typed(client,'research',resolve('Collect reference candidates from candidates.json'),
                'Collect reference candidates from candidates.json',root,['candidates.json']),draft)
            draft['spec']['urls'][1]='https://wrong.example.org/'
            client.chat.return_value=json.dumps(draft)
            with self.assertRaises(ValueError):
                prepare_typed(client,'research2',resolve('Collect reference candidates from candidates.json'),
                'Collect reference candidates from candidates.json',root,['candidates.json'])
            r['browser']=result(fixture=True)
            (root/'candidates.json').write_text(json.dumps(r))
            with self.assertRaises(ValueError):candidate_context(root,'candidates.json',[])
    def test_bad_query_and_count_rejected(self):
        for spec in ({'query':'a','count':2},{'query':'a\nb','count':2},{'query':'moon','count':11},{'query':'moon','count':True}):
            with self.assertRaises(ValueError):search.checked(spec)

    def test_installed_probe_rejects_wrong_native_choice_and_fake_live_scope(self):
        import hashlib
        from ci_native_webview_search import verify,EXPECTED
        from deepthort_local.triad_profiles import ALL_PROFILES
        browser=result()
        report={'schema':search.SCHEMA,'status':'observed','query':SPEC['query'],'provider':'bing',
                'supplied_results':{'query':SPEC['query'],'results':ROWS},'browser':browser}
        raw=json.dumps(report,sort_keys=True).encode()
        receipt={'sha256':hashlib.sha256(raw).hexdigest(),'owned_offline_fixture':True,
                 'network_search_attempted':False,'claims_verified':False,'result_count':2}
        call={'answer':json.dumps(EXPECTED),'role':'janus','revision':ALL_PROFILES['janus'][2],
              'pid':1,'generation':{'budget_observed':True}}
        self.assertFalse(verify(EXPECTED,call,receipt,report,raw)['live_provider_verified'])
        with self.assertRaises(ValueError):verify(EXPECTED,dict(call,answer='{}'),receipt,report,raw)
        with self.assertRaises(ValueError):verify(EXPECTED,call,dict(receipt,network_search_attempted=True),report,raw)
