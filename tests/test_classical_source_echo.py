import json
from unittest import TestCase
from deepthort_local.chat_capabilities import answer_classical_attachment
class ClassicalSourceEcho(TestCase):
    source='Na taṁ mātā pitā kayirā, aññe vāpi ca ñātakā; Sammāpaṇihitaṁ cittaṁ, seyyaso naṁ tato kare.'
    question='Translate this Pali text into English with literal translation.'
    def run_review(self, replies, question=None, source=None):
        calls=[]
        source=source or self.source
        def ask(role,phase,prompt):
            calls.append(phase)
            if phase=='draft':return source
            answer=replies.pop(0)
            return json.dumps({'status':'corrected','answer':answer,'note':''},ensure_ascii=False)
        result=answer_classical_attachment(question or self.question,'source packet',ask,source_records=[{'kind':'text','name':'source.txt','content':source}])
        return result,calls
    def test_source_echo_is_retried(self):
        result,calls=self.run_review([self.source,'A rightly directed mind can benefit you more than parents or other relatives can.'])
        self.assertIn('review-literal-retry',calls)
        self.assertIn('A rightly directed mind',result)
        self.assertNotIn('unverified draft',result)
    def test_repeated_echo_is_not_verified(self):
        result,calls=self.run_review([self.source,self.source.upper().replace(',','').replace(';','').replace('.','')])
        self.assertIn('Independent local review did not complete',result)
        self.assertIn('unverified draft',result)
        self.assertNotIn('**Literal translation**',result)
    def test_short_name_not_rejected(self):
        result,calls=self.run_review(['Caesar'],question='Translate this Latin text into English with literal translation.',source='Caesar')
        self.assertIn('**Literal translation**\nCaesar',result)
        self.assertNotIn('review-literal-retry',calls)

    def test_diacritic_variant_echo_is_rejected(self):
        result,calls=self.run_review([self.source.replace("ṁ","ṃ"),"A rightly directed mind can benefit a person more than their relatives can."])
        self.assertIn("review-literal-retry",calls)
        self.assertNotIn("unverified draft",result)
    def test_gloss_echo_is_retried_and_memory_is_visible(self):
        source="Sabbaṃ aniccaṃ dukkhaṃ hoti."
        question="Translate this Pali text into English with literal translation and word meanings."
        calls=[]
        def ask(role,phase,prompt):
            calls.append((phase,prompt))
            if phase=="draft":return source
            if phase=="review-literal":answer="Everything impermanent is unsatisfactory."
            elif phase=="review-gloss-1":answer={"1":"Sabbaṁ","2":"aniccaṁ","3":"dukkhaṃ","4":"is"}
            else:answer={"1":"everything","2":"impermanent","3":"unsatisfactory","4":"is"}
            return json.dumps({"status":"corrected","answer":answer,"note":""},ensure_ascii=False)
        result=answer_classical_attachment(question,"source packet",ask,source_records=[{"kind":"text","name":"ordinary.txt","content":source}])
        self.assertTrue(any(phase=="review-gloss-1-retry" for phase,_ in calls))
        self.assertTrue(any("Reviewed local translation handling" in prompt for phase,prompt in calls if phase.startswith("review")))
        self.assertIn("impermanent",result)
        self.assertNotIn("unverified draft",result)

    def test_literal_echo_retry_drops_contaminating_draft(self):
        calls=[]
        def ask(role,phase,prompt):
            calls.append((phase,prompt))
            if phase=='draft':return self.source
            answer=self.source if phase=='review-literal' else 'Rightly directed thought is beneficial.'
            return json.dumps({'status':'corrected','answer':answer,'note':''},ensure_ascii=False)
        result=answer_classical_attachment(self.question,'source packet',ask,source_records=[{'kind':'text','name':'source.txt','content':self.source}])
        retry=next(prompt for phase,prompt in calls if phase=='review-literal-retry')
        payload=json.loads(retry.split('\nREVIEW DATA:\n',1)[1])
        self.assertNotIn('first_draft',payload)
        self.assertIn('Rightly directed',result)

    def test_indexed_hebrew_grammar_conflicts_trigger_retry(self):
        for wrong_marker in (True,False):
            with self.subTest(wrong_marker=wrong_marker):
                self._check_indexed_hebrew(wrong_marker)

    def _check_indexed_hebrew(self,wrong_marker):
        source='אֵת הַסֵּפֶר שָׁנִים'
        question='Translate this Hebrew text into English with literal translation and word meanings and interpretation.'
        records=[{'kind':'text','name':'source.txt','content':source}]
        witness={'language':'hebrew','filename':'source.txt','terms':[
            ['אֵת','853','particle direct object marker','accusative object marker'],
            ['הַסֵּפֶר','5612','noun','book'],
            ['שָׁנִים','8141','noun plural','years']]}
        packet='Owner-attached source data:\n'+source+'\n--- END FILE ---\n\n'+json.dumps([witness],ensure_ascii=False)+'\nCurrent owner question (verbatim):\n'+question
        calls=[]
        def ask(role,phase,prompt):
            calls.append((phase,prompt))
            if phase=='draft':return 'The book, years.'
            if phase=='review-literal':answer='The book, years.'
            elif phase=='review-gloss-1':answer={'1':'to the book' if wrong_marker else 'direct object marker','2':'book','3':'eighty'}
            elif phase=='review-gloss-1-retry':answer={'1':'direct object marker','2':'the book','3':'years'}
            else:answer='The fragment includes an object and a duration.'
            return json.dumps({'status':'corrected','answer':answer,'note':''})
        result=answer_classical_attachment(question,packet,ask,source_records=records)
        self.assertIn('direct object marker',result)
        self.assertNotIn('eighty',result)
        retry=next(prompt for phase,prompt in calls if phase=='review-gloss-1-retry')
        self.assertIn('Exact indexed direct-object marker' if wrong_marker else 'Exact indexed time-unit noun',retry)
        interpretation=next(prompt for phase,prompt in calls if phase=='review-interpretation')
        self.assertIn('prior_literal_candidate_for_cross_check',interpretation)
        self.assertIn('Do not invent people, ancestry',interpretation)

    def test_interpretation_echo_retry_drops_literal_and_focuses_analysis(self):
        calls=[]
        literal='A kind action benefits both people.'
        question='Translate this Pali text into English with literal translation and interpretation.'
        def ask(role,phase,prompt):
            calls.append((phase,prompt))
            if phase=='draft':return literal
            answer='The passage links compassion with mutual benefit.' if phase.endswith('-retry') else literal
            return json.dumps({'status':'corrected','answer':answer,'note':''})
        result=answer_classical_attachment(question,'source packet',ask,source_records=[{'kind':'text','name':'source.txt','content':self.source}])
        retry=next(prompt for phase,prompt in calls if phase=='review-interpretation-retry')
        self.assertNotIn('prior_literal_candidate_for_cross_check',retry)
        self.assertIn('Do not give another translation',retry)
        self.assertIn('mutual benefit',result)
        self.assertNotIn('unverified draft',result)

    def test_uncertain_analysis_retry_preserves_uncertainty(self):
        calls=[]
        question='Translate this Pali text into English with literal translation and interpretation.'
        def ask(role,phase,prompt):
            calls.append((phase,prompt))
            if phase=='draft':return 'A kind action benefits both people.'
            if phase=='review-literal':status,answer='corrected','A kind action benefits both people.'
            else:status,answer='uncertain','The relationship is unclear.'
            return json.dumps({'status':status,'answer':answer,'note':'Missing evidence.'})
        result=answer_classical_attachment(question,'source packet',ask,source_records=[{'kind':'text','name':'source.txt','content':self.source}])
        retry=next(prompt for phase,prompt in calls if phase=='review-interpretation-retry')
        self.assertIn('Do not invent facts',retry)
        self.assertIn('Unresolved local review',result)
