"""Regression checks for distinguishing grammatical and personal gender."""
import json
import unittest
from deepthort_local.book_translation import (
    GENDER_REVIEW_HINT, _adjudicate_edit, _independent_specialist_draft,
    _review_specialist_draft, _sentence_postedits,
)

def response(draft,note='',status='draft'):
    return json.dumps(dict(status=status,draft=draft,note=note))

class Client:
    def __init__(self,responses):
        self.responses=iter(responses)
        self.calls=[]
    def chat(self,tag,prompt,**kwargs):
        self.calls.append((tag,prompt,kwargs))
        return next(self.responses)

class GenderReviewTests(unittest.TestCase):
    def assert_gender_hint(self,prompt):
        self.assertIn(GENDER_REVIEW_HINT,prompt)
        self.assertIn("inanimate nouns",prompt)
        self.assertIn("do not add a person's gender",prompt)

    def test_blind_draft_instructs_target_noun_agreement(self):
        c=Client([response("Le livre est neuf.")])
        self.assertEqual(_independent_specialist_draft(c,'blind','French','The book is new.',[],lambda:False),"Le livre est neuf.")
        self.assert_gender_hint(c.calls[0][1])

    def test_sentence_review_uses_gender_hint_without_weakening_uncertainty(self):
        c=Client([response('La lampe est neuve.','Unresolved reading.','uncertain'),response('La lampe est neuve.','Unresolved reading.','uncertain'),response('Le livre est vieux.')])
        status,_,_=_sentence_postedits(c,'aligned','French','The lamp is new. The book is old.','La lampe est neuve. Le livre est vieux.',['La lampe est neuve.','Le livre est vieux.'],[],lambda:False)
        self.assertEqual(status,'uncertain')
        for _,prompt,_ in c.calls:self.assert_gender_hint(prompt)

    def test_review_and_adjudication_distinguish_grammatical_gender(self):
        raw={'draft':'La lampe est neuve.','pair':'en-fr','archive_sha256':'f'*64}
        c=Client(['{"names":[]}',response('La lampe est neuve.'),response('La lampe est neuve.')])
        self.assertEqual(_review_specialist_draft(c,'review','French','The lamp is new.',raw,lambda:False)[:2],('draft','La lampe est neuve.'))
        self.assert_gender_hint(c.calls[-1][1])
        c=Client([response('La lampe est neuve.',"The source says lamp, not a person.")])
        self.assertEqual(_adjudicate_edit(c,'adjudicate','French','The lamp is new.','La lampe est neuve.','Le lamp est neuf.',None,[],lambda:False)[:2],('draft','La lampe est neuve.'))
        self.assert_gender_hint(c.calls[0][1])
