import unittest,json
from unittest.mock import patch
from deepthort_local.book_translation import target_language,_review_specialist_draft,_protected_names

class Expansion(unittest.TestCase):
    def test_names_have_unambiguous_ids(self):
        class Client:
            def chat(self,tag,prompt,**kwargs):
                assert '"1": "Às"' in prompt and '"2": "João"' in prompt
                return '{"indices":[2]}'
        self.assertEqual(_protected_names(Client(),"session","English","Às oito, João chegou.",lambda:False),["João"])
    def test_supported_target_aliases(self):
        for user,expected in (('Yoruba','Yoruba'),('Thai','Thai'),('Punjabi (Gurmukhi)','Punjabi (Gurmukhi)'),('Brazilian Portuguese','Portuguese (Brazil)'),('Norwegian (Bokmål)','Norwegian (Bokmål)'),('Classical Chinese','Classical Chinese')):
            with self.subTest(user=user):self.assertEqual(target_language('Translate this book into '+user),expected)
        for command in ('Translate this book to Thai and upload it','Translate this book to Thai then delete it','Translate this book into something unknown'):
            with self.assertRaises(ValueError): target_language(command)
    def test_uncertainty_triggers_source_based_recheck(self):
        source='La serrure est fermée.'; candidate='The lock is closed.'
        class Client:
            def __init__(self):self.calls=[]
            def chat(self,tag,prompt,**kwargs):
                self.calls.append((tag,prompt))
                if len(self.calls)==1:return json.dumps(dict(status='uncertain',draft=candidate,note='Uncertain sense of closed.'))
                return json.dumps(dict(status='draft',draft='The lock is locked.',note='The source refers to the closed lock.'))
        c=Client()
        with patch('deepthort_local.book_translation._protected_names',return_value=[]),patch('deepthort_local.book_translation._independent_specialist_draft',return_value='The lock is locked.'):
            result=_review_specialist_draft(c,'session','English',source,dict(draft=candidate,pair='fr-en',archive_sha256='x'*64),lambda:False)
        self.assertEqual(result[0],'draft')
        self.assertEqual(len(c.calls),2)
        self.assertIn('Re-examine only the prior review concern',c.calls[1][1])
    def test_real_uncertainty_is_retained(self):
        source='La serrure est fermée.'
        class Client:
            def chat(self,*args,**kwargs):return json.dumps(dict(status='uncertain',draft='The lock is closed.',note='Meaning unresolved.'))
        with patch('deepthort_local.book_translation._protected_names',return_value=[]),patch('deepthort_local.book_translation._independent_specialist_draft',return_value='The lock is locked.'):
            result=_review_specialist_draft(Client(),'session','English',source,dict(draft='The lock is closed.',pair='fr-en',archive_sha256='x'*64),lambda:False)
        self.assertEqual(result[0],'uncertain')
        self.assertIn('Meaning unresolved',result[2])
if __name__=='__main__': unittest.main()
