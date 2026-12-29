import copy
import json
import unittest
from datetime import datetime,timezone
from ci_native_audio_tools import (score_bytes,verify_music,verify_music_trace,verify_acoustic,verify_promotion,verify_trace,
                                   research_fixture,EXPECTED_RULES,EXPECTED_SEGMENT,LINK,sha)
from deepthort_local import instrumental_synthesis as inst,acoustic_propagation as acoustic,book_promotion
from deepthort_local.triad_profiles import ALL_PROFILES

class NativeAudioProofTests(unittest.TestCase):
    def music(self):
        def profile(id,partials,attack):
            return dict(id=id,name=id,species='Synthetic',material='Ceramic',excitation='resonance',partials=partials,
                        attack_fraction=attack,release_fraction=.1,decay=1,tuning_cents=0,pitch_low=48,pitch_high=84)
        s={'midi':'score.mid','voices':[{'timbre':'custom','gain_db':-6,'pan':0,'profile':profile('shell',[[1,1],[2.3,.4],[3.7,.2]],.05)},
                                       {'timbre':'custom','gain_db':-6,'pan':0,'profile':profile('harp',[[1,1],[2,.3]],.2)}],
           'peak_dbfs':-6,'shared_mix':True,'spectral_constraints':EXPECTED_RULES}
        out,r=inst.render(score_bytes(),s);r['sha256']=sha(out)
        return s,out,r
    def test_music_proof_rejects_wrong_bytes_and_harmonic_shell(self):
        s,out,r=self.music();proof=verify_music(s,out,r)
        self.assertLessEqual(proof['stem_sum_max_error_pcm'],1)
        with self.assertRaises(ValueError):verify_music(s,out+b'x',r)
        bad=copy.deepcopy(s);bad['voices'][0]['profile']['partials']=[[1,1],[2,.4],[3,.2]]
        with self.assertRaisesRegex(ValueError,'contrast|spectral'):verify_music(bad,out,r)
    def test_acoustic_proof_requires_exact_source_parameters_and_delay(self):
        _,band,_=self.music();s={'audio':'band.wav','segments':[EXPECTED_SEGMENT],'reference_distance_m':1,
             'crossover_hz':500,'occlusion_db':0,'listener_low_db':0,'listener_high_db':0,'reflections':[]}
        out,r=acoustic.render(band,s);r['sha256']=sha(out)
        self.assertEqual(verify_acoustic(s,band,out,r)['delay_frames'],297)
        with self.assertRaises(ValueError):verify_acoustic(s,band,out,dict(r,delay_frames=10))
        bad=copy.deepcopy(s);bad['segments'][0]['distance_m']=10
        with self.assertRaisesRegex(ValueError,'parameters'):verify_acoustic(bad,band,out,r)
    def test_free_promotion_proof_rejects_paid_or_unapproved_links(self):
        data=research_fixture(datetime.now(timezone.utc).date().isoformat())
        s={'research':'research.json','drafts':[{'outlet':'o17','copy':'Myths and rivers '+LINK},
                                                {'outlet':'o29','copy':'Folklore of sacred rivers '+LINK}]}
        preview=book_promotion.rank(data,s['drafts'])
        receipt={'sha256':sha((json.dumps(preview,ensure_ascii=False,sort_keys=True)+'\n').encode()),
                 'publication_authorized':False,'spend_authorized':False}
        self.assertEqual(verify_promotion(s,data,preview,receipt)['free_outlets'],['o17','o29'])
        with self.assertRaises(ValueError):verify_promotion(s,data,preview,dict(receipt,spend_authorized=True))
        s['drafts'][0]['outlet']='o62';preview=book_promotion.rank(data,s['drafts'])
        with self.assertRaises(ValueError):verify_promotion(s,data,preview,receipt)
    def test_trace_requires_native_role_and_no_owner_account(self):
        r={'role':'janus','revision':ALL_PROFILES['janus'][2],'pid':100,'native_calls':[{'answer':'{}','generation':{'budget_observed':True}}],
           'external_accounts_used':False,'production_broker_verified':False}
        verify_trace(r,'janus')
        with self.assertRaises(ValueError):verify_trace(dict(r,pid=0),'janus')
        with self.assertRaises(ValueError):verify_trace(dict(r,external_accounts_used=True),'janus')

    def test_music_trace_requires_actual_model_selected_feasible_candidate(self):
        s,_,_=self.music()
        source=copy.deepcopy(s);source['voices'][0]['profile']['partials']=[[1,1],[2,.4],[3,.2]]
        options=inst.spectral_candidates(source['voices'][0]['profile'],EXPECTED_RULES['Shell chime'],69)
        s['voices'][0]['profile']['partials']=options[0]['partials']
        calls=[{'last_prompt_kind':'COBBLE_TYPED_CUSTOM_INSTRUMENT_SYNTHESIS_FULL_SHARED',
                'answer':json.dumps({'spec':source,'output':'band.wav'})},
               {'last_prompt_kind':'COBBLE_TYPED_SPECTRAL_CHOICE',
                'answer':json.dumps({'candidate':options[0]['id'],'reason':'Shell chime requires two inharmonic modes.'})}]
        self.assertEqual(verify_music_trace(s,calls)['model_selected_spectral_repairs'],1)
        with self.assertRaises(ValueError):verify_music_trace(s,calls[:1])
        changed=copy.deepcopy(s);changed['voices'][0]['profile']['material']='substituted'
        with self.assertRaises(ValueError):verify_music_trace(changed,calls)
