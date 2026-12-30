import bz2,hashlib,importlib.util,json,sqlite3,unittest
from pathlib import Path
from contextlib import closing
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_dbnary as d
from deepthort_local import translation_reference_classical as c

NAME='dbnary-ga-20260601'
PREFIX='''@prefix x: <https://example.invalid/> .
@prefix ontolex: <http://www.w3.org/ns/lemon/ontolex#> .
@prefix dbnary: <http://kaiko.getalp.org/dbnary#> .
@prefix lexvo: <http://lexvo.org/id/iso639-3/> .
@prefix lexinfo: <http://www.lexinfo.net/ontology/2.0/lexinfo#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix lime: <http://www.w3.org/ns/lemon/lime#> .
'''
CORE=PREFIX+'''
x:entry a ontolex:Word, ontolex:LexicalEntry ;
 rdfs:label "cat"@ga ; lime:language "ga" ; ontolex:canonicalForm x:form ;
 ontolex:sense x:sense .
x:form a ontolex:Form ; ontolex:writtenRep "cat"@ga ; ontolex:phoneticRep "/kat/"@ga .
x:sense a ontolex:LexicalSense ; skos:definition _:same .
_:same rdf:value "ainmhí"@ga .
x:tr a dbnary:Translation ; dbnary:isTranslationOf x:entry ;
 dbnary:targetLanguage lexvo:eng ; dbnary:writtenForm "cat"@en .
x:tr2 a dbnary:Translation ; dbnary:isTranslationOf x:entry ;
 dbnary:targetLanguage lexvo:swh ; dbnary:writtenForm "paka"@sw .
x:page a dbnary:Page ; dbnary:describes x:entry ; dbnary:synonym x:related .
'''
MORPH=PREFIX+'''
x:entry ontolex:otherForm x:plural .
x:plural a ontolex:Form ; ontolex:writtenRep "cait"@ga ; lexinfo:number lexinfo:plural .
_:same rdf:value "unrelated"@ga .
'''
@unittest.skipUnless(importlib.util.find_spec('pyoxigraph'),'Pinned native RDF runtime is tested in installed environment')
class DBnaryTests(unittest.TestCase):
    def setUp(self):
        d.verify_runtime()
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.base=self.root/'classical-lexica'/NAME;self.base.mkdir(parents=True)
        self.spec={'revision':d.DATE,'language':'ga','format':'dbnary-ontolex','license':d.LICENSE,'citation':d.CITATION,'files':{}}
        for kind,raw in [('ontolex',CORE),('morphology',MORPH)]:
            name='ga_dbnary_'+kind+'_20260601.ttl.bz2'
            b=bz2.compress(raw.encode());(self.base/name).write_bytes(b)
            self.spec['files'][name]={'url':d.source_url('ga',name),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
        p=patch.object(c,'sources',return_value={NAME:self.spec});p.start();self.addCleanup(p.stop)
    def test_unsegmented_east_asian_lookup_candidates(self):
        terms=d._candidate_terms('ja','猫が水を飲む。')
        self.assertIn('猫',terms)
        self.assertIn('水',terms)
        self.assertIn('飲む',terms)
        self.assertLessEqual(len(terms),24)
        self.assertNotIn('。',terms)
    def test_long_unit_retains_head_and_tail_single_word_candidates(self):
        terms=d._candidate_terms('en','First second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth. Final warning.')
        self.assertIn('First',terms)
        self.assertIn('warning',terms)
        self.assertIn('Final warning',terms)
        self.assertLessEqual(len(terms),24)
    def test_resume_storage_does_not_budget_existing_downloads_twice(self):
        spec={'files':{'sample.bz2':{'bytes':100}},'index_bytes_estimate':600}
        with TemporaryDirectory() as folder:
            path=Path(folder)
            self.assertEqual(d.remaining_storage(spec,path),700)
            (path/'sample.bz2').write_bytes(bytes(100))
            (path/'reference.sqlite.part').write_bytes(bytes(250))
            self.assertEqual(d.remaining_storage(spec,path),350)
    def test_full_index_and_evidence(self):
        result=c.build(NAME,self.root,0)
        self.assertEqual(set(result['source_audit']['files']),set(self.spec['files']))
        self.assertTrue(c.ready(self.root))
        row=d.lookup('ga','cat',self.root)[0]
        self.assertIn('ainmhí',str(row['senses']))
        self.assertNotIn('unrelated',str(row['senses']))
        self.assertEqual(d.lookup('ga','cait',self.root,category='forms')[0]['entry'],row['entry'])
        self.assertIn('cait',d.hint('ga','cait',self.root,category='forms',max_chars=1400))
        self.assertIn('/kat/',d.hint('ga','cat',self.root,category='sounds'))
        self.assertIn('related',d.hint('ga','cat',self.root,category='synonyms'))
        self.assertIn('paka',d.translation_hint('ga','sw','cat',self.root))
        self.assertIn('cat',d.translation_hint('ga','en','cat',self.root))
        self.assertFalse(d.translation_hint('en','ga','cat',self.root))
        self.assertFalse(d.lookup('en','cat',self.root))
        self.assertFalse(d.lookup('ga','unknown',self.root))
        self.assertEqual(c.verify(NAME,self.root),result)
    def test_native_translation_prompt_uses_explicit_directional_evidence(self):
        from deepthort_local import book_translation as b, translation_reference_db as refs
        c.build(NAME,self.root,0)
        with patch.object(refs,'ROOT',self.root):
            hint=b._lexical_review_hint('cat',{'source_language':'ga'},target='Swahili')
        self.assertIn('Local DBnary explicit directional alternatives',hint)
        self.assertIn('paka',hint)
        self.assertIn('https://example.invalid/tr2',hint)
    def test_malformed_and_changed_source_do_not_verify(self):
        c.build(NAME,self.root,0)
        path=self.base/next(iter(self.spec['files']))
        path.write_bytes(path.read_bytes()+b'bad')
        with self.assertRaises(ValueError):c.verify(NAME,self.root)
        with self.assertRaises(ValueError):d.source_url('ga','../arbitrary')
    def test_manifest_source_statement_count_is_enforced(self):
        self.spec['expected_source_audit']={}
        with self.assertRaisesRegex(ValueError,'statement audit'):c.build(NAME,self.root,0)
        self.assertFalse((self.base/'reference.sqlite').exists())
    def test_interruption_preserves_completed_source_and_resumes(self):
        original=d._parse
        def interrupted(path,*args):
            for batch in original(path,*args):
                yield batch
                if '_ontolex_' in path.name:raise InterruptedError('test interruption')
        with patch.object(d,'_parse',side_effect=interrupted):
            with self.assertRaises(InterruptedError):c.build(NAME,self.root,0)
        partial=self.base/'reference.sqlite.part'
        with closing(sqlite3.connect(partial)) as db:
            self.assertEqual(db.execute('SELECT file FROM file_audit').fetchall(),[('ga_dbnary_morphology_20260601.ttl.bz2',)])
            self.assertEqual(db.execute('SELECT name FROM source_file').fetchall(),[('ga_dbnary_morphology_20260601.ttl.bz2',)])
        repaired=c.build(NAME,self.root,0)
        self.assertEqual(len(repaired['source_audit']['files']),2)
        self.assertTrue(c.ready(self.root))
        self.assertIn('cait',d.hint('ga','cait',self.root,category='forms',max_chars=1400))
    def test_invalid_language_tag_retains_ambiguity_and_original_source(self):
        path=self.base/'ga_dbnary_etymology_20260601.ttl.bz2'
        raw=PREFIX+'x:compound a x:EtymologyEntry;\n rdfs:label "Paraná"@pt-BR , "Paraná"@pt, es;\n dbnary:describes x:entry .\n'
        raw=bz2.compress(raw.encode());path.write_bytes(raw)
        with self.assertRaises(SyntaxError):list(d._parse(path,allow_invalid_iri=True))
        result=[d._property(o,path.name) for batch in d._parse(path,True,True) for _s,p,o in batch if p.value==d.LABEL]
        self.assertEqual(result[0][:3],['literal','Paraná','pt-br'])
        self.assertEqual(result[1][:3],['literal','Paraná','pt, es'])
        self.assertEqual(path.read_bytes(),raw)
    def test_etymological_graph_keeps_source_direction_and_historical_labels(self):
        path=self.base/'ga_dbnary_etymology_20260601.ttl.bz2'
        raw=PREFIX+"""@prefix etym: <http://example.invalid/etymology#> .
x:history a etym:EtymologyEntry ; dbnary:describes x:entry ; etym:etymologicallyRelatedTo x:older .
x:older rdfs:label "catt"@sga ; etym:etymologicallyRelatedTo x:oldest .
x:oldest rdfs:label "kattus"@la .
"""
        raw=bz2.compress(raw.encode());path.write_bytes(raw)
        self.spec['files'][path.name]={'url':d.source_url('ga',path.name),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}
        c.build(NAME,self.root,0)
        rows=d.lookup('ga','cat',self.root,category='etymology_text')
        edges=rows[0]['relations']
        self.assertEqual(edges[0][1]['from'],'https://example.invalid/history')
        self.assertEqual(edges[0][1]['labels'][0][1],'catt')
        self.assertEqual(edges[1][1]['labels'][0][1],'kattus')
    def test_strict_parser_and_publisher_iri_exception(self):
        path=self.base/'ga_dbnary_etymology_20260601.ttl.bz2'
        path.write_bytes(bz2.compress((PREFIX+'<https://example.invalid/\ue074> rdf:value "kept" .').encode()))
        with self.assertRaises(SyntaxError):list(d._parse(path))
        rows=[t for batch in d._parse(path,allow_invalid_iri=True) for t in batch]
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0][2].value,'kept')

class DBnaryManifestTests(unittest.TestCase):
    def test_manifest_scope(self):
        sources={k:v for k,v in c.sources().items() if v['format']=='dbnary-ontolex'}
        # The release inventory includes each advertised publisher file,
        # regardless of whether that edition supplied nonempty data.
        self.assertEqual(set(sources),{'dbnary-'+ed+'-'+d.DATE for ed in d.CODES})
        for name,spec in sources.items():
            self.assertEqual(len(spec['files']),8)
            self.assertEqual(set(spec['files']),set(spec['expected_source_audit']))
            self.assertTrue(set(spec.get('invalid_iri_files',[]))<=set(spec['files']))
            self.assertTrue(set(spec.get('repair_compound_tag_files',[]))<=set(spec.get('invalid_iri_files',[])))
            self.assertEqual(set(spec.get('publisher_validation_defects',{})),set(spec.get('invalid_iri_files',[])))
            for f,meta in spec['files'].items():
                self.assertEqual(meta['url'],d.source_url(spec['language'],f))
                self.assertRegex(meta['sha256'],r'^[a-f0-9]{64}$')
