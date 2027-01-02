import json,tempfile,unittest
from copy import deepcopy
from pathlib import Path
from deepthort_local import video_timing_repair as repair,video_planning as v
from deepthort_local.reasoning_council import sha
from deepthort_local.chat_action_router import typed_generation_schema
from tests.test_ci_native_video_plan import NativeVideoPlanContract

def manifest(plan,seconds):
    identity={'binding':plan['binding'],'plan_sha256':sha(v.canonical(plan)),'voice':{'id':'fixture-voice'}}
    key=sha(v.canonical(identity))
    rows=[]
    for script,sec in zip(plan['scripts'],seconds):
        rows.append({'scene':script['scene'],'text_sha256':sha(script['narration']),'identity_sha256':key,
                     'audio':{'frames':round(sec*22050),'sample_rate':22050,'sha256':sha(script['narration'])}})
    return {'identity':identity,'identity_sha256':key,'scenes':rows,'target_seconds':plan['outline']['target_seconds'],
            'total_seconds':round(sum(r['audio']['frames'] for r in rows)/22050,6)}

class TimingRepair(unittest.TestCase):
    def setUp(self):
        f=NativeVideoPlanContract();f.setUp();self.req,self.plan=f.req,f.plan
        self.plan['scripts'][0]['narration']='I found a brass lantern beneath the stone arch and watched a small flame light the dark path before me.'
        self.plan['scripts'][1]['narration']='I crossed a silver river and stepped along the stones as the distant shore emerged in the soft morning light.'
        self.additions=['A patch of moss stirred beneath my feet as I stepped forward.',
                        'The lantern shone on the water while a small fish leapt nearby.']
        self.original=manifest(self.plan,[10,10])

    def test_measured_short_duration_extends_reviewed_text_retains_visuals_and_reuses(self):
        calls=[];reviews=[];old=deepcopy(self.plan)
        class Council:
            def _run(other,client,**kw):
                prompt=kw['prompt'];calls.append(prompt)
                current=prompt.split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]
                addition=self.additions[0 if 'brass lantern' in current else 1]
                return json.dumps({'addition':addition})
        def review(p,focus):reviews.append(p);return {'accepted':True}
        def narrate(folder,request,plan,**kw):
            return manifest(plan,[15,15]),folder/'new'/'narration.json'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=repair.correct(root,self.req,self.plan,self.original,root/'old'/'narration.json',None,Council(),
                review=review,cancelled=lambda:False,stage=lambda _:None,narrate=narrate)
            revised,actual,_,path=result
            self.assertEqual(actual['total_seconds'],30)
            self.assertEqual(self.plan,old)
            for prev,new in zip(old['scripts'],revised['scripts']):
                self.assertEqual(prev['visual'],new['visual']);self.assertTrue(new['narration'].startswith(prev['narration']+' '))
            self.assertEqual(len(calls),2);self.assertEqual(len(reviews),2)
            self.assertTrue(path.is_file());self.assertEqual(v.load_plan(path,self.req),revised)
            self.assertIn('addition',json.loads(typed_generation_schema([{'role':'user','content':calls[0]}]))['properties'])
            second=repair.correct(root,self.req,self.plan,self.original,root/'old'/'narration.json',None,Council(),
                review=review,cancelled=lambda:False,stage=lambda _:None,narrate=narrate)
            self.assertEqual(second,result);self.assertEqual(len(calls),2)

    def test_wrong_measurement_or_non_improving_revision_not_accepted(self):
        bad=deepcopy(self.original);bad['scenes'][0]['audio']['frames']*=2
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'samples'):
                repair.revised_plan(tmp,self.req,self.plan,bad,None,None,review=None,cancelled=lambda:False,stage=lambda _:None)
        class Council:
            def _run(other,client,**kw):
                current=kw['prompt'].split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]
                return json.dumps({'addition':self.additions[0 if 'brass lantern' in current else 1]})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);old=root/'old'/'narration.json'
            result=repair.correct(root,self.req,self.plan,self.original,old,None,Council(),
                review=lambda *_:{'accepted':True},cancelled=lambda:False,stage=lambda _:None,
                narrate=lambda folder,request,plan,**kw:(manifest(plan,[8,8]),folder/'inferior.json'))
            self.assertEqual(result,(self.plan,self.original,old,None))

    def test_partial_additions_are_accepted_and_reused_without_repeating_prefix(self):
        # Larger deficit requires two independently reviewed additions per scene.
        initial=manifest(self.plan,[7.5,7.5])
        calls=[];reviews=[];stages=[]
        parts=[
            'Fresh moss covered the stones beside the old winding path.',
            'Ahead of me the arch opened into a silent courtyard.',
            'Ripples caught the pale light between the smooth stepping stones.',
            'On the distant bank reeds bowed gently in the breeze.',
        ]
        class Council:
            def _run(other,client,**kw):
                prompt=kw['prompt'];calls.append(prompt)
                current=prompt.split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]
                index=(0 if 'brass lantern' in current else 2)
                if parts[index] in current:index+=1
                # Reject the first attempt to repeat the original text.
                if len(calls)==1:return json.dumps({'addition':current})
                return json.dumps({'addition':parts[index]})
        def review(proposal,focus):
            reviews.append(proposal);return {'accepted':True}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=repair.revised_plan(root,self.req,self.plan,initial,None,Council(),
                review=review,cancelled=lambda:False,stage=stages.append)
            self.assertIsNotNone(result)
            revised,path=result
            self.assertEqual(len(reviews),4)
            self.assertEqual(len(calls),5)
            self.assertTrue(any('attempt 1' in stage for stage in stages))
            for old,new in zip(self.plan['scripts'],revised['scripts']):
                self.assertTrue(new['narration'].startswith(old['narration']+' '))
                self.assertEqual(old['visual'],new['visual'])
            self.assertEqual(repair.revised_plan(root,self.req,self.plan,initial,None,Council(),
                review=review,cancelled=lambda:False,stage=lambda _:None),result)
            self.assertEqual(len(calls),5)

    def test_overlong_model_output_keeps_only_reviewed_complete_sentences(self):
        # Reproduce the native failure shape: 46 words with an allowed
        # maximum of 33. No arbitrary words may be cut from a sentence.
        first = "The wind blew softly through the reeds as small ripples moved between the smooth stones beside me."
        second = "A bird flew low over the water and settled on a branch near the far bank."
        third = "Behind me the water carried leaves into the shadows beneath the dark bridge."
        too_long = " ".join((first, second, third))
        self.assertEqual(len(too_long.split()),46)
        self.assertEqual(len((first+" "+second).split()),33)
        self.assertEqual(repair._complete_addition(too_long,8,33),first+" "+second)
        fragment = " ".join(too_long.replace(".","").split())
        self.assertEqual(repair._complete_addition(fragment,8,33),fragment)
        # Confirm that the real revision path presents exactly the selected
        # complete sentence(s), not the rejected surplus or synthetic filler.
        firsts=[self.additions[0],self.additions[1]]
        seen=[];calls=[]
        class Council:
            def _run(other,client,**kw):
                current=kw['prompt'].split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]
                addition=firsts[0 if 'brass lantern' in current else 1]
                calls.append(kw)
                return json.dumps({'addition':addition+' '+too_long})
        def review(proposal,focus):
            seen.append(proposal);return {'accepted':True}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            result=repair.revised_plan(root,self.req,self.plan,self.original,None,Council(),
                review=review,cancelled=lambda:False,stage=lambda _:None)
            self.assertIsNotNone(result)
            revised,path=result
            self.assertEqual(len(seen),2);self.assertEqual(len(calls),2)
            for i,entry in enumerate(seen):
                self.assertEqual(entry['script']['narration'],self.plan['scripts'][i]['narration']+' '+firsts[i])
                self.assertEqual(revised['scripts'][i]['narration'],entry['script']['narration'])
            self.assertEqual(repair.revised_plan(root,self.req,self.plan,self.original,None,Council(),
                review=review,cancelled=lambda:False,stage=lambda _:None),result)
            self.assertEqual(len(seen),2);self.assertEqual(len(calls),2)

    def test_echoed_scene_is_removed_only_at_complete_sentence_boundary(self):
        # A native model may return an echoed accepted sentence followed by
        # fresh content rather than the requested addition-only output.
        seen=[];calls=[]
        class Council:
            def _run(other,client,**kw):
                current=kw['prompt'].split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]
                index=0 if 'brass lantern' in current else 1
                calls.append(kw)
                return json.dumps({'addition':current+' '+self.additions[index]})
        def review(proposal,focus):
            seen.append(proposal);return {'accepted':True}
        with tempfile.TemporaryDirectory() as tmp:
            result=repair.revised_plan(tmp,self.req,self.plan,self.original,None,Council(),
                review=review,cancelled=lambda:False,stage=lambda _:None)
            self.assertIsNotNone(result)
            revised,path=result
            self.assertEqual(len(calls),2)
            self.assertEqual(len(seen),2)
            for old,new,addition,proposal in zip(self.plan['scripts'],revised['scripts'],self.additions,seen):
                self.assertEqual(new['narration'],old['narration']+' '+addition)
                self.assertEqual(proposal['script']['narration'],new['narration'])
                self.assertEqual(old['visual'],new['visual'])
            self.assertEqual(v.load_plan(path,self.req),revised)
        echo=self.plan['scripts'][0]['narration']
        self.assertTrue(repair._repeats(echo,repair._complete_addition(echo,8,33,echo)))
        fragment=echo+' '+self.additions[0].rstrip('.')
        self.assertTrue(repair._repeats(echo,repair._complete_addition(fragment,8,33,echo)))

    def test_third_attempt_uses_fresh_view_without_exact_spoken_prefix(self):
        calls=[];reviews=[]
        class Council:
            def _run(other,client,**kw):
                prompt=kw['prompt'];calls.append(prompt)
                if '\nCURRENT NARRATION: ' in prompt:
                    return json.dumps({'addition':prompt.split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]})
                index=0 if 'Find a brass lantern' in prompt else 1
                self.assertIn('ACCEPTED VISUAL:',prompt)
                self.assertNotIn(self.plan['scripts'][index]['narration'],prompt)
                return json.dumps({'addition':self.additions[index]})
        with tempfile.TemporaryDirectory() as tmp:
            result=repair.revised_plan(tmp,self.req,self.plan,self.original,None,Council(),
                review=lambda p,_:(reviews.append(p) or {'accepted':True}),cancelled=lambda:False,stage=lambda _:None)
            self.assertIsNotNone(result)
            self.assertEqual(len(calls),6)
            self.assertEqual(len(reviews),2)
            self.assertEqual(result[0]['scripts'][1]['narration'],self.plan['scripts'][1]['narration']+' '+self.additions[1])

    def test_small_complete_sentence_overshoot_is_measured_not_discarded(self):
        # A 14-word complete sentence is just over the nominal 12-word
        # remaining budget. Preserve it and measure actual speech.
        original=manifest(self.plan,[10,10])
        additions=[
            "I watched the warm glow dance across the carved stones as the wind rose.",
            "Along the distant shoreline the water shimmered in pale light beneath an ancient tree.",
        ]
        self.assertEqual([len(x.split()) for x in additions],[14,14])
        reviews=[]
        class Council:
            def _run(other,client,**kw):
                p=kw['prompt'].split('\nCURRENT NARRATION: ',1)[1].split('\nMEASURED SECONDS:',1)[0]
                return json.dumps({'addition':additions[0 if 'brass lantern' in p else 1]})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            revised,audio,_,path=repair.correct(root,self.req,self.plan,original,root/'old',None,Council(),
                review=lambda p,_:(reviews.append(p) or {'accepted':True}),
                cancelled=lambda:False,stage=lambda _:None,
                narrate=lambda folder,request,plan,**kw:(manifest(plan,[15.1,15.1]),folder/'new'))
            self.assertIsNotNone(path)
            self.assertEqual(audio['total_seconds'],30.2)
            self.assertEqual(len(reviews),2)
            for old,new,addition in zip(self.plan['scripts'],revised['scripts'],additions):
                self.assertEqual(new['narration'],old['narration']+' '+addition)
                self.assertEqual(new['visual'],old['visual'])

    def test_overcondensation_retries_previously_reviewed_complete_sentences(self):
        original_parts=[
            ["I found a brass lantern beneath the stone arch.",
             "The small flame illuminated the path ahead of me.",
             "Beyond the arch moss covered the weathered stones."],
            ["I crossed a silver river in the early morning.",
             "A line of stepping stones led to the shore.",
             "The mist drifted slowly over the distant reeds."]
        ]
        for row,parts in zip(self.plan['scripts'],original_parts):
            row['narration']=' '.join(parts)
        initial=manifest(self.plan,[21,21])
        reviews=[];calls=[]
        class Council:
            def _run(other,client,**kw):
                calls.append(kw)
                return json.dumps({'narration':'Too brief.'})
        with tempfile.TemporaryDirectory() as tmp:
            result=repair.revised_plan(tmp,self.req,self.plan,initial,None,Council(),
                review=lambda p,_:(reviews.append(p) or {'accepted':True}),
                cancelled=lambda:False,stage=lambda _:None)
            self.assertIsNotNone(result)
            self.assertEqual(len(calls),6)
            for row,parts,reviewed in zip(result[0]['scripts'],original_parts,reviews):
                self.assertEqual(row['narration'],reviewed['script']['narration'])
                self.assertTrue(all(sentence in parts for sentence in repair._sentences(row['narration'])))
                self.assertEqual(len(list(repair._sentences(row['narration']))),2)
            with tempfile.TemporaryDirectory() as rejected:
                self.assertIsNone(repair.revised_plan(rejected,self.req,self.plan,initial,None,Council(),
                    review=lambda *_:{'accepted':False},cancelled=lambda:False,stage=lambda _:None))

    def test_protected_or_already_close_text_not_rewritten(self):
        request=dict(self.req,prompt=self.req['prompt']+' Use the script verbatim.')
        self.assertFalse(repair.eligible(request,self.plan,self.original))
        self.assertFalse(repair.eligible(self.req,self.plan,manifest(self.plan,[14.5,15])))
        self.assertFalse(repair.eligible(dict(self.req,attachments=['owner-file']),self.plan,self.original))

if __name__=='__main__':unittest.main()
