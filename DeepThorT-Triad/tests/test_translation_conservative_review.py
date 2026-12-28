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
        c=Client(['{"names":["Mira"]}',response(blind),response('Mira pose deux tasses bleues près de la porte est.'),response('Elle attend seule.','She requires feminine agreement.')])
        for _ in range(2):
            status,draft,note=_review_specialist_draft(c,'t','French',source,raw,lambda:False)
            self.assertEqual((status,draft),('draft',corrected))
            self.assertIn(sha256(raw['draft'].encode()).hexdigest(),note)
            self.assertIn(sha256(blind.encode()).hexdigest(),note)
            self.assertIn('not human-verified',note)
        self.assertEqual(len(c.calls),4)
        reviews=c.calls[-2:]
        for index,(tag,prompt,kwargs) in enumerate(reviews):
            self.assertIn('specialist-sentence-v4-',tag)
            self.assertIn('combine their correct parts',prompt)
            self.assertIn('direction',prompt)
            evidence=json.loads(prompt.split('TRANSLATION INPUT:\n')[1])
            self.assertEqual(evidence['parent_source'],source)
            self.assertEqual(evidence['sentence_index'],index)
            self.assertEqual(evidence['independent_draft'],['Mira quitte deux cups bleues près de la porte sud-est.','Elle attend seule.'][index])
            self.assertEqual(kwargs['history_rows'],[])
            self.assertEqual(kwargs['triad_role'],'receptionist')
    def test_semantic_uncertainty_not_erased(self):
        raw={'draft':'Le terme est ambigu.','pair':'en-fr','archive_sha256':'f'*64}
        c=Client(['{"names":[]}',response('Le terme est ambigu.'),response('Le terme est ambigu.','Origin unclear','uncertain'),response('Le terme est ambigu.','Origin unclear','uncertain')])
        r=_review_specialist_draft(c,'u','French','The term is ambiguous.',raw,lambda:False)
        self.assertEqual(r[0],'uncertain');self.assertIn('Origin unclear',r[2])
    def test_reverse_discrepancy_is_scoped_to_genuine_native_unit(self):
        from deepthort_local.book_translation import _sentence_postedits
        parts=['Place four chairs beside the northern wall.','Wait here.']
        source=' '.join(parts)
        drafts=['Beka izihlalo eziyisithupha odongeni oluseningizimu.','Linda lapha.']
        reverse=['Place six chairs beside the southern wall.','Wait here.']
        receipt={'pair':'multilingual','source_language_candidates':['en'],
                 'source_sha256':sha256(source.encode()).hexdigest(),
                 'draft':' '.join(drafts),'roundtrip':' '.join(reverse),
                 'aligned_units':[dict(source=a,draft=b,roundtrip=c) for a,b,c in zip(parts,drafts,reverse)]}
        c=Client([response(drafts[0]),response(drafts[0]),response(drafts[1])])
        status,draft,note=_sentence_postedits(c,'scoped','Zulu',source,receipt['draft'],drafts,[],lambda:False,roundtrip=receipt['roundtrip'],calendar_receipt=receipt)
        self.assertEqual((status,draft),('uncertain',receipt['draft']))
        self.assertIn('Sentence 1 could not be reviewed',note)
        self.assertEqual(len(c.calls),3)
        self.assertIn('reverse translation may be wrong',c.calls[0][1])
        self.assertNotIn('reverse translation may be wrong',c.calls[-1][1])
if __name__=='__main__':unittest.main()

