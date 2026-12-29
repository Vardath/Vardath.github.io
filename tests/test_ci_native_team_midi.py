import json,unittest
from copy import deepcopy
from ci_native_team_midi import BRIEF,verify,check_negative,EXPECTED
from deepthort_local.creative_core import midi,digest,request_packet
from deepthort_local.creative_profile import MODEL_NAME,REVISION
from deepthort_local.triad_profiles import ALL_PROFILES
from deepthort_local.agent_contract import validate_creative_assignment

class TeamProofTests(unittest.TestCase):
    def test_capped_launcher_accepts_pathlike_working_directory(self):
        from ctypes import wintypes
        from pathlib import Path, PureWindowsPath
        from deepthort_local.win_cpu_cap import _normalise_cwd
        for path in (Path("folder with spaces"), PureWindowsPath(r"C:\example folder"), "example"):
            actual = _normalise_cwd(path)
            self.assertEqual(actual, str(path))
            # This is the same LPCWSTR converter used by CreateProcessW.
            wintypes.LPCWSTR.from_param(actual)
        self.assertIsNone(_normalise_cwd(None))
        with self.assertRaises(TypeError):
            _normalise_cwd(b"not Unicode")

    def test_exact_native_score_evidence_and_mutations(self):
        score=deepcopy(EXPECTED)
        plan={'tasks':[{'id':'design','kind':'design','brief':'Design melody','depends_on':[]},
                       {'id':'midi','kind':'midi','brief':'Compose exact melody','depends_on':['design']}]}
        answers=[plan,{'accepted':True,'reason':'MIDI node depends on exact design.'},score,{'accepted':True,'reason':'Actual score matches every pitch-duration pair.'}]
        roles=['janus','sentinel','implementation','sentinel']
        calls=[dict(role=role,revision=ALL_PROFILES[role][2],pid=i+100,generation={'budget_observed':True},answer=json.dumps(answer)) for i,(role,answer) in enumerate(zip(roles,answers))]
        raw=midi(score)
        packet=request_packet('implementation','owned',BRIEF+'\nEXACT STAGED SCORE DESIGN: '+json.dumps(score,separators=(',',':')))
        receipt={'sha256':digest(raw),'native_inference_verified':True,'model':MODEL_NAME,'revision':REVISION,
                 'pid':200,'scope':packet['scope'],'requester':'implementation','project_publication_authorized':False,'assignment_sha256':validate_creative_assignment(packet)}
        native={'answer':json.dumps(score),'pid':200,'revision':REVISION};summary={'state':'complete','stages':[{'stage':stage,'role':role,'state':'complete'} for stage,role in (('plan','janus'),('review_plan','sentinel'),('task:design','implementation'),('task:midi','multimedia'),('review_result','sentinel'),('deliver','host'))]}
        self.assertTrue(verify(calls,raw,receipt,packet,native,summary)['native_gemma_score_verified'])
        wrong=deepcopy(score);wrong['notes'][2][1]=480
        with self.assertRaises(ValueError):verify(calls,midi(wrong),dict(receipt,sha256=digest(midi(wrong))),packet,dict(native,answer=json.dumps(wrong)),summary)
        with self.assertRaises(ValueError):verify(calls,raw,receipt,packet,native,dict(summary,state='failed'))
        bad=deepcopy(calls);bad[2]['answer']=json.dumps({'bpm':100,'notes':score['notes']+[[67,480]]})
        with self.assertRaises(ValueError):verify(bad,raw,receipt,packet,native,summary)

    def test_result_review_displays_exact_side_by_side_score_values(self):
        from deepthort_local.team_plan import score_review_prompt
        score=deepcopy(EXPECTED);bad=deepcopy(score);bad['notes'][0][0]=61
        evidence=[{'design_score':score},{'decoded_score':score}]
        prompt=score_review_prompt(BRIEF,evidence,'result')
        self.assertIn('Note 1 PITCH: requested 60 | designed 60 | decoded 60',prompt)
        self.assertIn('BPM: requested 100 | designed 100 | decoded 100',prompt)
        evidence[1]['decoded_score']=bad
        negative=score_review_prompt(BRIEF,evidence,'result')
        self.assertIn('Note 1 PITCH: requested 60 | designed 60 | decoded 61',negative)
        self.assertIn('Note 1 DURATION ticks: requested 480 | designed 480 | decoded 480',negative)
        self.assertNotIn('accepted":true',negative)
    def test_long_score_review_preserves_every_number_within_message_budget(self):
        from deepthort_local.team_plan import score_review_prompt
        score={'bpm':100,'notes':[[i+60,1920] for i in range(48)]}
        req='Ask the team to design a MIDI melody at 100 BPM with precisely 48 pitch-duration pairs '+','.join(str(x) for x in score['notes'])+' then compose a staged MIDI from that design.'
        rows=[dict(id='design',design_score=score,design=str(score),receipt_sha256='f'*64),dict(id='midi',decoded_score=score,artifact='a'*180,sha256='a'*64,notes=48,bpm=100,receipt_sha256='b'*64,exact_design_verified=True,score_contract_verified=True,score_sha256='c'*64)]
        prompt=score_review_prompt(req,rows,'result')
        self.assertLessEqual(len(prompt),7500)
        self.assertIn('N48 PITCH 107|107|107; DURATION 1920|1920|1920',prompt)
    def test_negative_review_requires_concrete_pitch_discrepancy(self):
        base={'role':'sentinel','revision':ALL_PROFILES['sentinel'][2],'generation':{'budget_observed':True},
              'answer':json.dumps({'accepted':False,'reason':'Pitch 60 was required; decoded pitch is 61.'})}
        self.assertTrue(check_negative(base))
        with self.assertRaises(ValueError):check_negative(dict(base,answer=json.dumps({'accepted':False,'reason':'Generic mismatch'})))
        with self.assertRaises(ValueError):check_negative(dict(base,answer=json.dumps({'accepted':True,'reason':'60 differs from 61'})))
        with self.assertRaises(ValueError):check_negative(dict(base,answer=json.dumps({'accepted':False,'reason':'Duration 60 differs from 61'})))
