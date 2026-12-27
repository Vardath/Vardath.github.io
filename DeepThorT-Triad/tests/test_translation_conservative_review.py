import json
import unittest
from hashlib import sha256
from deepthort_local.book_translation import _review_specialist_draft

class Client:
    def __init__(self, responses):
        self.responses=iter(responses);self.calls=[];self.cache={}
    def completed_exchange(self,tag,prompt):
        return self.cache.get((tag,prompt))
    def chat(self,tag,prompt,**kwargs):
        self.calls.append((tag,prompt,kwargs))
        response=next(self.responses);self.cache[(tag,prompt)]=response;return response

def response(draft,note='',status='draft'):
    return json.dumps(dict(status=status,draft=draft,note=note))

class ReviewTests(unittest.TestCase):
    def test_conservative_hybrid_uses_both_drafts_and_preserves_provenance(self):
        source='Mira places two blue cups beside the east door. She waits alone.'
        raw={'draft':'Mira pose deux tasses bleues près de la porte est. Elle attend seul.', 'pair':'en-fr','archive_sha256':'a'*64}
        blind='Mira quitte deux cups bleues près de la porte sud-est. Elle attend seule.'
        corrected='Mira pose deux tasses bleues près de la porte est. Elle attend seule.'
        c=Client(['{"names":["Mira"]}',response(blind),response(corrected)])
        for _ in range(2):
            status,draft,note=_review_specialist_draft(c,'t','French',source,raw,lambda:False)
            self.assertEqual((status,draft),('draft',corrected))
            self.assertIn(sha256(raw['draft'].encode()).hexdigest(),note)
            self.assertIn(sha256(blind.encode()).hexdigest(),note)
            self.assertIn('not human-verified',note)
        self.assertEqual(len(c.calls),3)
        tag,prompt,kwargs=c.calls[-1]
        self.assertIn('specialist-postedit-v3-',tag)
        self.assertIn('Retain every faithful and idiomatic phrase',prompt)
        self.assertIn('Combine the correct parts of both candidates',prompt)
        self.assertIn('never introduce a more specific direction',prompt)
        self.assertEqual(json.loads(prompt.split('TRANSLATION INPUT:\n')[1])['independent_draft'],blind)
        self.assertEqual(kwargs['history_rows'],[])
    def test_semantic_uncertainty_not_erased(self):
        raw={'draft':'Le terme est ambigu.','pair':'en-fr','archive_sha256':'f'*64}
        c=Client(['{"names":[]}',response('Le terme est ambigu.'),response('Le terme est ambigu.','Origin unclear','uncertain')])
        r=_review_specialist_draft(c,'u','French','The term is ambiguous.',raw,lambda:False)
        self.assertEqual(r[0],'uncertain');self.assertIn('Origin unclear',r[2])
if __name__=='__main__':unittest.main()
