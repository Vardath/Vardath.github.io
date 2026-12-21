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
    def test_discovery_action_registered(self):
        self.assertEqual(resolve('find script chart')['id'],'tool.reference_discovery')
