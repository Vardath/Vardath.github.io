import json,tempfile,unittest,zipfile
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from deepthort_local import translation_modern_morphology as g
from deepthort_local import translation_specialist_dialog as d

class MorphologyTests(unittest.TestCase):
    def token(self,text,start,pos='NOUN'):
        return {'text':text,'start':start,'end':start+len(text),'pos':pos,'morph':'','entity':'','dep':'ROOT','head':start,'lemma':text.lower()}
    def evidence(self,source,tokens):
        return {'source_language':'de','source_sha256':sha256(source.encode()).hexdigest(),'model':g.MANIFEST['de']['model'],'manifest_sha256':g.MANIFEST_SHA256,'human_reviewed':False,'tokens':tokens}
    def test_exact_alignment_and_source_binding(self):
        source='Die Tür'
        row=self.evidence(source,[self.token('Die',0,'DET'),self.token('Tür',4)])
        self.assertEqual(g.checked_evidence(row,source,'de'),row)
        self.assertIn('fallible diagnostic',g.review_hint(source,row))
        self.assertEqual(g.review_hint('Das Tor',row),'')
    def test_missing_and_overlapping_source_not_accepted(self):
        source='Die Tür'
        for tokens in ([self.token('Tür',4)],[self.token('Die',0),self.token('Die',0)],[self.token('Die',0)]):
            with self.assertRaises(ValueError):g.checked_evidence(self.evidence(source,tokens),source,'de')
    def test_hint_bounded_and_source_retained(self):
        source=' '.join('Wort'+str(i) for i in range(60))
        tokens=[];i=0
        for w in source.split():
            t=self.token(w,i);t['morph']='X'*80;tokens.append(t);i+=len(w)+1
        hint=g.review_hint(source,self.evidence(source,tokens))
        self.assertLess(len(hint),3400)
        self.assertIn('possibly partial',hint)
    def test_unit_grammar_excludes_surrounding_words(self):
        source='Die Tür. Das Fenster.'
        tokens=[self.token('Die',0,'DET'),self.token('Tür',4),self.token('.',7,'PUNCT'),self.token('Das',9,'DET'),self.token('Fenster',13),self.token('.',20,'PUNCT')]
        row=self.evidence(source,tokens)
        hint=g.review_hint(source,row,span=(0,8))
        self.assertIn('Tür',hint)
        self.assertNotIn('Fenster',hint)
        other=g.review_hint(source,row,span=(9,21))
        self.assertIn('Fenster',other)
        self.assertNotIn('Tür',other)
        self.assertEqual(g.review_hint(source,row,span=(0,0)),'')
        self.assertEqual(g.review_hint('A different source',row,span=(0,8)),'')

    def test_no_pack_does_not_invoke_subprocess(self):
        with tempfile.TemporaryDirectory() as base,patch('deepthort_local.translation_specialist.root_default',return_value=Path(base)),patch('subprocess.run') as run:
            self.assertIsNone(g.evidence_for_app('Die Tür','de'));run.assert_not_called()
    def test_intent_and_receipt(self):
        self.assertEqual(d.intent('Please install the modern morphology pack.'),g.PACK)
        self.assertIsNone(d.intent('What happens if I install the modern morphology pack?'))
        self.assertIsNone(d.intent('install the modern morphology pack?'))
        self.assertEqual(d.checked_receipt(g.PACK,g.install_receipt(False)),g.install_receipt(False))
        row=g.install_receipt(True);row['manifest_sha256']='wrong'
        with self.assertRaises(ValueError):d.checked_receipt(g.PACK,row)
    def test_native_review_prompt_uses_source_grammar(self):
        from deepthort_local import book_translation as b
        class Client:
            def __init__(self,replies):self.replies=iter(replies);self.calls=[]
            def chat(self,tag,prompt,**kwargs):
                self.calls.append((tag,prompt,kwargs));return next(self.replies)
        def answer(draft):return json.dumps({'status':'draft','draft':draft,'note':''})
        source='Die Tür ist geschlossen.'
        tokens=[self.token('Die',0,'DET'),self.token('Tür',4),self.token('ist',8,'AUX'),self.token('geschlossen',12,'VERB'),self.token('.',23,'PUNCT')]
        row=self.evidence(source,tokens)
        raw={'draft':'The door is closed.','pair':'de-en','archive_sha256':'f'*64,'source_language_candidates':['de']}
        client=Client(['{"indices":[]}',answer(raw['draft']),answer(raw['draft'])])
        with patch.object(g,'evidence_for_app',return_value=row) as probe:
            result=b._review_specialist_draft(client,'grammar','English',source,raw,lambda:False)
        probe.assert_called_once_with(source,'de')
        self.assertEqual(result[:2],('draft',raw['draft']))
        self.assertIn('Source morphology de_core_news_sm',result[2])
        self.assertIn('fallible diagnostic',client.calls[0][1])
        self.assertIn('fallible diagnostic',client.calls[-1][1])
    def test_chinese_name_diagnostic_is_bound_to_source(self):
        source='王老师'
        a=self.token('王',0,'PROPN');a.update(entity='PERSON',romanization='wang')
        b=self.token('老师',1);b.update(romanization='')
        row={'source_language':'zh','source_sha256':sha256(source.encode()).hexdigest(),'model':g.MANIFEST['zh']['model'],'manifest_sha256':g.MANIFEST_SHA256,'human_reviewed':False,'tokens':[a,b]}
        hint=g.review_hint(source,row)
        self.assertIn('wang',hint)
        self.assertIn('not definitive readings',hint)
        self.assertIn('retain the actual name',hint)
        self.assertEqual(g.review_hint('张老师',row),'')
        b.pop('romanization')
        self.assertEqual(g.review_hint(source,row),'')
    def test_shared_chinese_script_uses_chinese_specialist_source_identity(self):
        source='李老师正在图书馆。'
        with patch.object(g,'evidence_for_app',return_value={'diagnostic':True}) as probe:
            self.assertEqual(g.evidence_for_specialist(source,{'source_language_candidates':['zh','wuu'],'pair':'zh-de'}),{'diagnostic':True})
            probe.assert_called_once_with(source,'zh')
            probe.reset_mock()
            self.assertEqual(g.evidence_for_specialist(source,{'source_language_candidates':['zh','wuu'],'pair':'multilingual','source_language':'zh'}),{'diagnostic':True})
            probe.assert_called_once_with(source,'zh')
            probe.reset_mock()
            self.assertIsNone(g.evidence_for_specialist(source,{'source_language_candidates':['zh','ja'],'pair':'zh-de'}))
            self.assertIsNone(g.evidence_for_specialist(source,{'source_language_candidates':['zh','wuu'],'pair':'multilingual','source_language':'ja'}))
            probe.assert_not_called()

    def test_han_neural_specialist_requires_exact_receipt_and_script(self):
        source='李老师今天上午在图书馆整理三本历史书。'
        raw={'source_language_candidates':['wuu','zh','yue'],'pair':'hymt3','source_language':'zh','source_sha256':sha256(source.encode()).hexdigest()}
        with patch.object(g,'evidence_for_app',return_value={'diagnostic':True}) as probe:
            self.assertEqual(g.evidence_for_specialist(source,raw),{'diagnostic':True})
            probe.assert_called_once_with(source,'zh')
            probe.reset_mock()
            for changed in ({'source_sha256':'wrong'},{'source_language':'ja'},{'source_language_candidates':['zh','ja','yue']},{'pair':'unknown'}):
                self.assertIsNone(g.evidence_for_specialist(source,dict(raw,**changed)))
            mixed=source+'です'
            self.assertIsNone(g.evidence_for_specialist(mixed,dict(raw,source_sha256=sha256(mixed.encode()).hexdigest())))
            probe.assert_not_called()

    def test_chinese_dependencies_are_pinned_and_opt_in(self):
        text=d.approval_text(g.PACK)
        self.assertIn('Mandarin Chinese',text)
        self.assertIn('pronunciation dependencies',text)
        with patch.object(g,'version',side_effect=lambda name:g.CHINESE_DEPS[name]):
            g.verify_chinese_dependencies()
        with patch.object(g,'version',return_value='0.0.0'):
            with self.assertRaises(ValueError):g.verify_chinese_dependencies()
    def test_romance_packs_explicit_separate_licenses(self):
        for code,license in (('es','GNU GPL 3.0'),('fr','LGPL-LR'),('pt','CC BY-SA 4.0')):
            row=g.MANIFEST[code]
            self.assertEqual(row['license'],license)
            self.assertIn('LICENSE',row['files'])
            self.assertIn('LICENSES_SOURCES',row['files'])
            self.assertTrue(row['url'].startswith('https://github.com/explosion/spacy-models/releases/download/'))
        approval=d.approval_text(g.PACK)
        for phrase in ('GPL-3.0','LGPL-LR','CC BY-SA 4.0','no model weights are bundled'):
            self.assertIn(phrase,approval)
            if phrase!='no model weights are bundled':self.assertIn(phrase,g.install_receipt(False)['license'])

    def test_source_bound_case_probe_avoids_false_name_without_losing_names(self):
        from deepthort_local import book_translation as b
        source='Rangez les livres.'
        first=self.token('Rangez',0,'PROPN')
        first.update(entity='PER',case_probe='initial-root-verb-with-object')
        row={'source_language':'fr','source_sha256':sha256(source.encode()).hexdigest(),
             'model':g.model_name('fr'),'manifest_sha256':g.MANIFEST_SHA256,'human_reviewed':False,
             'tokens':[first,self.token('les',7,'DET'),self.token('livres',11),self.token('.',17,'PUNCT')]}
        self.assertEqual(g.checked_evidence(row,source,'fr'),row)
        self.assertIn('case probe',g.review_hint(source,row))
        self.assertEqual(b._grammar_review_names(source,['Rangez'],'Put the books away.',row),[])
        self.assertEqual(b._grammar_review_names(source,['Rangez'],'Rangez put the books away.',row),['Rangez'])
        first.pop('case_probe')
        self.assertEqual(b._grammar_review_names(source,['Rangez'],'Put the books away.',row),['Rangez'])
        first['case_probe']='unverified'
        with self.assertRaises(ValueError):g.checked_evidence(row,source,'fr')
        self.assertEqual(g.review_hint(source,row),'')
        first['case_probe']='initial-root-verb-with-object'
        first['dep']='nsubj'
        with self.assertRaises(ValueError):g.checked_evidence(row,source,'fr')

    def test_data_only_fixture_and_hash_reject(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);wheel=base/'test.whl';data=b'data only'
            with zipfile.ZipFile(wheel,'w') as z:
                z.writestr('model/model-3.8.0/config.cfg',data)
                z.writestr('model/__init__.py','raise RuntimeError("never import")')
            row={'archive_bytes':wheel.stat().st_size,'archive_sha256':sha256(wheel.read_bytes()).hexdigest(),'prefix':'model/model-3.8.0/','files':{'config.cfg':{'bytes':len(data),'sha256':sha256(data).hexdigest()}}}
            with patch.dict(g.MANIFEST,{'de':row}):
                p=g.extract_verified(wheel,base/'root','de')
                self.assertEqual(list(p.iterdir()),[p/'config.cfg'])
                (p/'config.cfg').write_bytes(b'bad')
                with self.assertRaises(ValueError):g.verify(base/'root','de')
                with wheel.open('ab') as f:f.write(b'x')
                with self.assertRaises(ValueError):g.extract_verified(wheel,base/'invalid','de')


class JapaneseMorphologyTests(unittest.TestCase):
    def test_japanese_source_tags_and_alignment(self):
        from types import SimpleNamespace
        import sys
        source='田中は来ない。'
        raw=[('田中','名詞,固有名詞,人名,姓','田中','タナカ'),('は','助詞,係助詞,*,*','は','ハ'),('来','動詞,自立,*,*','来る','コ'),('ない','助動詞,*,*,*','ない','ナイ'),('。','記号,句点,*,*','。','。')]
        toks=[SimpleNamespace(surface=a,part_of_speech=b,base_form=c,reading=d,infl_type='*',infl_form='*') for a,b,c,d in raw]
        stub=SimpleNamespace(Tokenizer=lambda:SimpleNamespace(tokenize=lambda x:iter(toks)))
        with patch.dict(sys.modules,{'janome':SimpleNamespace(tokenizer=stub),'janome.tokenizer':stub}),patch.object(g,'version',return_value='0.5.0'):
            rows=g.japanese_tokens(source)
            self.assertEqual(rows[0]['entity'],'PERSON')
            self.assertEqual(rows[0]['romanization'],'タナカ')
            self.assertIn('Negative',rows[3]['morph'])
            row={'source_language':'ja','source_sha256':sha256(source.encode()).hexdigest(),'model':g.model_name('ja'),'manifest_sha256':g.MANIFEST_SHA256,'human_reviewed':False,'tokens':rows}
            self.assertEqual(g.checked_evidence(row,source,'ja'),row)
            hint=g.review_hint(source,row)
            self.assertIn('dictionary kana candidates',hint)
            self.assertIn('Negative',hint)
            self.assertEqual(g.review_hint('鈴木は来ない。',row),'')
    def test_japanese_pack_explicit_and_version_pinned(self):
        self.assertIn('Japanese Janome',d.approval_text(g.PACK))
        row=g.install_receipt(False)
        self.assertIn('Apache-2.0',row['license'])
        self.assertEqual(d.checked_receipt(g.PACK,row),row)
        with patch.object(g,'version',return_value='0.4.0'):
            with self.assertRaises(ValueError):g.japanese_tokens('田中')

if __name__=='__main__':unittest.main()
