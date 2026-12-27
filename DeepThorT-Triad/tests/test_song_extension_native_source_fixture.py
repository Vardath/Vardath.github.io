"""Real product PCM and MIDI audit on a basic synthetic exercise fixture.

No AI model claims: approved records below are explicitly test fixtures.
"""
import tempfile,unittest
from pathlib import Path
from deepthort_local import long_music as composer
from deepthort_local.music_structure_audit import build_audit
from deepthort_local.verified_music.semantic_source import verify_original
from deepthort_local.verified_music.source_binding import canonical,digest,hash_file
from deepthort_local.verified_music.extension_request import Source

class NativeSourceFixture(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.state=Path(t.name)
        self.request=dict(id=1,project='synthetic',chat_id='fixture',prompt='Compose a two second basic interval exercise song.',mode='chat')
        self.scope={'id':1,'project':'synthetic','chat_id':'fixture','seconds':2,'prompt_sha256':digest(self.request['prompt'].encode())}
        self.root=self.state/'long-music'/('request-1-'+digest(canonical(self.scope).encode())[:20]);self.root.mkdir(parents=True)
        self.put(self.root/'scope.json',self.scope);self.grid=composer.grid(2,120)
        self.plan={'title':'Exercise fixture','theme':'Basic interval exercise','parts':[{'name':'Test tone','program':0,'voice':{'timbre':'sine','gain_db':-6,'pan':0}}],
                   'sections':[{'name':'Exercise','development':'four isolated steps','segments':1}]}
        self.save_approval('Music tempo selection',{'bpm':120});self.save_approval('Music song structure',self.plan)
        row=self.grid[0];score={'parts':[{'name':'Test tone','A':['C4','C#4','D4','D#4'],'B':['D4','C4','D#4','C#4'],'C':['C4','D4','C#4','D#4'],'velocity':80,'rhythm':'held'}],'progression':'A'}
        self.save_approval('Music phrase 1 composition',score)
        raw,spec,sha=composer.score_from_cells(score,self.plan,120,row)
        receipt=composer.render_phrase(self.root,row,raw,spec,sha,cancelled=lambda:False,stage=lambda _:None,bpm=120)
        self.report,self.complete=composer.assemble(self.root,self.grid,[receipt],1,2,cancelled=lambda:False,stage=lambda _:None)
        self.put(self.complete/'music-structure-audit.json',build_audit(self.root,self.plan,self.grid,[receipt]))
        self.source=Source(1,'synthetic','fixture','Exercise fixture','cobble-original',2,hash_file(self.root/'scope.json'),hash_file(self.complete/'receipt.json'))
    def put(self,p,x):p.write_bytes(canonical(x).encode('utf8'))
    def save_approval(self,name,candidate):
        self.put(self.root/(name+'.json'),{'identity':{'scope':self.scope,'name':name,'prompt_sha256':'b'*64},'candidate':candidate,'candidate_sha256':digest(canonical(candidate).encode()),'review':{'accepted':True,'fixture':True}})
    def verify(self):return verify_original(self.root,self.scope,self.source,composer=composer,audit_builder=build_audit)
    def test_actual_product_verifier(self):
        before={p:hash_file(p) for p in self.root.rglob('*') if p.is_file()}
        evidence,plan,rows,receipts=self.verify()
        self.assertTrue(evidence['semantic_musical_audit_verified']);self.assertFalse(evidence['aesthetic_or_listening_quality_verified'])
        self.assertEqual(plan,self.plan);self.assertEqual(rows,self.grid);self.assertEqual(len(receipts),1)
        self.assertEqual(before,{p:hash_file(p) for p in before})
    def test_instrument_change_is_rejected(self):
        self.plan['parts'][0]['program']=1;self.save_approval('Music song structure',self.plan)
        with self.assertRaises(ValueError):self.verify()
    def test_complete_extension_fixture_and_no_regeneration(self):
        from deepthort_local.verified_music.extension_production import run_extension
        evidence,*_=self.verify();new=dict(id=2,project='synthetic',chat_id='fixture',prompt='Extend my original song to 3 seconds. Export WAV and MIDI.')
        calls=[]
        def author(name,identity,attempt,prompt,budget):
            calls.append(name)
            if name=='Music extension structure':return {'sections':[{'name':'Answer','development':'contrasting descending intervals','weight':1}]}
            return {'parts':[{'name':'Test tone','A':['G4','E4','D4','C4'],'B':['D4','G4','E4','C4'],'C':['E4','G4','C4','D4'],'velocity':72,'rhythm':'eighths'}],'progression':'A'}
        def review(p,name):return {'accepted':True,'fixture':True}
        before={p:hash_file(p) for p in self.root.rglob('*') if p.is_file()}
        r,d=run_extension(self.state,new,self.source,self.request,evidence,3,author=author,review=review,cancelled=lambda:False,stage=lambda _:None)
        self.assertEqual(len(calls),2);self.assertTrue(r['original_preserved']);self.assertEqual(r['new_phrase_count'],1)
        self.assertEqual(composer.inspect_wave(d/'mix.wav',3*composer.RATE)['frames'],3*composer.RATE)
        self.assertTrue((d/'song.mid').is_file());self.assertEqual(before,{p:hash_file(p) for p in before})
        def forbidden(*args):raise AssertionError('Completed stage regenerated')
        again,dd=run_extension(self.state,new,self.source,self.request,evidence,3,author=forbidden,review=forbidden,cancelled=lambda:False,stage=lambda _:None)
        self.assertEqual((r,d),(again,dd))
    def test_repeated_native_cells_use_original_variation_tools_and_review(self):
        import json
        from deepthort_local.verified_music.extension_production import run_extension
        evidence,*_=self.verify()
        new=dict(id=2,project='synthetic',chat_id='fixture',prompt='Extend my original song to 5 seconds. Export WAV and MIDI.')
        calls=[];approved_scores=[]
        def author(name,identity,attempt,prompt,budget):
            calls.append(name)
            if name=='Music extension structure':
                return {'sections':[{'name':'Answer','development':'contrasting interval development','weight':1}]}
            if name.endswith('selection'):
                self.assertEqual(budget,128)
                options=json.loads(prompt.split('CHOICES: ',1)[1].split('\nSECTION DEVELOPMENT:',1)[0])
                self.assertGreaterEqual(len(options),1)
                self.assertEqual(len({x['id'] for x in options}),len(options))
                # Verify the actual native grammar dispatcher on this exact
                # production prompt, not merely the fixture's JSON parsing.
                from deepthort_local.chat_action_router import typed_generation_schema,typed_model_json
                schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
                self.assertEqual(schema,{'type':'object','properties':{'choice':{'enum':[x['id'] for x in options]}},'required':['choice'],'additionalProperties':False})
                for ordinary in (prompt.replace('\nSECTION DEVELOPMENT: contrasting interval development',''),prompt+'\nRejected: try another.'):
                    self.assertEqual(json.loads(typed_generation_schema([{'role':'user','content':ordinary}])),schema)
                with self.assertRaises(ValueError):typed_model_json(json.dumps({'choice':options[-1]['id']})+'\nAn explanation')
                return typed_model_json(json.dumps({'choice':options[-1]['id']}))
            return {'parts':[{'name':'Test tone','A':['C4']*4,'B':['C4']*4,'C':['C4']*4,'velocity':72,'rhythm':'held'}],'progression':'AB'}
        def review(p,name):
            if 'actual_new_score' in p:
                self.assertIn('compositional_development',p)
                approved_scores.append(p['actual_new_score'])
            return {'accepted':True,'fixture':True}
        before={p:hash_file(p) for p in self.root.rglob('*') if p.is_file()}
        r,d=run_extension(self.state,new,self.source,self.request,evidence,5,author=author,review=review,cancelled=lambda:False,stage=lambda _:None)
        self.assertEqual(calls,['Music extension structure','Music extension phrase 2','Music extension phrase 2','Music extension phrase 2 selection'])
        self.assertEqual(r['new_approvals'],['Music extension phrase 2 selection'])
        raw=(d.parent/'phrase-0002'/'section.mid').read_bytes()
        self.assertEqual(approved_scores,[composer.arrangement.inspect(raw)])
        self.assertEqual(composer.inspect_wave(d/'mix.wav',5*composer.RATE)['frames'],5*composer.RATE)
        self.assertEqual(before,{p:hash_file(p) for p in before})
        def forbidden(*args):raise AssertionError('Approved choice regenerated')
        again,dd=run_extension(self.state,new,self.source,self.request,evidence,5,author=forbidden,review=forbidden,cancelled=lambda:False,stage=lambda _:None)
        self.assertEqual((r,d),(again,dd))
        # A changed stored selection must fail verification, never regenerate.
        selected=d.parent/'Music extension phrase 2 selection.json'
        data=json.loads(selected.read_text('utf8'));data['candidate']={'choice':'999'}
        selected.write_text(canonical(data),'utf8')
        with self.assertRaisesRegex(ValueError,'approval differs'):
            run_extension(self.state,new,self.source,self.request,evidence,5,author=forbidden,review=forbidden,cancelled=lambda:False,stage=lambda _:None)

    def test_variation_cannot_render_without_model_selection_and_independent_review(self):
        from deepthort_local.verified_music.extension_production import run_extension
        evidence,*_=self.verify()
        new=dict(id=2,project='synthetic',chat_id='fixture',prompt='Extend my original song to 5 seconds. Export WAV.')
        def author(name,identity,attempt,prompt,budget):
            if name=='Music extension structure':return {'sections':[{'name':'Answer','development':'development','weight':1}]}
            if name.endswith('selection'):return {'choice':'999'}
            return {'parts':[{'name':'Test tone','A':['C4']*4,'B':['C4']*4,'C':['C4']*4,'velocity':80,'rhythm':'held'}],'progression':'AB'}
        def review(p,name):
            self.assertEqual(name,'Music extension structure')
            return {'accepted':True,'fixture':True}
        with self.assertRaisesRegex(ValueError,'Choose an offered verified musical variation'):
            run_extension(self.state,new,self.source,self.request,evidence,5,author=author,review=review,cancelled=lambda:False,stage=lambda _:None)
        base=next((self.state/'long-music-extensions').glob('request-*'))
        self.assertFalse((base/'phrase-0002').exists())
        self.assertFalse((base/'complete').exists())
        def choose(name,*args):
            if name.endswith('selection'):return {'choice':'1'}
            return author(name,*args)
        def reject(p,name):
            return {'accepted':False,'reason':'Independent review rejects this development'}
        with self.assertRaisesRegex(ValueError,'Independent review rejects'):
            run_extension(self.state,new,self.source,self.request,evidence,5,author=choose,review=reject,cancelled=lambda:False,stage=lambda _:None)
        self.assertFalse((base/'Music extension phrase 2 selection.json').exists())
        self.assertFalse((base/'phrase-0002').exists())

    def test_missing_phrase_approval(self):
        (self.root/'Music phrase 1 composition.json').unlink()
        with self.assertRaises(ValueError):self.verify()
    def test_audit_change_is_rejected(self):
        self.put(self.complete/'music-structure-audit.json',{'wrong':True})
        with self.assertRaises(ValueError):self.verify()

if __name__=='__main__':unittest.main()
