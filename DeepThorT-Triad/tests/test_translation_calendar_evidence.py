import json,unittest
from unittest.mock import Mock,patch
from deepthort_local.translation_calendar_evidence import mentions, conflict, calendar_evidence, review_hint
from deepthort_local import book_translation as b

class CalendarEvidence(unittest.TestCase):
    def test_unicode_and_inflections(self):
        for source,code,day in [('Vendredi','fr','friday'),('nos Fawrth','cy','tuesday'),('星期一','zh','monday'),('ວັນພະຫັດ','lo','thursday'),('kedden','hu','tuesday'),('مِثال','ar',None)]:
            self.assertEqual({r['weekday'] for r in mentions(source,code)},{day} if day else set())
    def test_names_and_abbreviations_not_inferred(self):
        self.assertEqual(mentions('Juma is here','sw'),[])
        self.assertEqual(mentions('mar de France','fr'),[])
        self.assertEqual(mentions('Mondayish','en'),[])
        self.assertIsNone(calendar_evidence('vendredi','English',{'pair':'multilingual','source_language_candidates':['fr','it']}))
    def test_conflict_not_automatic_edit(self):
        receipt={'pair':'en-fr'}
        self.assertTrue(conflict('Come on Friday.','Venez lundi.','French',receipt))
        self.assertFalse(conflict('Come on Friday.','Venez vendredi.','French',receipt))
        self.assertFalse(conflict('Come on Friday.','Venez bientôt.','French',receipt))
        self.assertIn('possible lexical matches',review_hint('Come on Friday.','French',receipt))
    def test_review_retries_weekday_mismatch_and_preserves_provenance(self):
        source='Come on Friday.'; wrong='Venez lundi.'; right='Venez vendredi.'
        c=Mock();c.completed_exchange.return_value=None
        c.chat.side_effect=[json.dumps({'status':'draft','draft':wrong,'note':''}),json.dumps({'status':'draft','draft':right,'note':'Friday means vendredi.'})]
        with patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_independent_specialist_draft',return_value=right):
            result=b._review_specialist_draft(c,'calendar','French',source,{'pair':'en-fr','draft':wrong,'archive_sha256':'0'*64},lambda:False)
        self.assertEqual(result[:2],('draft',right));self.assertIn('not human-verified',result[2]);self.assertEqual(c.chat.call_count,2)
        self.assertIn('weekday candidates differ',c.chat.call_args.args[1]);self.assertIn(source,c.chat.call_args.args[1])
if __name__=='__main__':unittest.main()
