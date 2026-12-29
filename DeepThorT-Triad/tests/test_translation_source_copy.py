import unittest,json
from unittest.mock import Mock,patch
from deepthort_local import book_translation as b,translation_specialist as specialist

class SourceCopyTests(unittest.TestCase):
    def test_substantial_source_clause_in_mixed_output_is_rejected(self):
        source='La porte est fermée. Ne laissez pas les documents dans le couloir.'
        draft='The door is closed. Ne laissez pas les documents dans le couloir.'
        with self.assertRaisesRegex(ValueError,'still untranslated'):
            b._check_source_copy(source,draft,'English',{'source_language':'fr'})
        b._check_source_copy(source,'The door is closed. Do not leave the documents in the corridor.','English',{'source_language':'fr'})

    def test_capitalization_and_punctuation_do_not_disguise_copy(self):
        source='Legen Sie die Bücher wieder ins Regal.'
        with self.assertRaises(ValueError):
            b._check_source_copy(source,'LEGEN SIE DIE BÜCHER WIEDER INS REGAL!','English',{'source_language':'de'})

    def test_names_short_text_and_uncertain_detection_not_rejected(self):
        b._check_source_copy('Ada Lovelace','Ada Lovelace','French',{'source_language':'en'})
        text='The blue door is beside the old stairs.'
        b._check_source_copy(text,text,'English',{'source_language':'en'})
        b._check_source_copy(text,text,'English',{'source_language_candidates':['de','en']})
        with patch.object(specialist,'detect_source_for_app',return_value=None):
            b._check_source_copy(text,text,'German')
        with patch.object(specialist,'detect_source_for_app',return_value='en'):
            with self.assertRaises(ValueError):b._check_source_copy(text,text,'German')

    def test_garbled_obsolete_georgian_is_not_accepted_by_reverse_fluency(self):
        source='Bring the book to the room and wait there.'
        bad='ბთბლთჲრვკარა ვ ჱარგჲპვნა გ გრჲპნთკ, ნჲ ჟვ ჲრგჲპწ გ ფვრგყპრყკ.'
        with self.assertRaisesRegex(ValueError,'obsolete script'):
            b._check_source_copy(source,bad,'Georgian',{'source_language':'en'})
        b._check_source_copy(source,'წაიღეთ წიგნი ოთახში და დაელოდეთ იქ.','Georgian',{'source_language':'en'})
        # One historical form or a supplied historical quotation is not
        # grounds to reject a whole otherwise modern passage.
        b._check_source_copy(source,'წაიღეთ წიგნი ოთახში და დაელოდეთ იქ ჲ.','Georgian',{'source_language':'en'})
        b._check_source_copy('ჲ is an old character',bad,'Georgian',{'source_language':'en'})
    def test_near_english_copy_in_mixed_output(self):
        source='The gardener placed the empty bucket beside the old shed. He returned later.'
        draft='A gardener placed the empty bucket beside the old shed. Gero itzuli zen.'
        with self.assertRaisesRegex(ValueError,'still untranslated'):
            b._check_source_copy(source,draft,'Basque',{'source_language':'en'})
        b._check_source_copy(source,'Lorezainak ontzi hutsa estalpe zaharraren ondoan jarri zuen. Gero itzuli zen.','Basque',{'source_language':'en'})
        b._check_source_copy(source,draft,'English',{'source_language':'en'})
        b._check_source_copy(source,draft,'Basque',{'source_language_candidates':['en','eu']})

    def test_review_cannot_replace_translation_with_original(self):
        source='Ne laissez pas les documents dans le couloir.'
        raw='Do not leave the documents in the corridor.'
        with self.assertRaises(ValueError):
            b._adjudicate_edit(Mock(),'test','English',source,raw,source,source,[],lambda:False,calendar_receipt={'source_language':'fr'})

    def test_blind_draft_retries_when_copied(self):
        source='Ne laissez pas les documents dans le couloir.'
        raw='Do not leave the documents in the corridor.'
        response=lambda draft:json.dumps({'status':'draft','draft':draft,'note':''})
        c=Mock();c.completed_exchange.return_value=None;c.chat.side_effect=[response(source),response(raw)]
        with patch.object(specialist,'detect_source_for_app',return_value='fr'):
            self.assertEqual(b._independent_specialist_draft(c,'test','English',source,[],lambda:False),raw)
            self.assertEqual(c.chat.call_count,2)

    def test_failed_review_routes_to_different_specialist(self):
        source='Ne laissez pas les documents dans le couloir.'
        raw='Do not leave the documents in the corridor.'
        with patch.object(specialist,'detect_source_for_app',return_value='fr'), patch.object(b,'_specialist_receipt',return_value=('draft',source,'copied source')),patch.object(b,'_multilingual_receipt',side_effect=[None,('draft',raw,'reviewed')]):
            result=b._translate_fragment(Mock(),'test','English','part',source,lambda:False)
            self.assertEqual(result[:2],('draft',raw))
            self.assertIn('exact pair uncertain',result[2])

if __name__=='__main__':unittest.main()
