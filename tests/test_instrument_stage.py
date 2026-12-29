import copy,hashlib,io,json,tempfile,unittest,wave,zipfile
from pathlib import Path
from unittest.mock import Mock
from ci_native_audio_tools import score_bytes
from tests.test_ci_native_audio_tools import NativeAudioProofTests
from deepthort_local import instrument_stage as stage
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_generation_schema

def fixture():
    cfg,_,_=NativeAudioProofTests().music()
    def piece(shape,pos,scale,col):return dict(shape=shape,position=pos,scale=scale,color=col,roughness=.4)
    d={'synthesis':'music.json','designs':[
        {'id':'shell','description':'A shell sounding plate with hinged strikers','pieces':[piece('sphere',[0,0,0],[1,.5,1],[.2,.5,.7]),piece('cylinder',[0,1,0],[.2,1,.2],[.7,.7,.2])],'exciter':1,'axis':'z','degrees':22},
        {'id':'harp','description':'A hollow reed frame with a vibrating reed','pieces':[piece('torus',[0,0,0],[1,1,1],[.8,.4,.1]),piece('box',[0,1,0],[.1,1,.1],[.5,.8,.2])],'exciter':1,'axis':'x','degrees':11}]}
    return cfg,d
class StageTests(unittest.TestCase):
    def test_bundle_source_and_audio_alignment(self):
        cfg,d=fixture();raw,meta=stage.bundle(d,cfg,score_bytes())
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            self.assertEqual(len(z.namelist()),10)
            for name in ('mix.wav','stem-0.wav','stem-1.wav'):
                with wave.open(io.BytesIO(z.read(name))) as f:
                    self.assertEqual(f.getnframes(),meta['frames'])
            self.assertEqual(meta['instruments'][0]['intervals'],[[0,22050]])
            self.assertEqual(meta['instruments'][1]['intervals'],[[11025,33075]])
            self.assertIn('TorusMesh',z.read('stage.tscn').decode())
    def test_review_reject_changed_midi_and_duplicate_geometry(self):
        cfg,d=fixture()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'music.json').write_text(json.dumps(cfg));(root/'score.mid').write_bytes(score_bytes());(root/'stage.json').write_text(json.dumps(d))
            plan,_=stage.review(root,'stage.json','stage.zip')
            (root/'score.mid').write_bytes(score_bytes()+b'x')
            with self.assertRaises(ValueError):stage.execute(root,plan)
            self.assertFalse((root/'stage.zip').exists())
        copy_d=copy.deepcopy(d);copy_d['designs'][1]['pieces']=copy.deepcopy(copy_d['designs'][0]['pieces'])
        copy_d['designs'][1]['pieces'].reverse()
        for piece in copy_d['designs'][1]['pieces']:
            piece['scale']=[float(x) for x in piece['scale']]
            piece['position']=[float(x) for x in piece['position']]
        with self.assertRaises(ValueError):stage.bundle(copy_d,cfg,score_bytes())
    def test_ordinary_request_binds_selected_profiles(self):
        cfg,d=fixture();request='Build instrument performance scene from music.json. Save stage.zip.'
        client=Mock();client.chat_as.return_value=json.dumps(dict(spec=d,output='stage.zip'))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'music.json').write_text(json.dumps(cfg));(root/'score.mid').write_bytes(score_bytes())
            result=prepare_typed(client,'stage',resolve(request),request,root,paths=['music.json','score.mid'])
            self.assertEqual(result['spec'],dict(d,synthesis_sha256=hashlib.sha256((root/'music.json').read_bytes()).hexdigest()))
            (root/'child').mkdir()
            self.assertEqual(stage.paths(root/'child'/'..',result['spec'],[]),stage.paths(root.resolve(),result['spec'],[]))
            (root/'music.json').write_text(json.dumps(cfg)+' ')
            with self.assertRaisesRegex(ValueError,'changed after design'):
                stage.paths(root,result['spec'],[])
            (root/'music.json').write_text(json.dumps(cfg))
            self.assertEqual(client.chat_as.call_args.args[0],'implementation')
            schema=json.loads(typed_generation_schema([{'role':'user','content':client.chat_as.call_args.args[2]}]))
            self.assertIn('music.json',json.dumps(schema))
            self.assertIn('shell',json.dumps(schema))
            bad=copy.deepcopy(d);bad['designs'][0]['id']='other'
            client.chat_as.return_value=json.dumps(dict(spec=bad,output='stage.zip'))
            with self.assertRaises(ValueError):prepare_typed(client,'stage',resolve(request),request,root,paths=['music.json','score.mid'])
    def test_duplicate_geometry_repaired_by_exact_model_choice(self):
        cfg,d=fixture();request='Build instrument performance scene from music.json. Save stage.zip.'
        raw=copy.deepcopy(d);raw['designs'][1]['pieces']=copy.deepcopy(raw['designs'][0]['pieces'])
        client=Mock();client.chat_as.side_effect=[json.dumps(dict(spec=raw,output='stage.zip')),json.dumps({'design':d['designs'][1]})]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'music.json').write_text(json.dumps(cfg));(root/'score.mid').write_bytes(score_bytes())
            result=prepare_typed(client,'stage',resolve(request),request,root,paths=['music.json','score.mid'])
            self.assertEqual(result['spec']['designs'],d['designs'])
            self.assertEqual(client.chat_as.call_count,2)
            self.assertIn('COBBLE_TYPED_SINGLE_INSTRUMENT_GEOMETRY',client.chat_as.call_args.args[2])
            self.assertIn('harp',client.chat_as.call_args.args[2])
if __name__=='__main__':unittest.main()
