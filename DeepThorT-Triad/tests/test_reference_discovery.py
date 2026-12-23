import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs,urlsplit
from deepthort_local import reference_discovery as d
from deepthort_local.chat_action_router import actions,resolve,prepare_typed
from deepthort_local.public_json import retrieve

SPEC={'queries':[{'provider':'wikipedia','query':'Tengwar mode chart','role':'script chart'},
                 {'provider':'wiktionary','query':'Quenya word','role':'dictionary'}],'count':3}
def response(host,path,*,cancelled):
    assert host in d.PROVIDERS.values()
    q=parse_qs(urlsplit(path).query);assert q['list']==['search'];assert q['srnamespace']==['0']
    title='Tengwar' if host=='en.wikipedia.org' else 'Quenya'
    data={'query':{'search':[{'ns':0,'title':title,'pageid':42,'snippet':'<span>Example</span><script>bad</script>'}]}}
    return data,json.dumps(data).encode()
def discover(s,approved):return d.discover(s,approved=approved,transport=response)
class ReferenceDiscoveryTests(unittest.TestCase):
    def test_metadata_candidates_only(self):
        r=discover(SPEC,True)
        self.assertEqual(r['candidate_count'],2)
        self.assertEqual(r['searches'][0]['results'][0]['url'],'https://en.wikipedia.org/wiki/Tengwar')
        self.assertEqual(r['searches'][1]['results'][0]['snippet'],'Example')
        self.assertFalse(r['translation_verified'])
    def test_consent_host_bounds_and_cancel(self):
        with self.assertRaises(PermissionError):d.discover(SPEC,transport=lambda *a,**k:self.fail('network'))
        with self.assertRaises(TimeoutError):d.discover(SPEC,approved=True,cancelled=lambda:True,transport=lambda *a,**k:self.fail('network'))
        with self.assertRaises(ValueError):d.checked(dict(SPEC,queries=[dict(SPEC['queries'][0],provider='evil.example')]))
        with self.assertRaises(ValueError):d.checked(dict(SPEC,count=100))
        with self.assertRaises(ValueError):retrieve('evil.example','/w/api.php')
    def test_unavailable_not_faked(self):
        def fail(*a,**k):raise OSError('unavailable')
        r=d.discover(SPEC,approved=True,transport=fail)
        self.assertEqual(r['candidate_count'],0);self.assertEqual(r['searches'][0]['status'],'unavailable')
        self.assertEqual(r['searches'][0]['unavailable_reason'],'network_unavailable')
        import socket
        def dns(*a,**k):raise socket.gaierror(-3,'Temporary failure')
        r=d.discover(SPEC,approved=True,transport=dns)
        self.assertEqual(r['searches'][0]['unavailable_reason'],'dns_unavailable')
    def test_unavailable_search_receipt_distinguishes_transport_failure(self):
        import socket
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'spec.json').write_text(json.dumps(SPEC))
            plan,_=d.review(root,'spec.json','candidates.json')
            def no_dns(*a,**k):raise socket.gaierror(-3,'DNS error')
            def run(s,approved):return d.discover(s,approved=approved,transport=no_dns)
            receipt=d.execute(root,plan,run=run)
            self.assertEqual(receipt['successful_queries'],0)
            self.assertEqual(receipt['unavailable_queries'],2)
            self.assertEqual(receipt['search_status'],'unavailable')
            self.assertEqual(receipt['unavailable_reasons'],['dns_unavailable'])
            self.assertEqual(receipt['candidate_count'],0)
            self.assertFalse(receipt['claims_verified'])

    def test_publish_and_read_only_exact_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'spec.json').write_text(json.dumps(SPEC))
            plan,_=d.review(root,'spec.json','candidates.json')
            self.assertEqual(d.execute(root,plan,run=discover)['candidate_count'],2)
            self.assertEqual(len(d.candidate_context(root,'candidates.json',[])),2)
            with self.assertRaises(ValueError):d.execute(root,plan,run=discover)
            report=json.loads((root/'candidates.json').read_text())
            report['searches'][0]['results'][0]['url']='https://example.org/wrong'
            (root/'candidates.json').write_text(json.dumps(report))
            with self.assertRaises(ValueError):d.candidate_context(root,'candidates.json',[])
    def test_router_does_not_invent_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'candidates.json').write_text(json.dumps(discover(SPEC,True)))
            row=actions()['tool.multi_source_research'];client=Mock()
            good={'spec':{'question':'Tengwar Quenya','urls':['https://en.wikipedia.org/wiki/Tengwar','https://en.wiktionary.org/wiki/Quenya']},'output':'evidence.json'}
            client.chat.return_value=json.dumps(good)
            self.assertEqual(prepare_typed(client,'session',row,'Collect reference candidates from candidates.json',root,['candidates.json']),good)
            good['spec']['urls'][1]='https://example.org/unknown'
            client.chat.return_value=json.dumps(good)
            with self.assertRaises(ValueError):prepare_typed(client,'session',row,'Collect reference candidates from candidates.json',root,['candidates.json'])

    def test_candidate_to_retrieved_source_and_quote_bound_decoder(self):
        from deepthort_local.multi_source_research import collect
        from deepthort_local.symbol_reference import decode
        from deepthort_local.webpage_retrieval import extract
        from tests.test_symbol_reference import SymbolTests
        fixture=SymbolTests();fixture.setUp()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();r=discover(SPEC,True)
            (root/'candidates.json').write_text(json.dumps(r))
            urls=[row['url'] for row in d.candidate_context(root,'candidates.json',[])]
            calls=[]
            def fetch(url,*,approved,cancelled):
                self.assertTrue(approved);calls.append(url)
                body=fixture.sheet if url==urls[0] else fixture.dictionary
                return extract(url,body.encode(),'text/plain','utf-8')
            evidence=collect({'question':'Testgame Testlang symbol dictionary','urls':urls},approved=True,retrieve=fetch)
            answer=decode(fixture.spec,json.dumps(evidence).encode())
            self.assertEqual(calls,urls)
            self.assertEqual(answer['provisional_transliteration'],'tor ? ? ? ?')
            self.assertFalse(answer['translation_verified'])
    def test_model_reference_planning_is_typed_and_scoped(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            private=root/'private-secret.txt';private.write_text('UNRELATED_PRIVATE_BODY')
            client=Mock()
            draft={'spec':SPEC,'output':'candidates.json'}
            client.chat.return_value=json.dumps(draft)
            result=prepare_typed(client,'reference',actions()['tool.reference_discovery'],
                'Find public Tengwar script chart and Quenya dictionary. Save candidates.json.',
                root,['private-secret.txt'],history=[{'role':'user','content':'OTHER_PRIVATE_CONTEXT'}],
                attachment_paths=[private])
            self.assertEqual(result,draft)
            args=client.chat.call_args
            prompt=args.args[1]
            self.assertTrue(prompt.startswith('COBBLE_TYPED_REFERENCE_DISCOVERY\n'))
            self.assertEqual(args.kwargs['max_tokens'],640)
            for text in ('private-secret.txt','UNRELATED_PRIVATE_BODY','OTHER_PRIVATE_CONTEXT'):
                self.assertNotIn(text,prompt)
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            spec=schema['anyOf'][0]['properties']['spec']['properties']
            self.assertEqual(set(spec['queries']['items']['properties']['provider']['enum']),set(d.PROVIDERS))
            self.assertEqual(set(spec['queries']['items']['properties']['role']['enum']),set(d.ROLES))
            self.assertFalse((root/'candidates.json').exists())
            invalid={'spec':dict(SPEC,queries=[dict(SPEC['queries'][0],provider='unknown')]),'output':'candidates.json'}
            client.chat.return_value=json.dumps(invalid)
            with self.assertRaises(ValueError):
                prepare_typed(client,'reference2',actions()['tool.reference_discovery'],'Find script chart.',root)
    def test_explicit_requested_reference_types_retry_before_approval(self):
        self.assertEqual(d.requested_roles('Find a Tengwar script chart and Quenya dictionary.'),('script chart','dictionary'))
        self.assertEqual(d.requested_roles('Find a rune chart, no dictionary.'),('script chart',))
        self.assertEqual(d.requested_roles('Find public reference sources.'),())
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            client=Mock()
            req='Find public Tengwar script chart and Quenya dictionary. Save candidates.json.'
            good={'spec':SPEC,'output':'candidates.json'}
            missing={'missing':'public reference topic'}
            client.chat.side_effect=[json.dumps(missing),json.dumps(good)]
            result=prepare_typed(client,'ref',actions()['tool.reference_discovery'],req,root)
            self.assertEqual(result,good)
            self.assertEqual(client.chat.call_count,2)
            self.assertIn('Previous plan rejected',client.chat.call_args.args[1])
            single={'spec':dict(SPEC,queries=[SPEC['queries'][0]]),'output':'candidates.json'}
            client.chat.side_effect=[json.dumps(single),json.dumps(single)]
            with self.assertRaises(ValueError):prepare_typed(client,'ref2',actions()['tool.reference_discovery'],req,root)
            self.assertFalse((root/'candidates.json').exists())
            client.chat.side_effect=[json.dumps(missing),json.dumps(missing)]
            self.assertEqual(prepare_typed(client,'ref3',actions()['tool.reference_discovery'],req,root),missing)

    def test_discovery_action_registered(self):
        self.assertEqual(resolve('find script chart')['id'],'tool.reference_discovery')
