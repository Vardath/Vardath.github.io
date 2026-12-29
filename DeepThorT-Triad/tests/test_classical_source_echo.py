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
