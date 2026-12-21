import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from PIL import Image
from deepthort_local import symbol_reference as m
from deepthort_local.multi_source_research import assemble
from deepthort_local.chat_action_router import actions,prepare_typed,resolve

def page(url,body):
    raw=body.encode()
    return {'schema':'janus-webpage-evidence-v1','url':url,'reference_only':True,
        'content_verified_as_factual':False,'script_executed':False,'links_followed':False,'mime':'text/plain',
        'title':'synthetic reference','text':body,'response_sha256':hashlib.sha256(raw).hexdigest(),
        'response_bytes':len(raw),'discovered_links':[],'text_sha256':hashlib.sha256(raw).hexdigest()}
def q(line,quote):return {'line':line,'start':0,'quote':quote}
class SymbolTests(unittest.TestCase):
    def setUp(self):
        urls=['https://example.org/script','https://example.net/dict']
        self.sheet='Testgame First Standard Rune Plain Testlang\n△ = tor\n□ = nel\n□ = nar'
        self.dictionary='Testlang dictionary\ntor = tree\nnel = water\nnar = fire'
        evidence=assemble({'urls':urls,'question':'Testgame Testlang symbol dictionary'},[page(urls[0],self.sheet),page(urls[1],self.dictionary)])
        self.raw=json.dumps(evidence).encode()
        self.spec={'research':'research.json','image':None,'identity':dict(zip(
            ['work','edition','variant','script','mode','language'],self.sheet.splitlines()[0].split())),
            'references':[{'source_id':'S1','kind':'sheet','identity_quotes':[q(1,self.sheet.splitlines()[0])]},
                          {'source_id':'S2','kind':'dictionary','identity_quotes':[q(1,'Testlang dictionary')]}],
            'observations':[{'candidates':x,'box':None} for x in [['△'],['□'],['△','◇'],[],['?']]],
            'mappings':[{'glyph':g,'token':t,'source_id':'S1','quote':q(i,ln)} for i,ln in enumerate(self.sheet.splitlines()[1:],2) for g,t in [ln.split(' = ')]],
            'dictionary':[{'token':g,'gloss':t,'source_id':'S2','quote':q(i,ln)} for i,ln in enumerate(self.dictionary.splitlines()[1:],2) for g,t in [ln.split(' = ')]]}
    def test_unknown_conflict_and_gloss_preserved(self):
        r=m.decode(self.spec,self.raw)
        self.assertEqual(r['provisional_transliteration'],'tor ? ? ? ?')
        self.assertEqual((r['ambiguities'],r['unresolved']),(2,2))
        token=r['signs'][0]['alternatives'][0]['tokens'][0]
        self.assertEqual(token['dictionary_glosses'][0]['gloss'],'tree')
        self.assertFalse(r['translation_verified'])
        self.assertFalse(r['observations_verified'])
    def test_wrong_edition_and_fabrication(self):
        self.spec['identity']['edition']='Second'
        with self.assertRaises(ValueError):m.decode(self.spec,self.raw)
        self.spec['identity']['edition']='First'
        self.spec['mappings'][0]['token']='invented'
        with self.assertRaises(ValueError):m.decode(self.spec,self.raw)
    def test_reference_token_case_is_not_silently_folded(self):
        self.spec['mappings'][0]['token']='TOR'
        with self.assertRaises(ValueError):m.decode(self.spec,self.raw)
    def test_wrong_dictionary_language(self):
        self.spec['references'][1]['identity_quotes']=[q(2,'tor = tree')]
        with self.assertRaises(ValueError):m.decode(self.spec,self.raw)
    def test_review_image_bounds_source_unchanged(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with Image.new('RGBA',(32,32),'white') as image:
                image.save(root/'photo.png')
            self.spec['image']='photo.png'
            for row in self.spec['observations']:row['box']=[1,1,4,4]
            (root/'research.json').write_bytes(self.raw)
            (root/'spec.json').write_text(json.dumps(self.spec))
            plan,_=m.review(root,'spec.json','output.json')
            receipt=m.execute(root,plan)
            self.assertEqual(receipt['status'],'script_reference_candidates_recorded')
            data=json.loads((root/'output.json').read_text())
            self.assertEqual(data['image_sha256'],hashlib.sha256((root/'photo.png').read_bytes()).hexdigest())
            self.assertEqual((root/'research.json').read_bytes(),self.raw)
            self.spec['observations'][0]['box']=[31,31,4,4]
            (root/'spec.json').write_text(json.dumps(self.spec))
            with self.assertRaises(ValueError):m.review(root,'spec.json','invalid.json')
    def test_observation_report_binds_photo_and_passes_actual_candidates(self):
        from deepthort_local.gemma_inscription import SCHEMA
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with Image.new('RGB',(32,32),'white') as image:image.save(root/'photo.png')
            raw=(root/'photo.png').read_bytes()
            record={'schema':SCHEMA,'image_sha256':hashlib.sha256(raw).hexdigest(),'image_dimensions':[32,32],
                    'observations':[{'candidates':['△'],'box':[1,1,4,4]}],'observations_verified':False,'translation_verified':False}
            (root/'observed.json').write_text(json.dumps(record))
            (root/'research.json').write_bytes(self.raw)
            self.spec.update(image='photo.png',observation_report='observed.json',observations=[])
            (root/'spec.json').write_text(json.dumps(self.spec))
            plan,_=m.review(root,'spec.json','output.json')
            m.execute(root,plan)
            answer=json.loads((root/'output.json').read_text())
            self.assertEqual(answer['provisional_transliteration'],'tor')
            self.assertEqual(answer['observation_report_sha256'],hashlib.sha256((root/'observed.json').read_bytes()).hexdigest())
            self.assertFalse(answer['observations_verified'])
            row=actions()['tool.symbol_reference']
            model=Mock();model.chat.return_value=json.dumps({'spec':self.spec,'output':'new.json'})
            inp='Decode game symbols using research.json and observed.json and photo.png'
            got=prepare_typed(model,'fixture',row,inp,root,['research.json','observed.json','photo.png'])
            self.assertEqual(got['spec'],self.spec)
            record['image_sha256']='0'*64
            (root/'observed.json').write_text(json.dumps(record))
            with self.assertRaises(ValueError):m.review(root,'spec.json','invalid.json')
    def test_chat_source_excerpts_and_model_preparation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();(root/'research.json').write_bytes(self.raw)
            row=actions()['tool.symbol_reference'];self.assertEqual(resolve('Decode game symbols')['id'],row['id'])
            model=Mock();model.chat.return_value=json.dumps({'spec':self.spec,'output':'out.json'})
            got=prepare_typed(model,'fixture',row,'Decode game symbols using research.json',root,['research.json'])
            self.assertEqual(got['spec'],self.spec)
            self.assertIn('△ = tor',model.chat.call_args.args[1])
            self.assertIn('missing',prepare_typed(model,'fixture',row,'Decode game symbols',root,['research.json']))
if __name__=='__main__':unittest.main()
