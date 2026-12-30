import json
import unittest
from unittest.mock import Mock,patch
from deepthort_local import book_translation as b


class IndependentTranslationReview(unittest.TestCase):
    def setUp(self):
        self.client=Mock()
        self.client.completed_exchange.return_value=None
        self.source='Ana left a red cup in the drawer. She did not close the door.'
        self.raw="Ana a laissé une tasse rouge dans le tiroir. Elle n’a pas fermé la porte."
        self.receipt={'pair':'en-fr','draft':self.raw,'archive_sha256':'a'*64}
    def review(self,replies):
        self.client.chat.side_effect=[json.dumps(r,ensure_ascii=False) for r in replies]
        with patch.object(b,'_protected_names',return_value=['Ana']),patch.object(b,'_independent_specialist_draft',return_value='Independent candidate. Other sentence.'),patch.object(b,'_sentence_postedits',return_value=None):
            return b._review_specialist_draft(self.client,'session','French',self.source,self.receipt,lambda:False)
    def test_existing_specialist_selection_after_invalid_postedit(self):
        # The test checks control flow, not acceptance of a real translation.
        source='The lamp is blue. The book is old.'
        machine='La lampe est rouge. Le livre est vieux.'
        alternate=['La lampe est bleue.','Le livre est vieux.']
        self.client.chat.side_effect=[
            'invalid','invalid',
            json.dumps({'status':'draft','draft':'B','note':'blue means bleue'}),
            json.dumps({'status':'draft','draft':'KEEP_A','note':''}),
        ]
        result=b._sentence_postedits(self.client,'fallback','French',source,machine,alternate,[],lambda:False,force_source_review=True,calendar_receipt={'pair':'en-fr'})
        self.assertEqual(result[:2],('draft',' '.join(alternate)))
        self.assertIn('Existing specialist selection',result[2])
        self.assertEqual(self.client.chat.call_count,4)

    def test_explicit_uncertainty_is_not_overridden_by_existing_candidate(self):
        source='The lamp is blue. The book is old.'
        machine='La lampe est rouge. Le livre est vieux.'
        alternate=['La lampe est bleue.','Le livre est vieux.']
        self.client.chat.side_effect=[
            json.dumps({'status':'uncertain','draft':'KEEP_A','note':'Cannot establish color'}),
            json.dumps({'status':'draft','draft':'KEEP_A','note':''}),
        ]
        result=b._sentence_postedits(self.client,'fallback','French',source,machine,alternate,[],lambda:False,force_source_review=True,calendar_receipt={'pair':'en-fr'})
        self.assertEqual(result[0],'uncertain')
        self.assertEqual(self.client.chat.call_count,2)

    def test_source_grammar_name_filter_is_contextual(self):
        en={'source_language':'en'}
        self.assertEqual(b._source_grammar_name_filter('This afternoon Ana leaves.','Cet après-midi Ana part.',['This','Ana'],en),['Ana'])
        self.assertEqual(b._source_grammar_name_filter('This Morning is a title.','This Morning est un titre.',['This','Morning'],en),['This','Morning'])
        self.assertEqual(b._source_grammar_name_filter('This afternoon she met This.','Cet après-midi elle a rencontré This.',['This'],en),['This'])
        self.assertEqual(b._source_grammar_name_filter('This afternoon Ana leaves.','Cet après-midi Ana part.',['This','Ana'],{'source_language_candidates':['en','fr']}),['This','Ana'])
        self.assertEqual(b._source_grammar_name_filter('Aliuza viwili sokoni.','They sold two at the market.',['Aliuza'],{'source_language':'sw'}),[])
        self.assertEqual(b._source_grammar_name_filter('Aliuza ni rafiki yangu.','Aliuza is my friend.',['Aliuza'],{'source_language':'sw'}),['Aliuza'])
        self.assertEqual(b._source_grammar_name_filter('Baada ya saa tano, Amina alifika.','After eleven, Amina arrived.',['Baada','Amina'],{'source_language':'sw'}),['Amina'])
        self.assertEqual(b._source_grammar_name_filter('Baada ni rafiki yangu.','Baada is my friend.',['Baada'],{'source_language':'sw'}),['Baada'])
        self.assertIsNone(b._source_grammar_name_filter('This morning.','Pagi ini.',None,en))

    def test_clock_prepositions_and_priority_evidence_on_unseen_source(self):
        lt={'source_language':'lt'}
        source='Prieš pusę keturių ateik. Po pusės vienuolikos išvyk.'
        raw='Come before 3:30. Leave after 10:30.'
        self.assertEqual(b._source_grammar_name_filter(source,raw,['Prieš','Po'],lt),[])
        self.assertEqual(b._source_grammar_name_filter(source+' Aš sutikau Po.',raw,['Po'],lt),['Po'])
        self.assertEqual(b._source_grammar_name_filter('Prieš pusę keturių metų.',raw,['Prieš'],lt),['Prieš'])
        hint=b._lexical_review_hint(source,lt,target='English')
        self.assertTrue(hint.startswith('Source-only clock notation'))
        self.assertIn('Prieš 3:30 ateik. Po 10:30 išvyk.',hint)
        self.assertIn('Po 10:30',b._compact_review_evidence(source,lt,'English'))
        self.assertNotIn('clock notation',b._lexical_review_hint(source,{'source_language_candidates':['lt','lv']},target='English'))

    def test_afrikaans_subject_pronouns_are_not_names(self):
        af={'source_language':'af'}
        self.assertEqual(b._source_grammar_name_filter('Hy kan swem. Sy wil lees.','He can swim. She wants to read.',['Hy','Sy'],af),[])
        self.assertEqual(b._source_grammar_name_filter('Hy kan swem. Ek ken Hy.','He can swim. I know Hy.',['Hy'],af),['Hy'])
        self.assertEqual(b._source_grammar_name_filter('Sy wil lees.','She wants to read.',['Sy'],{'source_language_candidates':['af','nl']}),['Sy'])

    def test_preserve_whole_machine_translation_and_use_other_model(self):
        status,draft,note=self.review([{'status':'draft','draft':self.raw,'note':''}])
        self.assertEqual((status,draft),('draft',self.raw))
        _,prompt=self.client.chat.call_args.args[:2]
        self.assertIn('copy it verbatim',prompt)
        data=json.JSONDecoder().raw_decode(prompt.split('TRANSLATION INPUT:\n',1)[1])[0]
        self.assertEqual(data['machine_draft'],self.raw)
        self.assertEqual(data['source'],self.source)
        self.assertEqual(self.client.chat.call_args.kwargs['triad_role'],'receptionist')
        self.assertIn('not human-verified',note)
    def test_compact_keep_preserves_exact_machine_sentence(self):
        status,draft,note=self.review([{'status':'draft','draft':'KEEP_A','note':''}])
        self.assertEqual((status,draft),('draft',self.raw))
        self.assertIn('KEEP_A',self.client.chat.call_args.args[1])
        self.assertNotIn('KEEP_A',draft)

    def test_compact_selection_cannot_create_or_replace_target_text(self):
        pack=lambda status,draft,note:json.dumps({'status':status,'draft':draft,'note':note})
        options=('Le chat est noir.','Le chat est gris.')
        for choice,expected in [('A',options[0]),('B',options[1]),(options[0],options[0])]:
            self.assertEqual(b._selected_existing_candidate(pack('draft',choice,'chat'),*options),('draft',expected,'chat'))
        self.assertEqual(b._selected_existing_candidate(pack('uncertain','B','I cannot determine it.'),*options)[0],'uncertain')
        for choice in ('C','The cat is black.','A or B'):
            with self.assertRaises(ValueError):b._selected_existing_candidate(pack('draft',choice,'chat'),*options)
        with self.assertRaises(ValueError):b._selected_existing_candidate(pack('draft','A',''),*options)
        self.assertEqual(b._parse_postedit(pack('draft','KEEP_A',''),*options)[1],options[0])
        self.assertEqual(b._parse_postedit(pack('draft','USE_B','gris'),*options)[1],options[1])
        with self.assertRaises(ValueError):b._parse_postedit(pack('draft','USE_B',''),*options)
        with self.assertRaises(ValueError):b._parse_postedit(pack('draft','USE_B','reason'),options[0],None)
        self.assertEqual(b._parse_postedit(pack('draft','Le chat est blanc.','blanc'),*options)[1],'Le chat est blanc.')

    def test_compact_adjudicator_calls_source_checks_before_selecting(self):
        source='The gate must remain closed.'
        raw='Le portail doit rester fermé.'
        proposed='Le portail doit rester ouvert.'
        self.client.chat.return_value=json.dumps({'status':'draft','draft':'A','note':'remain closed, not open.'})
        result=b._adjudicate_edit(self.client,'a','French',source,raw,proposed,None,[],lambda:False)
        self.assertEqual(result[:2],('draft',raw))
        self.assertIn('one uppercase letter A or B ONLY',self.client.chat.call_args.args[1])

    def test_correction_requires_note_and_preserves_sentence_count(self):
        revised=self.raw.replace('tasse rouge','tasse bleue')
        self.receipt['draft']=revised
        status,draft,note=self.review([{'status':'draft','draft':self.raw,'note':''},
                                       {'status':'draft','draft':self.raw,'note':'red means rouge, not bleue'},
                                       {'status':'draft','draft':self.raw,'note':'Source red cup means tasse rouge.'}])
        self.assertEqual((status,draft),('draft',self.raw));self.assertEqual(self.client.chat.call_count,3)
        self.assertIn('red means rouge',note)
    def test_invalid_reviews_keep_original_as_unverified(self):
        status,draft,note=self.review([{'status':'draft','draft':self.raw.split('.')[0]+'.','note':'shortened'},
                                       {'status':'draft','draft':self.raw.replace('Ana','Ava'),'note':'changed name'}])
        self.assertEqual((status,draft),('uncertain',self.raw))
        self.assertIn('uncorrected specialist draft',note)
    def test_general_route_rejects_missing_sentence(self):
        with patch.object(b,'_specialist_receipt',return_value=None),patch.object(b,'_protected_names',return_value=['Ana']):
            self.client.chat.return_value=json.dumps({'status':'draft','draft':self.raw.split('.')[0]+'.','note':''})
            result=b._translate_fragment(self.client,'s','French','line 1',self.source,lambda:False)
            self.assertEqual(result[0],'untranslated')


    def test_incomplete_independent_passage_recovered_per_sentence(self):
        short='Ana a laissé une tasse rouge dans le tiroir.'
        second='Elle n’a pas fermé la porte.'
        output=lambda draft:json.dumps({'status':'draft','draft':draft,'note':''},ensure_ascii=False)
        self.client.chat.side_effect=[output(short),output(short),output(short),output(second)]
        result=b._independent_specialist_draft(self.client,'source','French',self.source,['Ana'],lambda:False)
        self.assertEqual(result,self.raw)
        for call,expected in zip(self.client.chat.call_args_list[-2:],b._aligned_sentences(self.source),strict=True):
            data=json.JSONDecoder().raw_decode(call.args[1].split('TRANSLATION INPUT:\n',1)[1])[0]
            self.assertEqual(data['source'],expected);self.assertEqual(data['parent_source'],self.source)
    def test_paragraph_reviewer_failure_recovers_source_aligned_independent_reviews(self):
        output=lambda draft:json.dumps({'status':'draft','draft':draft,'note':''},ensure_ascii=False)
        sentence1,sentence2=b._aligned_sentences(self.raw)
        self.client.chat.side_effect=[output(sentence1),output(sentence1),output(sentence1),output(sentence2)]
        with patch.object(b,'_protected_names',return_value=['Ana']),patch.object(b,'_independent_specialist_draft',return_value=self.raw):
            status,draft,note=b._review_specialist_draft(self.client,'session','French',self.source,self.receipt,lambda:False)
        self.assertEqual((status,draft),('draft',self.raw))
        self.assertTrue(all(c.kwargs['triad_role']=='receptionist' for c in self.client.chat.call_args_list))
        self.assertIn('source-aligned',note)

    def test_paragraph_disagreement_review_is_aligned_first(self):
        drafts=b._aligned_sentences(self.raw)
        machine=self.raw.replace('rouge','bleue')
        self.receipt['draft']=machine
        self.client.chat.side_effect=[
            json.dumps({'status':'draft','draft':drafts[0],'note':'The source says red, not blue.'},ensure_ascii=False),
            json.dumps({'status':'draft','draft':drafts[0],'note':'The source red cup requires tasse rouge.'},ensure_ascii=False),
            json.dumps({'status':'draft','draft':drafts[1],'note':''},ensure_ascii=False)]
        with patch.object(b,'_protected_names',return_value=['Ana']),patch.object(b,'_independent_specialist_draft',return_value=self.raw):
            result=b._review_specialist_draft(self.client,'session','French',self.source,self.receipt,lambda:False)
        self.assertEqual(result[:2],('draft',self.raw))
        self.assertEqual([c.kwargs['triad_role'] for c in self.client.chat.call_args_list],['receptionist']*3)
        reviewer_calls=[self.client.chat.call_args_list[i] for i in (0,2)]
        for idx,call in enumerate(reviewer_calls):
            payload=json.JSONDecoder().raw_decode(call.args[1].split('TRANSLATION INPUT:\n',1)[1])[0]
            self.assertEqual(payload['source'],b._aligned_sentences(self.source)[idx])
            self.assertEqual(payload['parent_source'],self.source)
            self.assertEqual(payload['sentence_index'],idx)
        self.assertIn('source-aligned',result[2])
    def test_swahili_possessed_kinship_and_clock_are_not_names(self):
        source='Dada yangu anaishi mjini. Kesho kabla ya jioni nitarudi.'
        draft='My sister lives in town. Tomorrow before evening I will return.'
        self.assertEqual(b._source_grammar_name_filter(source,draft,['Dada','Kesho'],{'source_language':'sw'}),[])

    def test_source_alignment_handles_indic_and_urdu_full_stops(self):
        for source in ('पहला वाक्य। दूसरा वाक्य।','پہلا جملہ۔ دوسرا جملہ۔'):
            self.assertEqual(len(b._aligned_sentences(source)),2)
            with self.assertRaises(ValueError):b._check_sentence_coverage(source,'First sentence.')
            b._check_sentence_coverage(source,'First sentence. Second sentence.')
    def test_function_words_are_not_proper_names(self):
        self.assertEqual(b.name_candidates('La ragazza chiama Marta. Il medico trova Rino.'),['Marta','Rino'])
        self.assertEqual(b.name_candidates('The captain meets Jo. A nurse helps Lúcia.'),['Jo','Lúcia'])
    def test_proper_names_use_indices_without_unicode_loss_or_pronoun_capture(self):
        self.client.chat.return_value='{"indices":[2]}'
        src='Zij bracht een doos naar Lúcia. Daarna ging zij weg.'
        self.assertNotIn('Zij',b.name_candidates(src))
        self.assertEqual(b.name_candidates(src),['Lúcia','Daarna'])
        self.client.chat.return_value='{"indices":[1]}'
        self.assertEqual(b._protected_names(self.client,'indices','English',src,lambda:False),['Lúcia'])
        self.client.chat.return_value='{"indices":[3]}'
        self.assertIsNone(b._protected_names(self.client,'indices','English',src,lambda:False))

    def test_uncorroborated_capitalized_words_are_reviewed_not_forced(self):
        src='Warte auf Anna. Der Schlüssel liegt auf dem Tisch.'
        machine='Wait for Anna. The key is on the table.'
        self.assertEqual(b._corroborate_names(src,machine,['Warte','Anna','Schlüssel']),(['Anna'],['Warte','Schlüssel']))
        self.client.chat.return_value=json.dumps({'status':'draft','draft':machine,'note':'Warte is a command; Schlüssel is a common noun.'})
        with patch.object(b,'_protected_names',return_value=['Warte','Anna','Schlüssel']),patch.object(b,'_independent_specialist_draft',return_value=None) as blind:
            result=b._review_specialist_draft(self.client,'s','English',src,{'pair':'de-en','draft':machine,'archive_sha256':'a'*64},lambda:False)
        self.assertEqual(result[:2],('draft',machine))
        self.assertEqual(blind.call_args.args[4],['Anna'])
        self.assertIn('Warte',self.client.chat.call_args.args[1])
        self.assertIn('not human-verified',result[2])

    def test_missing_second_draft_is_not_a_positive_review(self):
        self.client.chat.return_value=json.dumps({'status':'uncertain','draft':self.raw,'note':'Cannot resolve the tense.'})
        with patch.object(b,'_protected_names',return_value=['Ana']),patch.object(b,'_independent_specialist_draft',return_value=None):
            result=b._review_specialist_draft(self.client,'s','French',self.source,self.receipt,lambda:False)
        self.assertEqual(result[0],'uncertain')

    def test_no_blind_draft_can_recover_aligned_reviews_but_not_unexplained_edits(self):
        machine=b._aligned_sentences(self.raw)
        outputs=[{'status':'draft','draft':machine[0].replace('rouge','bleue'),'note':''},
                 {'status':'draft','draft':machine[0],'note':''},
                 {'status':'draft','draft':machine[1],'note':''}]
        self.client.chat.side_effect=[json.dumps(r) for r in outputs]
        result=b._sentence_postedits(self.client,'s','French',self.source,self.raw,None,['Ana'],lambda:False)
        self.assertEqual(result[:2],('draft',self.raw))
        self.assertEqual(self.client.chat.call_count,3)

    def test_unsubstantiated_changed_prohibition_is_rejected_by_adjudication(self):
        source="Do not open the door until Ana returns."
        raw="N’ouvrez pas la porte avant le retour d’Ana."
        degraded="La porte n’a pas été ouverte avant le retour d’Ana."
        self.client.chat.return_value=json.dumps({'status':'draft','draft':raw,'note':'Do not open is a prohibition, not a past report.'})
        status,draft,note=b._adjudicate_edit(self.client,'a','French',source,raw,degraded,None,['Ana'],lambda:False)
        self.assertEqual((status,draft),('draft',raw))
        self.assertEqual(self.client.chat.call_args.kwargs['triad_role'],'receptionist')

    def test_uncorroborated_candidate_cannot_invent_third_translation(self):
        source="Ana returned the blue cup."
        raw="Ana a rendu la tasse bleue."
        changed="Ana a rendu la tasse rouge."
        self.client.chat.return_value=json.dumps({'status':'draft','draft':'Ana came back with a green cup.','note':'Ana returned'})
        status,draft,note=b._adjudicate_edit(self.client,'a','French',source,raw,changed,None,['Ana'],lambda:False)
        self.assertEqual((status,draft),('uncertain',raw))

    def test_adjudication_recovers_missing_source_citation_once(self):
        source="उसने लाल कप वापस किया।"
        raw="She returned the red cup."
        proposed="She gave the red cup back."
        self.client.chat.side_effect=[
            json.dumps({'status':'draft','draft':raw,'note':'The alternatives convey the same action.'}),
            json.dumps({'status':'draft','draft':raw,'note':'वापस किया means returned; both preserve the action.'},ensure_ascii=False)]
        status,draft,note=b._adjudicate_edit(self.client,'a','English',source,raw,proposed,None,[],lambda:False)
        self.assertEqual((status,draft),('draft',raw))
        self.assertEqual(self.client.chat.call_count,2)
        self.assertIn('original script',self.client.chat.call_args.args[1])
        self.assertEqual(self.client.chat.call_args.args[0],'a-source-citation-retry')

    def test_adjudication_retries_choice_conflicting_with_conclusion(self):
        source='The gate must remain closed.'
        raw='Le portail doit rester ouvert.'
        proposed='Le portail doit rester fermé.'
        self.client.chat.side_effect=[
            json.dumps({'status':'draft','draft':'A','note':'Source closed. Therefore, Candidate B is the more faithful translation.'}),
            json.dumps({'status':'draft','draft':'B','note':'The word closed requires fermé.'})]
        self.assertEqual(b._adjudicate_edit(self.client,'a','French',source,raw,proposed,None,[],lambda:False)[:2],('draft',proposed))
        self.assertIn('contradicted the conclusion',self.client.chat.call_args.args[1])

    def test_adjudication_repairs_truncated_json_without_inventing_candidate(self):
        source='The gate must remain closed.'
        raw='Le portail doit rester fermé.'
        proposed='La grille doit rester fermée.'
        self.client.chat.side_effect=['{"status":"draft","draft":',
            json.dumps({'status':'draft','draft':raw,'note':'remain closed is preserved in candidate A.'})]
        self.assertEqual(b._adjudicate_edit(self.client,'a','French',source,raw,proposed,None,[],lambda:False)[:2],('draft',raw))
        self.assertIn('invalid or incomplete',self.client.chat.call_args.args[1])
        self.assertIn('close the single JSON object',self.client.chat.call_args.args[1])

    def test_adjudication_never_retries_explicit_uncertainty(self):
        source="The owner returned the cup."
        raw="Le propriétaire a rendu la tasse."
        proposed="Le propriétaire a repris la tasse."
        self.client.chat.return_value=json.dumps({'status':'uncertain','draft':raw,'note':'I cannot tell.'})
        self.assertEqual(b._adjudicate_edit(self.client,'a','French',source,raw,proposed,None,[],lambda:False)[:2],('uncertain',raw))
        self.assertEqual(self.client.chat.call_count,1)

    def test_adjudication_requires_source_evidence(self):
        self.client.chat.return_value=json.dumps({'status':'draft','draft':self.raw,'note':'Looks fine.'})
        status,draft,note=b._adjudicate_edit(self.client,'a','French',self.source,self.raw.replace('rouge','bleue'),self.raw,None,['Ana'],lambda:False)
        self.assertEqual((status,draft),('uncertain',self.raw))

    def test_shipped_memory_selects_source_language_pair_only(self):
        from deepthort_local.translation_memory import handling_cues
        cases=[('fi','Hän lähtee aamulla.','Finnish hän','Turkish sibling'),
               ('tr','Kardeşim bugün gelir.','Turkish sibling','Finnish hän'),
               ('id','Adiknya membaca.','Adik and adiknya','Italian possessive'),
               ('ko','민수의 동생이 왔다.','Korean personal name','Danish først'),
               ('it','Sua zia arriva.','Italian possessive','Armenian մատիտ'),
               ('hy','Նա մատիտ ունի։','Armenian մատիտ','Finnish hän')]
        for code,source,expected,unrelated in cases:
            with self.subTest(code=code):
                hint=b._lexical_review_hint(source,{'source_language':code},target='English')
                self.assertIn(expected,hint)
                self.assertNotIn(unrelated,hint)
        hint=b._lexical_review_hint('Hän lähtee.',{'source_language_candidates':['fi','sv']},target='English')
        self.assertNotIn('Finnish hän',hint)
        self.assertNotIn('Turkish sibling',hint)
        hint=b._lexical_review_hint('Adiknya membaca.',{'source_language_candidates':['id','ms']},target='English')
        self.assertIn('Adik and adiknya',hint)
        self.assertIn('dust on a physical object',b._lexical_review_hint('The book is dusty.',{'source_language':'en'},target='Arabic'))
        self.assertIn('guest versus friend',b._lexical_review_hint('The guest eats soup.',{'source_language':'en'},target='Fijian'))
        self.assertEqual(len(handling_cues('target.english')),0)

    def test_aligned_review_uses_shipped_handling_and_lexical_memory(self):
        output=lambda draft:json.dumps({'status':'draft','draft':draft,'note':''},ensure_ascii=False)
        self.client.chat.side_effect=[output(s) for s in b._aligned_sentences(self.raw)]
        result=b._sentence_postedits(self.client,'memory','French',self.source,self.raw,self.raw,['Ana'],lambda:False,calendar_receipt=self.receipt)
        self.assertEqual(result[:2],('draft',self.raw))
        prompt=self.client.chat.call_args_list[0].args[1]
        self.assertIn('Reviewed translation handling:',prompt)
        self.assertIn('pull-out drawer',prompt)
        self.assertIn('compact valid JSON',prompt)


    def test_aligned_name_omission_requires_independent_source_grammar(self):
        source='Bäckerei öffnet heute. Die Tür bleibt offen.'
        raw='The bakery opens today. The door stays open.'
        sentences=b._aligned_sentences(raw)
        output=lambda draft,note='':json.dumps({'status':'draft','draft':draft,'note':note},ensure_ascii=False)
        self.client.chat.side_effect=[output(sentences[0]),output(sentences[0],'Bäckerei = ordinary noun : bakery'),output(sentences[1])]
        result=b._sentence_postedits(self.client,'name-fallback','English',source,raw,None,[],lambda:False,disputed_names=['Bäckerei'],calendar_receipt={'pair':'de-en'})
        self.assertEqual(result[:2],('draft',raw))
        self.assertIn('Independent source-grammar name review',result[2])
        self.assertEqual(self.client.chat.call_count,3)
        data=json.JSONDecoder().raw_decode(self.client.chat.call_args_list[1].args[1].split('TRANSLATION INPUT:\n',1)[1])[0]
        self.assertEqual(data['source'],'Bäckerei öffnet heute.')
        self.assertEqual(data['candidate_a'],sentences[0])
        self.assertIsNone(data['candidate_b'])

    def test_aligned_name_omission_does_not_waive_real_name_or_lexical_conflict(self):
        source='Bäckerei öffnet heute. Die Tür bleibt offen.'
        raw='The bakery opens today. The door stays open.'
        sentences=b._aligned_sentences(raw)
        output=lambda draft,note='':json.dumps({'status':'draft','draft':draft,'note':note},ensure_ascii=False)
        self.client.chat.side_effect=[output(sentences[0]),output(sentences[0],'Bäckerei is a name.'),output(sentences[0]),output(sentences[0],'Bäckerei is a name.'),output(sentences[1])]
        result=b._sentence_postedits(self.client,'name-fallback','English',source,raw,None,[],lambda:False,disputed_names=['Bäckerei'],calendar_receipt={'pair':'de-en'})
        self.assertEqual(result[0],'uncertain')
        self.client.reset_mock()
        self.client.chat.side_effect=[output(sentences[0]),output(sentences[0],'Bäckerei = ordinary noun : bakery'),output(sentences[0]),output(sentences[0],'Bäckerei = ordinary noun : bakery'),output(sentences[1])]
        with patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',side_effect=lambda original,*a,**k:['test unresolved fact'] if original.startswith('Bäckerei') else []):
            result=b._sentence_postedits(self.client,'name-fallback','English',source,raw,None,[],lambda:False,disputed_names=['Bäckerei'],calendar_receipt={'pair':'de-en'})
        self.assertEqual(result[0],'uncertain')

    def test_source_clock_evidence_prevents_adjudicator_reversing_correct_candidate(self):
        source='Ons vertrek voor sesuur.'
        wrong='We leave before midnight.'
        faithful='We leave before six.'
        receipt={'pair':'hymt3','source_language_candidates':['af']}
        self.client.chat.side_effect=[
            json.dumps({'status':'draft','draft':'A','note':'sesuur means midnight.'}),
            json.dumps({'status':'draft','draft':'B','note':'voor sesuur means before six.'})]
        self.assertEqual(b._adjudicate_edit(self.client,'clock','English',source,wrong,faithful,faithful,[],lambda:False,calendar_receipt=receipt,force_source_review=True)[:2],('draft',faithful))
        self.assertIn('source lexical evidence',self.client.chat.call_args.args[1])
        self.client.reset_mock()
        self.client.chat.side_effect=None
        self.client.chat.return_value=json.dumps({'status':'draft','draft':'A','note':'sesuur means midnight.'})
        result=b._adjudicate_edit(self.client,'clock','English',source,wrong,faithful,faithful,[],lambda:False,calendar_receipt=receipt,force_source_review=True)
        self.assertEqual(result[:2],('uncertain',faithful))

    def test_icelandic_personal_pronouns_are_not_names_in_finite_clause(self):
        source='Hann má ekki fara. Hún þarf að bíða. Jón kemur seinna.'
        target='He may not go. She needs to wait. Jón arrives later.'
        self.assertEqual(b._source_grammar_name_filter(source,target,['Hann','Hún','Jón'],{'pair':'multilingual','source_language_candidates':['is']}),['Jón'])
        self.assertEqual(b._source_grammar_name_filter('Hann er hér. Ég hitti Hann.','He is here. I met Hann.',['Hann'],{'pair':'multilingual','source_language_candidates':['is']}),['Hann'])

if __name__=='__main__':unittest.main()


