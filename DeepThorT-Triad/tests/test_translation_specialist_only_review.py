"""Production specialist receipts never send linguistic review to receptionist."""
import hashlib
import unittest
from unittest.mock import Mock, patch
from deepthort_local import book_translation as b


class SpecialistOnlyReview(unittest.TestCase):
    source = 'Please leave two cups beside the window.'
    valid = 'Veuillez laisser deux tasses près de la fenêtre.'
    alternate = 'Merci de laisser deux tasses à côté de la fenêtre.'

    def receipt(self, pair, model, draft, reverse=None, **kwargs):
        r = dict(pair=pair, model_sha256=model*64,
                 source_sha256=hashlib.sha256(self.source.encode()).hexdigest(),
                 source_language='en', draft=draft, manifest_sha256='e'*64,
                 **kwargs)
        if reverse is not None:r['roundtrip']=reverse
        return r

    def compare(self, primary, alternatives, cancelled=lambda:False):
        client = Mock()
        client.chat.side_effect=AssertionError('Receptionist must not review')
        def neural(_client,_session,_language,_source,_cancelled,pack,**kwargs):
            assert kwargs['raw_only']
            return alternatives.get(pack)
        def broad(_client,_session,_language,_source,_cancelled,**kwargs):
            assert kwargs['raw_only']
            return alternatives.get('indic-specialist' if kwargs['indic'] else 'multilingual')
        with patch.object(b,'_neural_receipt',side_effect=neural), patch.object(b,'_multilingual_receipt',side_effect=broad):
            result=b._specialist_only_review(client,'s','French',self.source,primary,cancelled)
        client.chat.assert_not_called()
        return result

    def test_same_target_independent_weights_preserve_original(self):
        p=self.receipt('hymt3','a',self.valid,self.source)
        q=self.receipt('multilingual','b',self.valid,self.source)
        result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('draft',self.valid))
        self.assertIn('no receptionist',result[2])
        self.assertIn('Two distinct',result[2])
        self.assertIn('Not human-verified',result[2])

    def test_reviewer_cannot_choose_between_unresolved_disagreements(self):
        p=self.receipt('hymt3','a',self.valid,'Leave two cups by the window.')
        q=self.receipt('multilingual','b',self.alternate,'Put two cups next to the window.')
        result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('uncertain',self.valid))
        self.assertIn('could not be reconciled',result[2])

    def test_stronger_source_recovery_ranks_disputed_intact_draft_only(self):
        source="A musician packed the violin before boarding the ferry."
        first={"draft":"first", "roundtrip":"The musician sold an instrument at the station."}
        second={"draft":"second", "roundtrip":"A musician packed the violin before boarding a ferry."}
        entries=[(first,"first",[]),(second,"second",[])]
        selected=b._strong_source_recovery_preference(source,entries)
        self.assertEqual(selected[0][1],"second")
        self.assertEqual(b._strong_source_recovery_preference(source,entries[::-1])[0][1],"second")
        self.assertIsNone(b._strong_source_recovery_preference(source,[(first,"edited",[]),entries[1]]))
        self.assertIsNone(b._strong_source_recovery_preference(source,[(first,"first",[]),(dict(second,roundtrip=first["roundtrip"]),"second",[])]))
        self.assertIsNone(b._strong_source_recovery_preference(source,[(first,"first",[]),(dict(second,source_language_candidates=["en","fr"]),"second",[])]))
        self.assertIsNone(b._strong_source_recovery_preference("A short sentence.",entries))

    def test_stronger_reverse_does_not_promote_semantic_status(self):
        source="Nandeha tany amin'ny tanàna ny mpampianatra omaly."
        p=dict(pair='hymt3',model_sha256='a'*64,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
               source_language='mg',draft='The teacher left the village.',roundtrip='Niala tao an-tanàna.')
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft='The teacher went to town yesterday.',roundtrip=source)
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q),patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',return_value=[]),patch('deepthort_local.translation_calendar_evidence.conflict',return_value=False):
            result=b._specialist_only_review(Mock(),'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('uncertain',q['draft']))
        self.assertIn('provisional preference only',result[2])
        # No generalisation to other languages without measured evidence.
        p['source_language']=q['source_language']='sw'
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q),patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',return_value=[]),patch('deepthort_local.translation_calendar_evidence.conflict',return_value=False):
            result=b._specialist_only_review(Mock(),'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('uncertain',p['draft']))

    def test_measured_preference_is_provisional_and_respects_conflicts(self):
        source='Nisotro rano izahay.'
        p=dict(pair='hymt3',model_sha256='a'*64,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
               source_language='mg',declared_source='mg',draft='We had water.',roundtrip='Nisotro rano.')
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft='We drank water.',roundtrip='Nisotro rano izahay rehetra.')
        def run(flagged):
            with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',return_value=q),patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',side_effect=lambda source,draft,*a,**k:['source conflict'] if flagged==draft else []),patch('deepthort_local.translation_calendar_evidence.conflict',return_value=False):
                return b._specialist_only_review(Mock(),'s','English',source,p,lambda:False,declared_source='mg')
        result=run(None)
        self.assertEqual(result[:2],('uncertain',q['draft']))
        self.assertIn('Provisional specialist preference',result[2])
        self.assertEqual(run(q['draft'])[:2],('draft',p['draft']))

    def test_roundtrip_contradiction_uses_intact_other_translator(self):
        p=self.receipt('hymt3','a','Veuillez laisser six tasses près de la fenêtre.',
                       'Please leave six cups beside the window.')
        q=self.receipt('multilingual','b',self.valid,self.source)
        result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('draft',self.valid))
        self.assertIn('discrepancies:',result[2])
        self.assertIn('independent semantic confirmation',result[2])

    def test_same_weights_cannot_count_as_independent(self):
        p=self.receipt('hymt3','a',self.valid,self.source)
        q=self.receipt('multilingual','a',self.valid,self.source)
        result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('draft',self.valid))
        self.assertIn('Only candidate',result[2])

    def test_wrong_source_receipt_never_used(self):
        p=self.receipt('hymt3','a',self.valid,self.source)
        q=self.receipt('multilingual','b',self.alternate,self.source)
        q['source_sha256']='z'*64
        result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('draft',self.valid))
        self.assertIn('Only candidate',result[2])
        self.assertNotIn('b'*64,result[2])

    def test_all_bad_remain_uncertain(self):
        p=self.receipt('hymt3','a','Veuillez laisser six tasses près de la fenêtre.',
                       'Please leave six cups beside the window.')
        result=self.compare(p,{})
        self.assertEqual(result[0],'uncertain')
        self.assertIn('All available candidates',result[2])

    def test_flagged_candidates_prefer_fewer_source_contradictions_without_pass(self):
        p=self.receipt('hymt3','a','Veuillez laisser six tasses près de la fenêtre.', 'Please leave six cups beside the window.')
        q=self.receipt('multilingual','b','Veuillez laisser trois tasses près de la fenêtre.', 'Please leave three cups beside the window.')
        with patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',side_effect=lambda src,draft,*args,**kw: ['count','action'] if draft==p['draft'] else ['count']):
            result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('uncertain',q['draft']))
        self.assertIn('not validated',result[2])

    def test_production_multilingual_receipt_does_not_call_receptionist(self):
        import tempfile
        from pathlib import Path
        from deepthort_local import translation_multilingual as native
        from deepthort_local import translation_indic as indic
        source='The book is open.'
        target='Korean'
        receipt=dict(pair=native.PACK,manifest_sha256=native.MANIFEST_SHA256,
            model_sha256=native.FILES['model.bin'][1],
            source_sha256=hashlib.sha256(source.encode()).hexdigest(),
            source_language='en',source_language_candidates=['en'],
            target_language=target,license=native.LICENSE,human_reviewed=False,
            draft='책이 열려 있다.',roundtrip=source)
        with tempfile.TemporaryDirectory() as folder:
            client=Mock()
            client.db=Path(folder)/'state.sqlite3'
            client.chat.side_effect=AssertionError('Receptionist must not review specialist output')
            with patch.object(native,'available_for_app',return_value='en'), patch.object(native,'invoke',return_value=receipt), patch.object(b,'_neural_receipt',return_value=None), patch.object(indic,'available_for_app',return_value=False):
                result=b._multilingual_receipt(client,'production',target,source,lambda:False)
            self.assertEqual(result[:2],('draft',receipt['draft']))
            self.assertIn('Only candidate',result[2])
            client.chat.assert_not_called()

    @patch("deepthort_local.translation_reference_specialist_morph.swahili_lexical_context")
    def test_active_neutral_candidate_preferred_over_agentless_passive(self,retrieve):
        source="Alibeba mizigo kuelekea nyumbani."
        retrieve.return_value=(("possible-finite-stem","Alibeba","beba (verb): to carry",(),(),()),)
        p=dict(pair='hymt3',model_sha256='a'*64,
               source_sha256=hashlib.sha256(source.encode()).hexdigest(),
               source_language='sw',source_language_candidates=['sw'],
               draft='The loads were carried towards home.')
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft='She carried the loads towards home.')
        client=Mock()
        client.chat.side_effect=AssertionError('Receptionist must not review')
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q):
            result=b._specialist_only_review(client,'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('draft','They carried the loads towards home.'))
        self.assertIn('agentless English passive',result[2])
        self.assertIn('independent semantic confirmation',result[2])
        self.assertEqual(q['draft'],'She carried the loads towards home.')
        client.chat.assert_not_called()

    def test_generation_loop_in_reverse_is_not_clean_evidence(self):
        p=self.receipt('hymt3','a',self.valid,' '.join(['word']*20))
        q=self.receipt('multilingual','b',self.alternate,self.source)
        result=self.compare(p,{'multilingual':q})
        self.assertEqual(result[:2],('draft',self.alternate))
        self.assertIn('generation loop',result[2])
        self.assertFalse(b._unanchored_generation_loop('why '*12,'why '*12))
        self.assertFalse(b._unanchored_generation_loop('ordinary source','a b c d e f a b c d e f'))

    def test_ambiguous_source_family_keeps_specialist_draft_uncertain(self):
        p=self.receipt('multilingual','a',self.valid,self.source,source_language_candidates=['hil','ceb'])
        result=self.compare(p,{})
        self.assertEqual(result[:2],('uncertain',self.valid))
        self.assertIn('hil, ceb',result[2])
        self.assertIn('pending source confirmation',result[2])

    def test_source_licensed_postedit_applies_equally_to_second_specialist(self):
        source="Nividy lakile i Sari. Nomeny an'i Miro izany."
        p=dict(pair='hymt3',model_sha256='a'*64,
               source_sha256=hashlib.sha256(source.encode()).hexdigest(),
               source_language='mg',draft='Sari bought a password. He gave it to Miro.')
        raw='Sari bought a key. She gave it to Miro.'
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft=raw,
               aligned_units=[{'source':'Nividy lakile i Sari.','draft':'Sari bought a key.'},
                              {'source':"Nomeny an'i Miro izany.",'draft':'She gave it to Miro.'}])
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q):
            result=b._specialist_only_review(Mock(),'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('draft','Sari bought a key. They gave it to Miro.'))
        self.assertIn('source-licensed comparison post-edit',result[2])
        self.assertEqual(q['draft'],raw)
        self.assertEqual(q['aligned_units'][1]['draft'],'She gave it to Miro.')


    @patch("deepthort_local.translation_reference_malagasy.indexed_lexical_context")
    def test_malagasy_untranslated_predicate_loses_to_intact_native_draft(self,retrieve):
        retrieve.return_value=(("possible-tense-headword","Nahandro","published source sense","source","revision","license"),)
        source="Nahandro vary i Rina."
        good="Rina cooked rice."
        p=dict(pair='hymt3',model_sha256='a'*64,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
               source_language='mg',draft='Nahandro rice from Rina.')
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft=good)
        client=Mock()
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q):
            result=b._specialist_only_review(client,'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('draft',good))
        self.assertIn('remains untranslated',result[2])
        self.assertIn('independent semantic confirmation',result[2])
        client.chat.assert_not_called()

    def test_possible_swahili_participant_disagreement_stays_uncertain(self):
        source='Zawadi alifungua mlango kwa sababu ya joto.'
        good='Zawadi opened the door because of the heat.'
        bad='The heat opened the door.'
        p=dict(pair='hymt3',model_sha256='a'*64,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
               source_language='sw',draft=bad)
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft=good)
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q):
            result=b._specialist_only_review(Mock(),'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('uncertain',good))
        self.assertIn('possible participant',result[2])
        # No invented proper name when both specialists translate a common noun.
        source='Mtoto alifungua mlango.'
        p.update(source_sha256=hashlib.sha256(source.encode()).hexdigest(),draft='The child opened the door.')
        q.update(source_sha256=p['source_sha256'],draft=p['draft'])
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q):
            result=b._specialist_only_review(Mock(),'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('draft',p['draft']))

    def test_initial_weekday_comma_not_semantic_conflict(self):
        source='Á fimmtudag kom gesturinn heim.'
        p=dict(pair='hymt3',model_sha256='a'*64,source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='is',draft='On Thursday, the visitor came home.',roundtrip=source)
        q=dict(p,pair='multilingual',model_sha256='b'*64,draft='On Thursday the visitor came home.',roundtrip='Gesturinn kom heim á fimmtudag.')
        with patch.object(b,'_neural_receipt',return_value=None),patch.object(b,'_multilingual_receipt',side_effect=lambda *a,**kw:None if kw.get('indic') else q),patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',return_value=[]),patch('deepthort_local.translation_calendar_evidence.conflict',return_value=False):
            result=b._specialist_only_review(Mock(),'s','English',source,p,lambda:False)
        self.assertEqual(result[:2],('draft',p['draft']))

    def test_cancellation_propagates(self):
        p=self.receipt('hymt3','a',self.valid,self.source)
        with self.assertRaises(InterruptedError):self.compare(p,{},lambda:True)

if __name__=='__main__':unittest.main()
