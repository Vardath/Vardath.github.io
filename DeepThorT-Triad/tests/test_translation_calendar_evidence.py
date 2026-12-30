import unittest
from deepthort_local.translation_calendar_evidence import clock_mentions,conflict,review_hint
class CalendarEvidenceTests(unittest.TestCase):
    def test_swahili_sunrise_relative_clock(self):
        from deepthort_local.translation_calendar_evidence import clock_relation_mentions
        for phrase,want in [('saa mbili asubuhi','08:00'),('saa saba mchana','13:00'),('saa kumi na mbili jioni','18:00'),('saa tano usiku','23:00'),('saa sita usiku','00:00'),('saa kumi na moja alfajiri','05:00'),('saa tatu na nusu asubuhi','09:30')]:
            with self.subTest(phrase=phrase):
                self.assertEqual(clock_relation_mentions(phrase,'sw')[0]['clock_24h'],want)
        self.assertEqual(clock_relation_mentions('nilikaa saa sita','sw'),[])
        receipt={'pair':'sw-en'}
        self.assertTrue(conflict('Rudi kabla ya saa sita mchana.','Return before six in the afternoon.','English',receipt))
        self.assertFalse(conflict('Rudi kabla ya saa sita mchana.','Return before noon.','English',receipt))
        self.assertIn('13:00',review_hint('Fika baada ya saa saba mchana.','English',receipt))

    def test_normalize_source_clock_relations_without_inventing_daypart(self):
        from deepthort_local.translation_calendar_evidence import normalize_specialist_source,normalized_source_identity
        cases=[
            ('af','Kom voor halfvyf. Wag ná halftien.','Kom voor 4:30. Wag ná 9:30.'),
            ('lt','Prieš pusę penkių ateik. Po pusės devynių grįžk.','Prieš 4:30 ateik. Po 8:30 grįžk.'),
            ('sw','Fika baada ya saa saba mchana. Ondoka kabla ya saa kumi jioni.','Fika baada ya 13:00 mchana. Ondoka kabla ya 16:00 jioni.'),
        ]
        # Avoid confusing afternoon and evening conventions: saa kumi jioni
        # is 16:00 by the existing explicit daypart parser.
        for code,source,expected in cases:
            with self.subTest(code=code):
                self.assertEqual(normalize_specialist_source(source,code,'en'),expected)
                self.assertEqual(normalized_source_identity(source,code,'en')['normalized_source_sha256'],
                                 __import__('hashlib').sha256(expected.encode()).hexdigest())
                self.assertEqual(normalize_specialist_source(source,code,'fr'),source)
        for code,source in [('af','Die woord "voor halfvyf".'),('lt','Prieš pusę penkių metų.'),('sw','Nilikaa saa sita.'),('sw','Neno baada ya saa saba mchana.')]:
            self.assertEqual(normalize_specialist_source(source,code,'en'),source)

    def test_afrikaans_joined_whole_hours_preserve_time_and_mandatory_deadline(self):
        from deepthort_local.translation_calendar_evidence import normalize_specialist_source
        r={'source_language':'af'}
        self.assertEqual(normalize_specialist_source('Lees dit voor negeuur.','af','en'),'Lees dit voor 9:00.')
        self.assertEqual(normalize_specialist_source('Ons vertrek ná twintiguur.','af','en'),'Ons vertrek ná 20:00.')
        self.assertEqual(normalize_specialist_source('Dit duur drie uur.','af','en'),'Dit duur drie uur.')
        self.assertFalse(conflict('Jy moet die hek voor negeuur sluit.','You must close the gate before nine.','English',r))
        self.assertTrue(conflict('Jy moet die hek voor negeuur sluit.','You must close the gate by nine.','English',r))
        self.assertFalse(conflict('Ons kom voor negeuur.','We will arrive by nine.','English',r))

    def test_swahili_normalization_preserves_explicit_dayparts(self):
        from deepthort_local.translation_calendar_evidence import normalize_specialist_source
        for phrase,expected in [
            ('kabla ya saa nne asubuhi','kabla ya 10:00 asubuhi'),
            ('baada ya saa sita mchana','baada ya 12:00 mchana'),
            ('hadi saa kumi na mbili jioni','hadi 18:00 jioni'),
            ('mpaka saa tano usiku','mpaka 23:00 usiku'),
            ('kabla ya saa kumi na moja alfajiri','kabla ya 05:00 alfajiri'),
            ('baada ya saa tatu na nusu asubuhi','baada ya 09:30 asubuhi'),
        ]:
            with self.subTest(phrase=phrase):
                self.assertEqual(normalize_specialist_source('Subiri '+phrase+'.','sw','en'),
                                 'Subiri '+expected+'.')

    def test_normalize_thai_explicit_daypart_at_clause_boundary(self):
        from deepthort_local.translation_calendar_evidence import normalize_specialist_source,normalized_source_identity
        source='รอที่บ้าน ก่อนห้าโมงเย็น กลับหลังสองทุ่ม'
        # Only the first relation is at a genuine whitespace boundary; fused
        # text is left intact rather than risking a changed grammatical scope.
        expected='รอที่บ้าน ก่อนเวลา 17:00 น. กลับหลังสองทุ่ม'
        self.assertEqual(normalize_specialist_source(source,'th','en'),expected)
        self.assertEqual(normalized_source_identity(source,'th','en')['normalized_source_sha256'],
                         __import__('hashlib').sha256(expected.encode()).hexdigest())
        self.assertEqual(normalize_specialist_source('หลังสองทุ่มครึ่ง ไปตลาด','th','en'),
                         'หลังเวลา 20:30 น. ไปตลาด')
        self.assertEqual(normalize_specialist_source('หลังบ่ายสามโมงให้โทรมา','th','en'),
                         'หลังเวลา 15:00 น. ให้โทรมา')
        for text in ['ก่อนตีสามคน','วันก่อนห้าโมงเย็น','หลังหกโมงเย็นสิบห้านาที',
                     'คำว่า หลังสองทุ่ม หมายถึงอะไร','"หลังสองทุ่ม"','ก่อนเจ็ดโมงเช้า 15 นาที']:
            self.assertEqual(normalize_specialist_source(text,'th','en'),text)
        self.assertEqual(normalize_specialist_source(source,'th','fr'),source)

    def test_half_before(self):
        for source,code,want in [('um halb neun','de','8:30'),('klokken halv fem','nb','4:30'),('klokken halv syv','da','6:30'),('klockan halv tio','sv','9:30')]:
            with self.subTest(source=source):self.assertEqual(clock_mentions(source,code)[0]['clock_modulo_12'],want)
    def test_explicit_minutes_and_wrong_clock(self):
        source='Treffen Sie uns um halb sechs, nicht um sechs Uhr zwanzig.'
        receipt={'pair':'de-en'}
        self.assertFalse(conflict(source,'Meet us at 5:30, not at 6:20.','English',receipt))
        self.assertTrue(conflict(source,'Meet us at half past six, not at six twenty.','English',receipt))
        self.assertIn('5:30',review_hint(source,'English',receipt))
    def test_date_omission_in_clear_context(self):
        receipt={'pair':'en-fr'}
        self.assertTrue(conflict('Return it by Tuesday.','Veuillez le rendre.','French',receipt))
        self.assertFalse(conflict('Return it by Tuesday.','Rendez-le avant mardi.','French',receipt))
        self.assertFalse(conflict('Tuesday is my cat.','Mon chat est ici.','French',receipt))
    def test_no_identifier_or_bare_number(self):
        self.assertEqual(clock_mentions('Invoice 18.30, model twelve, number 6','en'),[])
        self.assertEqual(clock_mentions('halb zehn','de'),[])
    def test_only_after_qualifier_hint(self):
        hint=review_hint('Beginnen Sie erst wenn der Motor stillsteht.','English',{'pair':'de-en'})
        self.assertIn('only after/not until',hint)
        self.assertIn('"restrictive_temporal_qualifier": true',hint)

    def test_japanese_explicit_quantity_restriction(self):
        source='印刷する前に、最初の四ページだけ確認して。'
        receipt={'pair':'ja-en'}
        self.assertTrue(conflict(source,'Check the first four pages before printing.','English',receipt))
        self.assertFalse(conflict(source,'Check only the first four pages before printing.','English',receipt))
        self.assertIn('四ページだけ',review_hint(source,'English',receipt))
    def test_restriction_equivalents_in_french_and_german(self):
        source='リンゴを六つだけ取って。'
        self.assertFalse(conflict(source,"Ne prenez que six pommes.",'French',{'pair':'ja-fr'}))
        self.assertFalse(conflict(source,'Nehmen Sie lediglich sechs Äpfel.','German',{'pair':'ja-de'}))
        self.assertTrue(conflict(source,'Prenez six pommes.','French',{'pair':'ja-fr'}))
    def test_chinese_classifier_is_not_restriction(self):
        receipt={'pair':'zh-en'}
        self.assertFalse(conflict('三只猫在窗口睡觉。','Three cats sleep by the window.','English',receipt))
        self.assertFalse(conflict('只要你来，我就等。','As long as you come, I will wait.','English',receipt))
        self.assertTrue(conflict('请只检查文件的第三页。','Please check page three of the document.','English',receipt))
        self.assertFalse(conflict('请只检查文件的第三页。','Please check only page three of the document.','English',receipt))
    def test_no_restriction_from_japanese_extent_or_not_only(self):
        receipt={'pair':'ja-en'}
        self.assertFalse(conflict('できるだけ早く来てください。','Come as soon as possible.','English',receipt))
        self.assertFalse(conflict('二冊だけでなく三冊も読んだ。','I read not two but three books.','English',receipt))

    def test_inclusive_threshold_source_evidence(self):
        source='温度が四十度以上になったら、電源を切る。'
        self.assertIn('inclusive_lower',review_hint(source,'English',{'pair':'ja-en'}))
        self.assertTrue(conflict(source,'Turn off the power if the temperature rises above 40 degrees.','English',{'pair':'ja-en'}))
        self.assertFalse(conflict(source,'Turn off the power when the temperature reaches 40 degrees or above.','English',{'pair':'ja-en'}))
    def test_exclusive_threshold_rejects_inclusive(self):
        source='温度が十度未満になったら、窓を閉める。'
        self.assertTrue(conflict(source,'Close the window at most 10 degrees.','English',{'pair':'ja-en'}))
        self.assertFalse(conflict(source,'Close the window below 10 degrees.','English',{'pair':'ja-en'}))
    def test_threshold_avoids_unrelated_quantity_and_multiple_hints(self):
        self.assertFalse(conflict('十度の角度を測る。','Measure an angle of ten degrees.','English',{'pair':'ja-en'}))
        self.assertFalse(conflict('At least two boxes and at most four books.','Mindestens zwei Kisten und höchstens vier Bücher.','German',{'pair':'en-de'}))

        self.assertFalse(conflict('温度が四十度以上になったら、二時間以上待つこと。','At 40 degrees or above, wait over two hours.','English',{'pair':'ja-en'}))
        self.assertFalse(conflict('At least 20 minutes when the price is over 3 dollars.','Mindestens 20 Minuten bei einem Preis über 3 Dollar.','German',{'pair':'en-de'}))

    def test_neural_receipts_retain_source_calendar_evidence(self):
        for pair in ('hymt3','translategemma','multilingual'):
            receipt={'pair':pair,'source_language_candidates':['zh']}
            self.assertTrue(conflict('下周我们开会。','We will have an upcoming meeting.','English',receipt))
            self.assertFalse(conflict('下周我们开会。','We will meet next week.','English',receipt))
            self.assertFalse(conflict('下周我们开会。','We will meet the following week.','English',receipt))
            self.assertFalse(conflict('下周我们开会。','We will meet soon.','English',{'pair':pair,'source_language_candidates':['zh','ja']}))
        self.assertTrue(conflict('Meet him next Monday.','Rencontrez-le la semaine prochaine.','French',{'pair':'hymt3','source_language_candidates':['en']}))
        self.assertFalse(conflict('Meet him next Monday.','Rencontrez-le lundi prochain.','French',{'pair':'hymt3','source_language_candidates':['en']}))

    def test_relative_specific_day_is_not_required_to_say_week(self):
        r={'pair':'hymt3','source_language_candidates':['zh']}
        src='我下周三要去车站，上周五已经订票。'
        self.assertFalse(conflict(src,'I must go to the station next Wednesday; I booked the ticket last Friday.','English',r))
        self.assertTrue(conflict(src,'I must go to the station Wednesday; I booked the ticket last Friday.','English',r))
        self.assertTrue(conflict(src,'I must go to the station next Friday; I booked the ticket last Wednesday.','English',r))
        self.assertTrue(conflict('下周我们开会。','We meet next Monday.','English',r))

    def test_relative_weekday_cross_language(self):
        r={'pair':'hymt3','source_language_candidates':['en']}
        self.assertFalse(conflict('They will visit next Tuesday.','Ils viendront mardi prochain.','French',r))
        self.assertTrue(conflict('They will visit next Tuesday.','Ils viendront mardi dernier.','French',r))
        self.assertTrue(conflict('They will visit next Tuesday.','Ils viendront mardi.','French',r))

    def test_explicit_restrictive_time_is_not_plain_sequence(self):
        r={'pair':'hymt3','source_language_candidates':['en']}
        src='She entered only after the rain stopped.'
        self.assertTrue(conflict(src,'雨がやんでから入った。','Japanese',r))
        self.assertFalse(conflict(src,'雨がやんで初めて彼女は入った。','Japanese',r))
        self.assertFalse(conflict('She entered after the rain stopped.','雨がやんでから入った。','Japanese',r))
        self.assertFalse(conflict(src,"Elle n’est entrée qu’après la fin de la pluie.",'French',r))
    def test_that_time_is_not_this_time(self):
        r={'pair':'hymt3','source_language_candidates':['en']}
        self.assertTrue(conflict('He returned that evening.','Il est revenu ce soir.','French',r))
        self.assertFalse(conflict('He returned that evening.','Il est revenu ce soir-là.','French',r))
        self.assertFalse(conflict('He returned this evening.','Il est revenu ce soir.','French',r))
        f={'pair':'hymt3','source_language_candidates':['fr']}
        self.assertTrue(conflict('Il est arrivé ce jour-là.','He arrived this day.','English',f))
        self.assertFalse(conflict('Il est arrivé ce jour-là.','He arrived that day.','English',f))

    def test_actual_receipt_reverse_discrepancy_not_automatic_translation(self):
        from hashlib import sha256
        from deepthort_local.translation_calendar_evidence import roundtrip_fact_diagnostics,review_hint
        source='Place four chairs beside the northern wall.'
        receipt={'pair':'multilingual','source_language_candidates':['en'],
            'source_sha256':sha256(source.encode()).hexdigest(),
            'roundtrip':'Place six chairs beside the southern wall.','draft':'native draft'}
        evidence=roundtrip_fact_diagnostics(source,receipt)
        self.assertEqual(evidence['cardinal_candidates']['source'][0]['value'],4)
        self.assertEqual(evidence['cardinal_candidates']['reverse_diagnostic'][0]['value'],6)
        self.assertEqual(evidence['compass_adjectives']['source'][0]['direction'],'north')
        self.assertIn('reverse translation may be wrong',review_hint(source,'Zulu',receipt))
        self.assertTrue(conflict(source,'native draft','Zulu',receipt))
        # Never apply a raw draft's reverse translation to a changed draft
        # or a different source sentence.
        self.assertFalse(conflict(source,'edited candidate','Zulu',receipt))
        self.assertFalse(roundtrip_fact_diagnostics('Other source.',receipt))
        self.assertFalse(roundtrip_fact_diagnostics(source,{**receipt,'source_language_candidates':['en','de']}))
    def test_reverse_fact_diagnostics_conservative_no_composite_numbers(self):
        from hashlib import sha256
        from deepthort_local.translation_calendar_evidence import roundtrip_fact_diagnostics
        source='The display says twenty three.'
        r={'pair':'multilingual','source_language_candidates':['en'],
           'source_sha256':sha256(source.encode()).hexdigest(),'roundtrip':'The display says 7.'}
        self.assertEqual(roundtrip_fact_diagnostics(source,r),{})
        source='They placed seven chairs at the southern end.'
        r={**r,'source_sha256':sha256(source.encode()).hexdigest(),'roundtrip':'They positioned 7 chairs at the southern end.'}
        self.assertEqual(roundtrip_fact_diagnostics(source,r),{})

    def test_finnish_temporal_restriction_kept(self):
        r={'pair':'hymt3','source_language_candidates':['fi']}
        src='Hän palaa vasta perjantaina.'
        self.assertTrue(conflict(src,'They will return on Friday.','English',r))
        self.assertFalse(conflict(src,'They will not return until Friday.','English',r))
        self.assertFalse(conflict(src,'They will return only Friday.','English',r))
        self.assertFalse(conflict('Hän palaa perjantaina.','They will return on Friday.','English',r))

    def test_reverse_gender_diagnostic_is_source_bound_and_conservative(self):
        from hashlib import sha256
        from deepthort_local.translation_calendar_evidence import roundtrip_fact_diagnostics
        source='She carried a blue basket into the hall.'
        r={'pair':'hymt3','source_language_candidates':['en'],'source_sha256':sha256(source.encode()).hexdigest(),'draft':'native draft','roundtrip':'He took a blue basket into the hall.'}
        self.assertIn('explicit_personal_subject_pronouns',roundtrip_fact_diagnostics(source,r))
        self.assertTrue(conflict(source,'native draft','Japanese',r))
        self.assertFalse(conflict(source,'edited draft','Japanese',r))
        self.assertFalse(roundtrip_fact_diagnostics(source,{**r,'roundtrip':'The person carried a blue basket into the hall.'}))
        self.assertFalse(roundtrip_fact_diagnostics(source,{**r,'roundtrip':'She carried the blue basket while he waited.'}))


    def test_explicit_written_clocks_preserve_daypart_and_intervals(self):
        from deepthort_local.translation_calendar_evidence import explicit_english_clocks,normalize_specialist_source
        source='Leave at twenty-five past six in the evening. Arrive fifteen minutes earlier.'
        self.assertEqual(explicit_english_clocks(source)[0]['clock_24h'],'18:25')
        self.assertEqual(normalize_specialist_source(source,'en','km'),'Leave at 18:25. Arrive fifteen minutes earlier.')
        for phrase,wanted in [('at a quarter to ten in the morning','09:45'),('by half past four in the afternoon','16:30'),('At eight in the morning','08:00')]:
            with self.subTest(phrase=phrase):
                self.assertEqual(explicit_english_clocks(phrase)[0]['clock_24h'],wanted)
        for text in ['At twelve in the morning.', 'The phrase "at seven in the evening" has six words.', 'Meet at eight thirty.', 'At 3 p.m. we meet.', 'The number is twenty past seven.']:
            self.assertEqual(normalize_specialist_source(text,'en','km'),text)
        self.assertEqual(normalize_specialist_source(source,'en','fr'),source)
        self.assertEqual(normalize_specialist_source(source,'de','km'),source)
        self.assertIn('18:25',review_hint(source,'Khmer',{'pair':'hymt3','source_language_candidates':['en']}))

    def test_24h_diagnostics_preserve_original_receipt_scope(self):
        from hashlib import sha256
        from deepthort_local.translation_calendar_evidence import roundtrip_fact_diagnostics
        source='Leave at half past four in the afternoon.'
        r={'pair':'hymt3','source_language_candidates':['en'],'source_sha256':sha256(source.encode()).hexdigest(),
           'draft':'raw draft','roundtrip':'Leave at half past four in the morning.'}
        self.assertIn('explicit_24h_clock_values',roundtrip_fact_diagnostics(source,r))
        self.assertTrue(conflict(source,'raw draft','Khmer',r))
        self.assertFalse(roundtrip_fact_diagnostics(source,{**r,'roundtrip':'Leave at 16:30.'}))
        self.assertFalse(roundtrip_fact_diagnostics('Another input.',r))
        self.assertFalse(conflict(source,'edited candidate','Khmer',r))
        self.assertTrue(conflict(source,'ចេញនៅម៉ោង១៧:៣០។','Khmer',r))
        self.assertFalse(conflict(source,'ចេញនៅម៉ោង១៦:៣០។','Khmer',r))

    def test_clock_relations_from_real_grammar(self):
        for source,code,good,bad in [
            ('Kom asseblief voor seweuur terug.','af','Please come back before seven.','Please come back before midnight.'),
            ('Ons moet die hek ná tienuur sluit.','af',"We must close the gate after ten o'clock.",'We must close the gate at ten.'),
            ('Skilið bókinni fyrir klukkan fjögur.','is','Return the book before four.','Return the book at four.'),
            ('Við komum eftir klukkan níu.','is','We will arrive after nine.','We will arrive before nine.'),
            ('Fundurinn hefst klukkan 14:15.','is','The meeting starts at 14:15.','The meeting starts at 14:50.'),
        ]:
            with self.subTest(source=source):
                r={'pair':'hymt3','source_language_candidates':[code]}
                self.assertFalse(conflict(source,good,'English',r))
                self.assertTrue(conflict(source,bad,'English',r))
                self.assertIn('source_clock_relations',review_hint(source,'English',r))
    def test_afrikaans_half_hour_preserves_time(self):
        for source,good,bad in [
            ('Kom om halfvyf.', 'Come at 4:30.', 'Come at half five.'),
            ('Vertrek voor halfeen.', 'Leave before 12:30.', 'Leave before half past one.'),
            ('Ons eet ná halfsewe.', 'We eat after half past six.', 'We eat after 7:30.'),
        ]:
            r={'pair':'hymt3','source_language_candidates':['af']}
            self.assertFalse(conflict(source,good,'English',r))
            self.assertTrue(conflict(source,bad,'English',r))
            self.assertIn('source_clock_relations',review_hint(source,'English',r))
        self.assertFalse(conflict('Ek eet ' + 'n' + ' halwe appel.', 'I eat half an apple.', 'English',r))
    def test_polish_inflected_explicit_weekdays(self):
        r={'pair':'hymt3','source_language_candidates':['pl']}
        for source,good,bad in [
            ('Przed piątkiem zamknij drzwi.', 'Close the door before Friday.', 'Close the door before the table.'),
            ('Po sobocie zadzwoń.', 'Call after Saturday.', 'Call after Thursday.'),
            ('Przyjdź przed środą.', 'Come before Wednesday.', 'Come early.'),
        ]:
            self.assertFalse(conflict(source,good,'English',r))
            self.assertTrue(conflict(source,bad,'English',r))
    def test_clock_relations_do_not_mistake_durations_or_multiple_clocks(self):
        r={'pair':'af-en'}
        self.assertFalse(conflict('Ons wag vir agt uur.','We wait for eight hours.','English',r))
        self.assertFalse(conflict('Ons werk om seweuur en om tienuur.','We work at seven and ten.','English',r))
        self.assertFalse(conflict('Hy mag nie voor twaalfuur eet nie.','He must not eat until noon.','English',r))
        self.assertFalse(conflict('Ons kom voor seweuur.','We will arrive by seven.','English',r))

    def test_thai_explicit_clock_preserves_daypart_and_relations(self):
        from deepthort_local.translation_calendar_evidence import clock_relation_mentions
        r={'pair':'hymt3','source_language_candidates':['th']}
        for source,good,bad,clock in [
            ('ต้องกลับก่อนบ่ายสองโมง','Return before 2 p.m.','Return before 2 a.m.','14:00'),
            ('ปิดประตูหลังหกโมงเย็น','Close the door after 6 p.m.','Close the door before 6 p.m.','18:00'),
            ('พบกันเวลาเก้าโมงเช้า','Meet at 9 a.m.','Meet at 9 p.m.','09:00'),
            ('เราออกเดินทางก่อนตีสี่','We depart before 4 a.m.','We depart before 5 a.m.','04:00'),
            ('เริ่มเวลาเป้าหมายสองทุ่มครึ่ง','Start at 8:30 p.m.','Start at 8:15 p.m.','20:30'),
        ]:
            with self.subTest(source=source):
                self.assertEqual(clock_relation_mentions(source,'th')[0]['clock_24h'],clock)
                self.assertFalse(conflict(source,good,'English',r))
                self.assertTrue(conflict(source,bad,'English',r))
                self.assertIn(clock,review_hint(source,'English',r))
        self.assertFalse(clock_relation_mentions('ตีสามครั้ง','th'))

    def test_explicit_daypart_cannot_be_removed_by_hyphenated_clock(self):
        r={'pair':'hymt3','source_language_candidates':['th']}
        source='พบกันหลังสองทุ่มครึ่ง'
        self.assertFalse(conflict(source,'Meet after half-past eight in the evening.','English',r))
        self.assertFalse(conflict(source,'Meet after 20:30.','English',r))
        self.assertTrue(conflict(source,'Meet after half-past eight.','English',r))
        self.assertTrue(conflict(source,'Meet after 8:30 a.m.','English',r))
        self.assertFalse(conflict('พบกันก่อนเจ็ดโมงเช้า','Meet before 07:00.','English',r))

    def test_multiple_explicit_clock_constraints(self):
        r={'pair':'hymt3','source_language_candidates':['th']}
        source='พบกันก่อนเก้าโมงเช้า โทรหาฉันหลังสามทุ่มครึ่ง'
        self.assertFalse(conflict(source,'Meet before 9 a.m. Call me after 9:30 p.m.','English',r))
        self.assertTrue(conflict(source,'Meet before 9:30 a.m. Call me after 3:30 p.m.','English',r))
        self.assertFalse(conflict(source,'Call me after 9:30 p.m. Meet before 9 a.m.','English',r))
        self.assertTrue(conflict(source,'Meet before 9 p.m. Call me after 9:30 p.m.','English',r))

    def test_lithuanian_half_hour_relations(self):
        r={'pair':'hymt3','source_language_candidates':['lt']}
        for source,good,bad in [
            ('Grįžkite prieš pusę šešių.', 'Return before 5:30.', 'Return at six.'),
            ('Susitiksime po pusės trečios.', 'We will meet after 2:30.', 'We will meet after 3:30.'),
            ('Palaukite iki pusės pirmos.', 'Wait until 12:30.', 'Wait until 1:30.'),
        ]:
            self.assertFalse(conflict(source,good,'English',r))
            self.assertTrue(conflict(source,bad,'English',r))
            self.assertIn('source_clock_relations',review_hint(source,'English',r))
        self.assertFalse(conflict('Palikite pusę obuolio.','Leave half an apple.','English',r))


class AfrikaansQuarterClockTests(unittest.TestCase):
    def test_quarter_clock_relations_and_source_only_normalization(self):
        from deepthort_local.translation_calendar_evidence import clock_relation_mentions, normalize_specialist_source
        for text,relation,time in [('om kwart oor twee','at','2:15'),('voor kwart voor ses','before','5:45'),('ná kwart voor een','after','12:45'),('om kwart oor twaalf','at','12:15')]:
            with self.subTest(text=text):
                hit=clock_relation_mentions(text,'af')[0]
                self.assertEqual((hit['relation'],hit['clock_modulo_12'],hit['clock_24h']),(relation,time,None))
                self.assertIn(time,normalize_specialist_source(text,'af','en'))
        for text,want in [('before a quarter to six','5:45'),('at quarter past two','2:15')]:
            self.assertEqual(clock_relation_mentions(text,'en')[0]['clock_modulo_12'],want)
        self.assertFalse(clock_relation_mentions('een kwart van die koek','af'))
        quoted='Die uitdrukking "voor kwart voor ses" is ongewoon.'
        self.assertEqual(normalize_specialist_source(quoted,'af','en'),quoted)
    def test_quarter_hour_mandatory_deadline_keeps_strict_boundary(self):
        from deepthort_local.translation_calendar_evidence import clock_relation_conflicts
        receipt={'pair':'hymt3','source_language_candidates':['af']}
        source='Ons moet voor kwart voor ses vertrek.'
        self.assertFalse(clock_relation_conflicts(source,'We must leave before a quarter to six.','English',receipt))
        self.assertTrue(clock_relation_conflicts(source,'We must leave by 5:45.','English',receipt))
        self.assertTrue(clock_relation_conflicts(source,'We must leave before 6:15.','English',receipt))
