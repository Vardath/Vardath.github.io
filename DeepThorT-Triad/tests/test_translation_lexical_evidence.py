import json
import unittest
from unittest.mock import Mock,patch
from deepthort_local import book_translation as b
from deepthort_local.translation_lexical_evidence import lexical_conflicts

class LexicalEvidenceTests(unittest.TestCase):
    def test_negative_conditional_and_clock_retain_independent_facts(self):
        ceb={'source_language':'ceb'}
        samples=(
            ('Kon dili moadto ang bata sa alas tres, maghulat kami.',
             'If the child does not go at three, we will wait.',
             'The child will go at four, and we will wait.'),
            ('Kung dili makatulog si Ana sa alas sayis, mobasa siya.',
             'If Ana cannot sleep at six, they will read.',
             'If Ana sleeps at seven, they will read.'),
            ('Kon dili moabot ang tren sa alas otso, mopauli kami.',
             'We will go home if the train does not arrive at eight.',
             'We will go home if the train arrives at eight.'),
        )
        for source,good,bad in samples:
            with self.subTest(source=source):
                self.assertFalse(lexical_conflicts(source,good,'English',ceb))
                self.assertTrue(lexical_conflicts(source,bad,'English',ceb))
        self.assertTrue(lexical_conflicts('Moadto kami sa alas dos.', 'We will go at 2 pm.','English',ceb))
        self.assertFalse(lexical_conflicts('Moadto kami sa alas dos sa hapon.', 'We will go at 2 pm.','English',ceb))
        self.assertFalse(lexical_conflicts('Moadto kami sa alas tres y medya.', 'We will go at 3:30.','English',ceb))
        self.assertTrue(lexical_conflicts('Moadto kami sa alas tres y medya.', 'We will go at 3:00.','English',ceb))
        self.assertFalse(lexical_conflicts('Moadto kami sa alas tres beynte.', 'We will go at 3:20.','English',ceb))

    def test_aligned_purchase_and_crossing_constraints(self):
        mg={'source_language':'mg'}
        source="Tsy novidin'i Rabe ilay palitao, fa novidiny ilay satroka."
        self.assertFalse(lexical_conflicts(source,'Rabe did not buy the coat, but purchased the hat.','English',mg))
        self.assertTrue(lexical_conflicts(source,'Rabe did not change the coat, but bought the hat.','English',mg))
        self.assertTrue(lexical_conflicts(source,'Rabe bought the coat, but bought the hat.','English',mg))
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit
        draft='Rabe did not buy the coat, but she bought the hat.'
        self.assertEqual(source_licensed_gender_postedit(source,draft,'English',mg),'Rabe did not buy the coat, but bought the hat.')
        self.assertEqual(source_licensed_gender_postedit(source,draft,'English',mg,context='Vehivavy i Rabe.'),draft)
        sw={'source_language':'sw'}
        self.assertFalse(lexical_conflicts('Tulivuka mto kabla ya mchana.','We crossed the river before midday.','English',sw))
        self.assertTrue(lexical_conflicts('Tulivuka mto kabla ya mchana.','We crossed before dawn.','English',sw))
        self.assertFalse(lexical_conflicts('Tulivuka kabla ya mchana.','We crossed before noon.','English',sw))

    def test_afrikaans_kinship_and_relative_time_and_icelandic_closed(self):
        af={'source_language':'af'}
        self.assertTrue(lexical_conflicts('Ons buurvrou werk hier.','Our neighbor works here.','English',af))
        self.assertFalse(lexical_conflicts('Ons buurvrou werk hier.','Our female neighbor works here.','English',af))
        self.assertTrue(lexical_conflicts('Ek kom eers môre.','I will come later.','English',af))
        self.assertFalse(lexical_conflicts('Ek kom eers môre.','I will not come until tomorrow.','English',af))
        self.assertTrue(lexical_conflicts('Ons het geld geleen.','We cleaned money.','English',af))
        ice={'source_language':'is'}
        self.assertTrue(lexical_conflicts('Dyrnar voru lokaðar.','The doors were locked.','English',ice))
        self.assertFalse(lexical_conflicts('Dyrnar voru lokaðar.','The doors were closed.','English',ice))

    def test_meal_name_does_not_require_redundant_daypart(self):
        sw={'source_language':'sw'}
        for src,good,bad in (
            ('Tutakula chakula cha jioni.', 'We will eat dinner.', 'We will eat food.'),
            ('Tulipika chakula cha asubuhi.', 'We cooked breakfast.', 'We cooked food.'),
            ('Jioni tutapika chakula cha asubuhi.', 'In the evening we will cook breakfast.', 'We will cook breakfast.'),
        ):
            self.assertFalse(lexical_conflicts(src,good,'English',sw))
            self.assertTrue(lexical_conflicts(src,bad,'English',sw))
        self.assertTrue(lexical_conflicts('Mgeni alifika jana.', 'The woman arrived yesterday.', 'English',sw))
        self.assertFalse(lexical_conflicts('Mgeni alifika jana.', 'The visitor arrived yesterday.', 'English',sw))
        self.assertTrue(lexical_conflicts('Mgeni alifika jana, lakini hakuingia.', 'The visitor arrived yesterday, but she did not enter.', 'English',sw))
        self.assertFalse(lexical_conflicts('Mgeni alifika jana, lakini hakuingia.', 'The visitor arrived yesterday, but did not enter.', 'English',sw))
        mg={'source_language':'mg'}
        self.assertTrue(lexical_conflicts('Handeha izahay rahampitso maraina.', 'We will go tomorrow.', 'English',mg))
        self.assertFalse(lexical_conflicts('Handeha izahay rahampitso maraina.', 'We will go tomorrow morning.', 'English',mg))

    def test_afrikaans_unloading_direction_without_rewriting(self):
        af={'source_language':'af'}
        for source,wrong,right in [
            ('Ons moet die kratte by die pakhuis aflaai.',
             'We must collect the crates from the warehouse.',
             'We must unload the crates at the warehouse.'),
            ('Sy sal die pakkie by die kantoor aflaai.',
             'She will pick up the package at the office.',
             'She will drop off the package at the office.'),
        ]:
            self.assertTrue(lexical_conflicts(source,wrong,'English',af))
            self.assertFalse(lexical_conflicts(source,right,'English',af))
        self.assertFalse(lexical_conflicts('Ons moet die kratte by die pakhuis afhaal.',
            'We must pick up the crates at the warehouse.','English',af))
        self.assertFalse(lexical_conflicts('Ons moet die kratte by die pakhuis oplaai.',
            'We must pick up the crates from the warehouse.','English',af))
        self.assertFalse(lexical_conflicts('Sy moet die pakkie by die kantoor aflaai en die brief afhaal.',
            'She must drop off the package at the office and collect the letter from there.','English',af))

    def test_malagasy_source_bound_gender_name_and_container(self):
        mg={'source_language':'mg'}
        self.assertTrue(lexical_conflicts('Narary ny zanany.','His son was ill.','English',mg))
        self.assertFalse(lexical_conflicts('Narary ny zanany.','Their child was ill.','English',mg))
        self.assertFalse(lexical_conflicts('Narary ny zanany lahy.','Their son was ill.','English',mg))
        self.assertTrue(lexical_conflicts('Nividy tavoahangy i Rabe.','Someone bought a pot.','English',mg))
        self.assertFalse(lexical_conflicts('Nividy tavoahangy i Rabe.','Rabe bought a bottle.','English',mg))
        self.assertTrue(lexical_conflicts('Tsy nomeny ny zanany ny sakafo.', 'She did not give their child food.', 'English',mg))
        self.assertFalse(lexical_conflicts('Tsy nomeny ny zanany ny sakafo.', 'They did not give their child food.', 'English',mg))
        self.assertFalse(lexical_conflicts('Tsy nomeny ny zanany lahy ny sakafo.', 'He did not give his son food.', 'English',mg))

    def test_cebuano_neutral_pronouns_and_explicit_relative_day(self):
        ceb={'source_language':'ceb'}
        self.assertTrue(lexical_conflicts('Moadto siya sa merkado ugma.',
            'She will go to the market.', 'English', ceb))
        self.assertFalse(lexical_conflicts('Moadto siya sa merkado ugma.',
            'They will go to the market tomorrow.', 'English', ceb))
        self.assertFalse(lexical_conflicts('Moadto siya sa merkado ugma.',
            'She will go to the market tomorrow.', 'English', ceb,
            context='Babaye siya.'))
        self.assertTrue(lexical_conflicts('Miadto siya sa merkado kagahapon.',
            'They went to the market today.', 'English', ceb))
        self.assertFalse(lexical_conflicts('Miadto siya sa merkado kagahapon.',
            'They went to the market yesterday.', 'English', ceb))

    def test_source_specific_actions_and_objects(self):
        ceb={'source_language':'ceb'}
        mg={'source_language':'mg'}
        self.assertTrue(lexical_conflicts('Gibilin ni Mara ang payong.', 'Mara translated the umbrella.', 'English', ceb))
        self.assertTrue(lexical_conflicts('Gibilin ni Mara ang payong.', 'I left the umbrella.', 'English', ceb))
        self.assertFalse(lexical_conflicts('Gibilin ni Mara ang payong.', 'Mara left the umbrella behind.', 'English', ceb))
        self.assertFalse(lexical_conflicts('Gibilin ni Mara ang papel nga gihubad.', 'Mara left the translated paper.', 'English', ceb))
        self.assertTrue(lexical_conflicts('Nihinana paoma aho.', 'I ate fruit.', 'English', mg))
        self.assertFalse(lexical_conflicts('Nihinana paoma aho.', 'I ate an apple.', 'English', mg))

    @patch("deepthort_local.translation_reference_specialist_morph.swahili_lexical_context")
    def test_swahili_attested_predicate_copy_and_agent_omission(self, retrieve):
        sw={'source_language':'sw'}
        retrieve.return_value=(('possible-finite-stem','Tulichimba','chimba (verb): dig',(),(),()),)
        source='Tulichimba shimo.'
        self.assertTrue(lexical_conflicts(source,'Tulichimba a hole.','English',sw))
        self.assertTrue(lexical_conflicts(source,'A hole was dug.','English',sw))
        self.assertFalse(lexical_conflicts(source,'We dug a hole.','English',sw))
        self.assertFalse(lexical_conflicts(source,'A hole was dug by us.','English',sw))
        self.assertFalse(lexical_conflicts('Neno “Tulichimba” lina maana gani?', 'What does “Tulichimba” mean?', 'English',sw))
        self.assertFalse(lexical_conflicts(source,'A hole was dug.','English',{'source_language_candidates':['sw','id']}))
        retrieve.return_value=(('possible-finite-stem','Tulichimba','chimba (verb): dig',(),(),()),('possible-finite-stem','tulipanda','panda (verb): plant',(),(),()))
        coordinated='Tulichimba shimo, kisha tulipanda maua.'
        self.assertTrue(lexical_conflicts(coordinated,'A hole was dug, then we planted flowers.','English',sw))
        self.assertFalse(lexical_conflicts(coordinated,'We dug a hole and planted flowers.','English',sw))
        self.assertFalse(lexical_conflicts(coordinated,'A hole was dug by us, then we planted flowers.','English',sw))
        retrieve.return_value=()
        self.assertFalse(lexical_conflicts(source,'A hole was dug.','English',sw))
        retrieve.return_value=(('possible-finite-stem','Nitataka','possible stem',(),(),()),)
        self.assertFalse(lexical_conflicts('Nitataka alichimba shimo.', 'Nitataka dug a hole.', 'English',sw))

    @patch("deepthort_local.translation_reference_specialist_morph.swahili_lexical_context")
    def test_attested_swahili_gender_and_negative_past(self,retrieve):
        sw={'source_language':'sw'}
        retrieve.return_value=(('possible-finite-stem','Alifagia','fagia (verb): sweep',(),(),()),('possible-finite-stem','hakusafisha','Possible past negative predicate; safisha (verb): clean',(),(),()))
        src='Alifagia uwanja lakini hakusafisha dirisha.'
        errors=lexical_conflicts(src,'She sweeps the yard but does not clean the window.','English',sw)
        self.assertTrue(any('natural sex' in x for x in errors))
        self.assertTrue(any('negative past' in x for x in errors))
        self.assertFalse(lexical_conflicts(src,'They swept the yard but did not clean the window.','English',sw))
        self.assertFalse(lexical_conflicts(src,'She swept the yard but did not clean the window.','English',sw,context='Mwanamke yule.'))
        retrieve.return_value=()
        self.assertFalse(lexical_conflicts(src,'She sweeps the yard but does not clean the window.','English',sw))

    @patch("deepthort_local.translation_reference_specialist_morph.swahili_lexical_context")
    def test_swahili_terminal_quote_does_not_hide_gender_or_copied_predicate(self,retrieve):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        sw={'source_language':'sw'}
        retrieve.return_value=(('possible-finite-stem','Alifagia','fagia (verb): sweep',(),(),()),)
        src='Alifagia uwanja lakini hakusafisha dirisha.'
        draft='She swept the yard but did not clean the window."'
        errors=lexical_conflicts(src,draft,'English',sw)
        self.assertTrue(any('unmatched terminal quote' in x for x in errors))
        self.assertTrue(any('natural sex' in x for x in errors))
        self.assertTrue(any('remains untranslated' in x for x in lexical_conflicts(src,'Alifagia the yard but did not clean the window.','English',sw)))
        self.assertEqual(source_licensed_comparison_postedit(src,draft,'English',sw),
                         'They swept the yard but did not clean the window.')
        self.assertEqual(source_licensed_comparison_postedit(src,draft,'English',sw,context='Mwanamke yule.'),
                         'She swept the yard but did not clean the window.')
        quoted='Alifagia alisema "ndiyo".'
        self.assertEqual(source_licensed_comparison_postedit(quoted,'She said "yes".','English',sw),'She said "yes".')

    @patch("deepthort_local.translation_reference_specialist_morph.swahili_lexical_context")
    def test_attested_subjectless_past_and_invariant_shut(self,retrieve):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        sw={"source_language":"sw"}
        retrieve.return_value=(("possible-finite-stem","Alifunga","funga: close",(),(),()),)
        source="Alifunga dirisha."
        self.assertTrue(any("subjectless" in x for x in lexical_conflicts(source,"Closed the window.","English",sw)))
        self.assertEqual(source_licensed_comparison_postedit(source,"She shut the window.","English",sw),"They shut the window.")
        self.assertEqual(source_licensed_comparison_postedit(source,"She shut the window.","English",sw,context="Mwanamke yule."),"She shut the window.")
        self.assertFalse(lexical_conflicts(source,"They closed the window.","English",sw))
        retrieve.return_value=()
        self.assertFalse(any("subjectless" in x for x in lexical_conflicts(source,"Closed the window.","English",sw)))

    @patch("deepthort_local.translation_reference_specialist_morph.swahili_lexical_context")
    def test_swahili_active_actor_retained_not_agentless_passive(self,retrieve):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        r={"source_language":"sw","source_language_candidates":["sw"]}
        src="Alibeba mizigo."
        retrieve.return_value=(("possible-finite-stem","Alibeba","beba (verb): to carry",(),(),()),)
        self.assertTrue(any("agentless English passive" in h for h in lexical_conflicts(src,"The loads were carried.","English",r)))
        self.assertFalse(any("agentless English passive" in h for h in lexical_conflicts(src,"The loads were carried by them.","English",r)))
        self.assertEqual(source_licensed_comparison_postedit(src,"She carried the loads.","English",r),"They carried the loads.")
        self.assertFalse(lexical_conflicts(src,"They carried the loads.","English",r))
        retrieve.return_value=(("possible-finite-stem","Alibebwa","bebwa (verb): to be carried",(),(),()),)
        self.assertFalse(any("agentless English passive" in h for h in lexical_conflicts("Alibebwa.","The person was carried.","English",r)))
        retrieve.return_value=()
        self.assertFalse(any("agentless English passive" in h for h in lexical_conflicts(src,"The loads were carried.","English",r)))

    def test_malagasy_named_coordinated_subject_has_no_gender(self):
        mg={"source_language":"mg"}
        source="Nandeha i Lova ary nihira."
        self.assertTrue(any("coordinated named actor" in x for x in lexical_conflicts(source,"Lova went and he sang.","English",mg)))
        self.assertFalse(any("coordinated named actor" in x for x in lexical_conflicts(source,"Lova went and sang.","English",mg)))
        self.assertFalse(any("coordinated named actor" in x for x in lexical_conflicts(source,"Lova went and he sang.","English",mg,context="Lehilahy i Lova.")))

    @patch("deepthort_local.translation_reference_malagasy.indexed_lexical_context")
    def test_malagasy_predicate_copy_and_actor_role_discrepancies(self,retrieve):
        retrieve.return_value=(("possible-tense-headword","Nividy","published source sense","source","revision","license"),)
        mg={"source_language":"mg"}
        source="Nividy vary i Mira."
        issues=lexical_conflicts(source,"Nividy rice from Mira.","English",mg)
        self.assertTrue(any("remains untranslated" in x for x in issues))
        self.assertTrue(any("rendered only as a location or origin" in x for x in issues))
        self.assertFalse(lexical_conflicts(source,"Mira purchased rice.","English",mg))
        self.assertTrue(any("rendered only as a location or origin" in x for x in lexical_conflicts(
            source,"Rice was bought in Mira.","English",mg)))
        self.assertFalse(any("rendered only as a location or origin" in x for x in lexical_conflicts(
            "Nitondra fanomezana avy amin i Mira.", "A gift was brought from Mira.", "English", mg)))
        self.assertFalse(any("remains untranslated" in x for x in lexical_conflicts(
            'Nividy vary i Mira.', 'Mira bought rice.', 'English', {'source_language_candidates':['mg','skg']})))
        self.assertFalse(any("rendered only as a location or origin" in x for x in lexical_conflicts(
            'Nitondra fanomezana avy amin i Mira.', 'Brought a present from Mira.', 'English', mg)))
        self.assertFalse(any("remains untranslated" in x for x in lexical_conflicts(
            'Nilaza ny teny "Nividy" i Mira.', 'Mira said the word "Nividy".', 'English', mg)))
        retrieve.return_value=()
        self.assertFalse(any("remains untranslated" in x for x in lexical_conflicts(
            source,"Nividy rice from Mira.","English",mg)))

    @patch("deepthort_local.translation_reference_malagasy.counted_noun_evidence")
    def test_malagasy_counted_indexed_noun_diagnostic(self,retrieve):
        retrieve.return_value=(('trano',4,'house'),)
        mg={'source_language':'mg'}
        self.assertTrue(any('counted noun' in x for x in lexical_conflicts('Nahita trano efatra aho.','I saw four boats.','English',mg)))
        self.assertFalse(any('counted noun' in x for x in lexical_conflicts('Nahita trano efatra aho.','I saw four houses.','English',mg)))

    def test_swahili_keys_not_functions(self):
        sw={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Aliweka funguo tatu mezani.',
            'She put three functions on the table.','English',sw))
        self.assertFalse(lexical_conflicts('Aliweka funguo tatu mezani.',
            'They put three keys on the table.','English',sw))
        self.assertFalse(lexical_conflicts('Aliweka funguo na vitabu mezani.',
            'They put the keys and books on the table.','English',sw))

    def test_swahili_daypart_and_named_recipient_checks(self):
        sw={'source_language':'sw'}
        source='Nilimpa Neema kalamu jana jioni.'
        self.assertTrue(lexical_conflicts(source,'I gave a pen yesterday evening.','English',sw))
        self.assertTrue(lexical_conflicts(source,'I gave Neema a pen yesterday afternoon.','English',sw))
        self.assertFalse(lexical_conflicts(source,'I gave Neema a pen yesterday evening.','English',sw))
        self.assertFalse(lexical_conflicts('Nilimpa mwalimu kalamu.', 'I gave the teacher a pen.','English',sw))
        self.assertTrue(lexical_conflicts('Weka ufunguo mezani.', 'Put the keys on the table.','English',sw))
        self.assertFalse(lexical_conflicts('Weka ufunguo na funguo mezani.', 'Put the key and keys on the table.','English',sw))
        self.assertTrue(lexical_conflicts('Alifika jana asubuhi.', 'They arrived yesterday evening.','English',sw))
        self.assertFalse(lexical_conflicts('Alifika jana jioni.', 'They arrived last night.','English',sw))

    def test_swahili_utensil_discrepancy(self):
        sw={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Osha vijiko vinne leo.', 'Wash four cups today.','English',sw))
        self.assertFalse(lexical_conflicts('Osha vijiko vinne leo.', 'Wash four spoons today.','English',sw))
        self.assertFalse(lexical_conflicts('Osha vijiko na vikombe leo.', 'Wash spoons and cups today.','English',sw))

    def test_swahili_repeated_objects_require_per_sentence_number_and_location(self):
        sw={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Aliosha sahani nne na vikombe vitatu.', 'They washed four cups and three plates.', 'English',sw))
        self.assertFalse(lexical_conflicts('Aliosha sahani nne na vikombe vitatu.', 'They washed four plates and three cups.', 'English',sw))
        self.assertTrue(lexical_conflicts('Hakuacha vikombe pale.', 'They did not leave the cup.', 'English',sw))
        self.assertFalse(lexical_conflicts('Hakuacha vikombe pale.', 'They did not leave the cups there.', 'English',sw))
        self.assertFalse(lexical_conflicts('Hakuacha vikombe pale.', 'They did not leave them behind.', 'English',sw))
        self.assertFalse(lexical_conflicts('Aliweka kikombe na vikombe mezani.', 'They put the cup and cups on the table.', 'English',sw))

    def test_relative_days_direction_and_meal_identity(self):
        af={'source_language':'af'}
        en={'source_language':'en'}
        self.assertTrue(lexical_conflicts('Ons vertrek oormôre.', 'We leave tomorrow.', 'English',af))
        self.assertFalse(lexical_conflicts('Ons vertrek oormôre.', 'We leave the day after tomorrow.', 'English',af))
        self.assertFalse(lexical_conflicts('Ons vertrek môre en kom oormôre terug.', 'We leave tomorrow and return in two days.', 'English',af))
        self.assertTrue(lexical_conflicts('Die stoele is ingedra.', 'The chairs were carried outside.', 'English',af))
        self.assertFalse(lexical_conflicts('Die stoele is ingedra.', 'The chairs were brought indoors.', 'English',af))
        self.assertTrue(lexical_conflicts('We prepare breakfast.', 'Tunatayarisha chakula cha mchana.', 'Swahili',en))
        self.assertFalse(lexical_conflicts('We prepare breakfast and lunch.', 'Tunatayarisha chakula cha asubuhi na chakula cha mchana.', 'Swahili',en))
        self.assertTrue(lexical_conflicts('Buy bananas.', 'Nunua machungwa.', 'Swahili',en))
        self.assertFalse(lexical_conflicts('Buy bananas.', 'Nunua ndizi.', 'Swahili',en))

    def test_swahili_book_and_kinship_contrasts(self):
        sw={'pair':'sw-en'}
        self.assertTrue(lexical_conflicts('Kaka yangu anasoma kitabu.', 'My brother is reading a basket.', 'English', sw))
        self.assertTrue(lexical_conflicts('Dada yangu amefika.', 'My aunt arrived.', 'English', sw))
        self.assertFalse(lexical_conflicts('Dada na shangazi walifika.', 'My sister and aunt arrived.', 'English', sw))
        self.assertFalse(lexical_conflicts('Vitabu viko katika vikapu.', 'Books are in the baskets.', 'English', sw))

    def test_swahili_umbrella_not_shade(self):
        sw={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Nunua miavuli.', 'Buy shade.', 'English', sw))
        self.assertFalse(lexical_conflicts('Nunua miavuli.', 'Buy umbrellas.', 'English', sw))
        self.assertFalse(lexical_conflicts('Mwavuli unatoa kivuli.', 'The umbrella provides shade.', 'English', sw))

    def test_swahili_explicit_sibling_and_burmese_daypart(self):
        sw={'source_language':'sw'}
        en={'source_language':'en'}
        my={'source_language':'my'}
        self.assertTrue(lexical_conflicts('Dada yangu yuko hapa.', 'My brother is here.', 'English', sw))
        self.assertFalse(lexical_conflicts('Dada yangu yuko hapa.', 'My sister is here.', 'English', sw))
        self.assertFalse(lexical_conflicts('Dada na kaka.', 'Sister and brother.', 'English', sw))
        self.assertTrue(lexical_conflicts('Kaka yangu anasoma.', 'My sister is reading.', 'English', sw))
        self.assertTrue(lexical_conflicts('Arrive at noon.', 'မွန်းလွဲပိုင်းမှာ ရောက်ပါ။', 'Burmese', en))
        self.assertFalse(lexical_conflicts('Arrive at noon.', 'မွန်းတည့်ချိန်မှာ ရောက်ပါ။', 'Burmese', en))
        self.assertFalse(lexical_conflicts('Noon and afternoon.', 'မွန်းတည့်နှင့် မွန်းလွဲ။', 'Burmese', en))
        self.assertTrue(lexical_conflicts('မွန်းတည့်ချိန်မှာ ရောက်ပါ။', 'Arrive in the afternoon.', 'English', my))
        self.assertTrue(lexical_conflicts('Bring an umbrella.', 'စောင်တစ်ထည် ယူလာပါ။', 'Burmese', en))
        self.assertFalse(lexical_conflicts('Bring an umbrella.', 'ထီးတစ်လက် ယူလာပါ။', 'Burmese', en))
        self.assertFalse(lexical_conflicts('Bring an umbrella and a blanket.', 'ထီးနှင့် စောင်တစ်ထည် ယူလာပါ။', 'Burmese', en))

    def test_fabric_painting_and_weekday_contrasts(self):
        examples=[
            ('fi','Ostin silkkihuivin.','I bought embroidery.','I bought a silk scarf.','English'),
            ('en','They admired an oil painting.','Þau dáðust að olíuljósmynd.','Þau dáðust að olíumálverki.','Icelandic'),
            ('en','We leave Friday.','Ons vertrek Vrijdag.','Ons vertrek Vrydag.','Afrikaans'),
        ]
        for code,source,bad,good,target in examples:
            with self.subTest(target=target):
                receipt={'source_language':code}
                self.assertTrue(lexical_conflicts(source,bad,target,receipt))
                self.assertFalse(lexical_conflicts(source,good,target,receipt))
        self.assertFalse(lexical_conflicts('They compared an oil painting with a photograph.','Þau báru saman olíumálverk og ljósmynd.','Icelandic',{'source_language':'en'}))

    def test_french_metal_object_and_clasp_disambiguation(self):
        r={'source_language':'fr'}
        self.assertTrue(lexical_conflicts("Deux pièces d'or portent une étoile.",'Two gold rooms bear a star.','English',r))
        self.assertFalse(lexical_conflicts("Deux pièces d'or portent une étoile.",'Two gold coins bear a star.','English',r))
        self.assertFalse(lexical_conflicts('La maison contient deux pièces.','The house contains two rooms.','English',r))
        self.assertTrue(lexical_conflicts('Le fermoir est tordu.','The lock is twisted.','English',r))
        self.assertFalse(lexical_conflicts('Le fermoir est tordu.','The clasp is twisted.','English',r))
        self.assertFalse(lexical_conflicts('Le fermoir et la serrure sont cassés.','The clasp and lock are broken.','English',r))

    def test_specific_occupational_and_container_review(self):
        en={'source_language':'en'}
        sw={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Replace worn tires.','Ganti ban rusak.','Indonesian',en))
        self.assertFalse(lexical_conflicts('Replace worn tires.','Ganti ban yang aus.','Indonesian',en))
        self.assertTrue(lexical_conflicts('She baked bread rolls.','Ji kepė sausainius.','Lithuanian',en))
        self.assertFalse(lexical_conflicts('She baked bread rolls.','Ji kepė bandeles.','Lithuanian',en))
        self.assertTrue(lexical_conflicts('Vikapu vililetwa.','Bags were brought.','English',sw))
        self.assertFalse(lexical_conflicts('Vikapu na mifuko.','Baskets and bags.','English',sw))
        self.assertTrue(lexical_conflicts('Akabakiza kimoja.','They gave one away.','English',sw))
        self.assertFalse(lexical_conflicts('Akabakiza kimoja.','They kept one.','English',sw))

    def test_neutral_kinship_and_explicit_gender(self):
        self.assertTrue(lexical_conflicts('Adikku sedang tidur.','My younger sister is asleep.','English',{'pair':'id-en'}))
        self.assertFalse(lexical_conflicts('Adikku sedang tidur.','My younger sibling is asleep.','English',{'pair':'id-en'}))
        self.assertFalse(lexical_conflicts('Adikku sedang tidur.','My younger sister is asleep.','English',{'pair':'id-en'},context='Dia perempuan.'))
        self.assertTrue(lexical_conflicts('동생이 왔다.','My younger brother came.','English',{'source_language':'ko'}))
        self.assertFalse(lexical_conflicts('남동생이 왔다.','My younger brother came.','English',{'source_language':'ko'}))
        self.assertFalse(lexical_conflicts('동생이 왔다.','My younger brother came.','English',{'source_language_candidates':['ko','ja']}))

    def test_additional_holdout_lexical_contrasts(self):
        examples = [
            ('id', 'Adik Sinta sedang bekerja.', 'Adik Sinta is working.', "Sinta's younger sibling is working.", 'English'),
            ('id', 'Dia menemui tetangganya.', 'They met his neighbor.', 'They met their neighbor.', 'English'),
            ('tl', 'Pumunta siya sa silid-aklatan.', 'They went to the bookshelf.', 'They went to the library.', 'English'),
            ('tl', 'Hiniram ang aklat.', 'The book was lent out.', 'The book was borrowed.', 'English'),
            ('da', 'Butikken åbner først klokken otte.', 'The store opens first at eight.', 'The store does not open until eight.', 'English'),
            ('en', 'Put the vase on the shelf.', 'Metu la vazon sur la ŝrankon.', 'Metu la vazon sur la breton.', 'Esperanto'),
            ('en', 'The pond is small.', 'Ur-jauzia txikia da.', 'Urmaela txikia da.', 'Basque'),
        ]
        for code, source, bad, good, target in examples:
            with self.subTest(source=source):
                r={'source_language':code}
                self.assertTrue(lexical_conflicts(source,bad,target,r))
                self.assertFalse(lexical_conflicts(source,good,target,r))
        self.assertFalse(lexical_conflicts('Dia menemui tetangganya.', 'She met her neighbor.', 'English', {'source_language':'id'},context='Dia perempuan.'))
        self.assertFalse(lexical_conflicts('The pond lies near a waterfall.', 'Urmaela ur-jauziaren ondoan dago.', 'Basque', {'source_language':'en'}))

    def test_specific_source_bound_person_and_object_contrasts(self):
        cases = [
            ('fi', 'Hän osti kirjan.', 'He bought a book.', 'They bought a book.', 'English', 'Hän on mies.'),
            ('tr', 'Komşusuna kitap verdi.', 'He gave a book to his neighbor.', 'They gave a book to their neighbor.', 'English', 'Bir adam.'),
            ('hy', 'Երկու մատիտ վերցրին։', 'They took two fingers.', 'They took two pencils.', 'English', None),
            ('en', 'The librarian returned.', 'Thư ký đã trở lại.', 'Thủ thư đã trở lại.', 'Vietnamese', None),
            ('en', 'Tighten the cap.', 'कप कसें।', 'ढक्कन कसें।', 'Hindi', None),
            ('en', 'She bought a shirt.', "Sy koop ’n hemde.", "Sy koop ’n hemp.", 'Afrikaans', None),
        ]
        for code, source, bad, good, target, context in cases:
            with self.subTest(code=code, target=target):
                receipt={'source_language':code}
                self.assertTrue(lexical_conflicts(source,bad,target,receipt))
                self.assertFalse(lexical_conflicts(source,good,target,receipt))
                if context:
                    self.assertFalse(lexical_conflicts(source,bad,target,receipt,context=context))
        self.assertFalse(lexical_conflicts('A librarian spoke to the secretary.', 'Thủ thư nói với thư ký.', 'Vietnamese', {'source_language':'en'}))
        self.assertFalse(lexical_conflicts('Place the cap beside the cup.', 'ढक्कन कप के पास रखें।', 'Hindi', {'source_language':'en'}))

    def test_plumber_and_swahili_numbers_remain_source_bound(self):
        en={'source_language':'en'}
        sw={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('The plumber arrived.','Teknisi datang.','Indonesian',en))
        self.assertFalse(lexical_conflicts('The plumber arrived.','Tukang pipa datang.','Indonesian',en))
        self.assertFalse(lexical_conflicts('The plumber arrived.','Teknisi pipa datang.','Indonesian',en))
        self.assertFalse(lexical_conflicts('The plumber met a technician.','Tukang pipa menemui teknisi.','Indonesian',en))
        self.assertTrue(lexical_conflicts('Vitabu vitatu.','Two books.','English',sw))
        self.assertFalse(lexical_conflicts('Vitabu vitatu.','Three books.','English',sw))
        self.assertTrue(lexical_conflicts('Vitabu viwili.','Three books.','English',sw))
        self.assertFalse(lexical_conflicts('Vitabu viwili na vikombe vitatu.','Two books and three cups.','English',sw))

    def test_swahili_crop_and_container_contrasts(self):
        r={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Vikapu vya maembe.','Bundles of meat.','English',r))
        self.assertFalse(lexical_conflicts('Vikapu vya maembe.','Baskets of mangoes.','English',r))
        self.assertFalse(lexical_conflicts('Maembe na nyama.','Mangoes and meat.','English',r))
        self.assertFalse(lexical_conflicts('Vikapu na mafungu.','Baskets and bundles.','English',r))

    def test_korean_notebook_and_implicit_subject_gender(self):
        r={'source_language':'ko'}
        self.assertTrue(lexical_conflicts('공책을 샀다.','They bought a textbook.','English',r))
        self.assertFalse(lexical_conflicts('공책을 샀다.','They bought a notebook.','English',r))
        self.assertTrue(lexical_conflicts('친구에게 줬다.','She gave it to a friend.','English',r,context='동생이 가게에 갔다.'))
        self.assertFalse(lexical_conflicts('친구에게 줬다.','They gave it to a friend.','English',r,context='동생이 가게에 갔다.'))
        self.assertFalse(lexical_conflicts('친구에게 줬다.','She gave it to a friend.','English',r,context='여동생이 가게에 갔다.'))

    def test_korean_motion_direction(self):
        r={'source_language':'ko'}
        self.assertTrue(lexical_conflicts('도서관에서 책을 가져왔다.','They brought a book to the library.','English',r))
        self.assertFalse(lexical_conflicts('도서관에서 책을 가져왔다.','They brought a book from the library.','English',r))
        self.assertFalse(lexical_conflicts('집에서 학교로 가져왔다.','They brought it to school.','English',r))

    def test_lexical_contrasts_not_inferred_across_ambiguous_context(self):
        self.assertTrue(lexical_conflicts('Der Personalausweis fehlt.','Le passeport manque.','French',{'pair':'de-fr'}))
        self.assertFalse(lexical_conflicts('Der Personalausweis fehlt.','La carte d’identité manque.','French',{'pair':'de-fr'}))
        self.assertFalse(lexical_conflicts('Der Personalausweis liegt neben dem Reisepass.','La carte d’identité est à côté du passeport.','French',{'pair':'de-fr'}))
        self.assertTrue(lexical_conflicts('De lichten zijn gedoofd.','The lights have been dimmed.','English',{'pair':'nl-en'}))
        self.assertFalse(lexical_conflicts('De lichten zijn gedoofd.','The lights are off.','English',{'pair':'nl-en'}))


    def test_tagalog_negation_and_gender_remain_source_bound(self):
        r={'source_language':'tl'}
        src='Hindi pa dumating ang kapatid niya.'
        self.assertTrue(lexical_conflicts(src,'Their brother arrived.','English',r))
        self.assertFalse(lexical_conflicts(src,'Their sibling has not yet arrived.','English',r))
        self.assertFalse(lexical_conflicts('Hindi pa dumating ang kapatid na babae niya.','Their sister has yet to arrive.','English',r))
        self.assertIn('not yet',b._lexical_review_hint(src,r))

    def test_turkish_kinship_and_finnish_temporal_cues(self):
        r={'source_language':'tr'}
        src='Kardeşimle konuşacağım.'
        self.assertTrue(lexical_conflicts(src,'I will talk to my brother.','English',r))
        self.assertFalse(lexical_conflicts(src,'I will talk to my sibling.','English',r))
        self.assertFalse(lexical_conflicts('Erkek kardeşimle konuşacağım.','I will talk to my brother.','English',r))
        src='Hän saapuu vasta perjantaina.'
        hint=b._lexical_review_hint(src,{'source_language':'fi'})
        self.assertIn('no grammatical sex',hint)
        self.assertIn('not until',hint)

    def test_source_language_hints_preserve_specificity_and_gender(self):
        hint=b._lexical_review_hint('Ayşe komşusuna kitabı bıraktı, sonra onu geri alacak.',{'source_language':'tr'})
        self.assertIn('neither this noun nor Turkish possessive suffixes',hint)
        self.assertIn('take back or retrieve',hint)
        self.assertIn('no grammatical sex',hint)
        self.assertEqual(b._lexical_review_hint('Ayşe komşusuna kitabı bıraktı.',{'source_language_candidates':['tr','az']}),'')
        self.assertIn('female neighbor',b._lexical_review_hint('Aiutò la sua vicina.',{'source_language':'it'}))
        self.assertIn('do not invent ownership',b._lexical_review_hint('Deve ritrovare il cane.',{'source_language':'it'}))
        hint=b._lexical_review_hint('Do not count the wooden box twice.',{'source_language':'en'})
        self.assertIn('two times exactly',hint)
        self.assertIn('material specified',hint)

    def test_wrong_independent_consensus_cannot_publish_narrowed_gender(self):
        c=Mock()
        source='Adikku sedang tidur.'
        raw='My younger sibling is asleep.'
        wrong='My younger sister is asleep.'
        result=b._adjudicate_edit(c,'test','English',source,raw,wrong,wrong,[],lambda:False,
                                  calendar_receipt={'pair':'id-en'})
        self.assertEqual(result[:2],('uncertain',raw))
        self.assertIn('lexical evidence',result[2])
        c.chat.assert_not_called()

    def test_agreement_is_not_evidence_for_lexically_contrasting_edit(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='민수가 책을 빌려주었다.'
        raw='Minsu lent the book.'
        wrong='Minsu borrowed the book.'
        c.chat.return_value=json.dumps({'status':'draft','draft':raw,'note':'빌려주었다 denotes lending, not borrowing.'},ensure_ascii=False)
        result=b._adjudicate_edit(c,'test','English',source,raw,wrong,wrong,[],lambda:False,
                                  calendar_receipt={'source_language':'ko'})
        self.assertEqual(result[:2],('draft',raw))
        self.assertIn('lend to another',c.chat.call_args.args[1])
        self.assertEqual(c.chat.call_args.kwargs['triad_role'],'receptionist')

    def test_reviewer_unchanged_conflict_retries_without_hardcoded_translation(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='De lichten zijn gedoofd.'
        wrong='The lights have been dimmed.'
        good='The lights are off.'
        receipt={'pair':'nl-en','draft':wrong,'archive_sha256':'a'*64}
        c.chat.side_effect=[
            json.dumps({'status':'draft','draft':wrong,'note':''}),
            json.dumps({'status':'draft','draft':good,'note':'gedoofd means extinguished'}),
            json.dumps({'status':'draft','draft':good,'note':'gedoofd means extinguished, not dimmed'}),
        ]
        with patch.object(b,'_protected_names',return_value=[]),patch.object(b,'_independent_specialist_draft',return_value=good):
            result=b._review_specialist_draft(c,'test','English',source,receipt,lambda:False)
        self.assertEqual(result[:2],('draft',good))
        self.assertIn('Source lexical discrepancy',c.chat.call_args_list[1].args[1])
        self.assertIn('gedoofd',c.chat.call_args_list[1].args[1])
        self.assertNotIn('candidate_b',c.chat.call_args_list[1].args[1])


    def test_spatial_lexical_contrasts_are_source_bound(self):
        r={'source_language':'en'}
        self.assertTrue(lexical_conflicts('The basement is dry.','La subtegmento estas seka.','Esperanto',r))
        self.assertFalse(lexical_conflicts('The basement is dry.','La kelo estas seka.','Esperanto',r))
        self.assertFalse(lexical_conflicts('The attic is above the basement.','La subtegmento estas super la kelo.','Esperanto',r))
        self.assertTrue(lexical_conflicts('Wait in the shade.','Itxaron eguzkipean.','Basque',r))
        self.assertFalse(lexical_conflicts('Wait in the shade.','Itxaron itzalpean.','Basque',r))
        self.assertTrue(lexical_conflicts('The pond is small.','Urtegia txikia da.','Basque',r))
        self.assertFalse(lexical_conflicts('The pond is small.','Urmaela txikia da.','Basque',r))

    def test_separate_document_type_does_not_suppress_local_contradiction(self):
        context='Der Personalausweis liegt im Schrank. Der Reisepass ist in der Tasche.'
        r={'source_language':'de'}
        self.assertTrue(lexical_conflicts('Der Personalausweis liegt im Schrank.','Le passeport est dans le placard.','French',r,context=context))
        self.assertFalse(lexical_conflicts('Der Personalausweis liegt im Schrank.','La carte d’identité est dans le placard.','French',r,context=context))
        self.assertFalse(lexical_conflicts('Der Personalausweis liegt neben dem Reisepass.','La carte d’identité est à côté du passeport.','French',r,context=context))

    def test_adjudicator_reconsiders_confident_conflicting_candidate(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='Adikku sedang tidur.'
        wrong='My younger brother is asleep.'
        good='My younger sibling is asleep.'
        response=lambda status,draft: json.dumps({'status':status,'draft':draft,'note':'Adikku indicates a younger sibling.'})
        c.chat.side_effect=[response('draft',wrong),response('draft',good)]
        result=b._adjudicate_edit(c,'test','English',source,wrong,good,None,[],lambda:False,calendar_receipt={'source_language':'id'})
        self.assertEqual(result[:2],('draft',good))
        self.assertEqual(c.chat.call_count,2)
        self.assertIn('contradicts exact source lexical evidence',c.chat.call_args.args[1])

    def test_adjudicator_preserves_explicit_or_continued_uncertainty(self):
        c=Mock()
        c.completed_exchange.return_value=None
        source='동생이 왔다.'
        wrong='My younger sister came.'
        good='My younger sibling came.'
        for first,count in [('uncertain',1),('draft',2)]:
            c.reset_mock()
            c.chat.side_effect=[json.dumps({'status':first,'draft':wrong,'note':'동생 is a sibling.'},ensure_ascii=False),json.dumps({'status':'draft','draft':wrong,'note':'동생 is a sibling.'},ensure_ascii=False)]
            result=b._adjudicate_edit(c,'test','English',source,wrong,good,None,[],lambda:False,calendar_receipt={'source_language':'ko'})
            self.assertEqual(result[0],'uncertain')
            self.assertEqual(c.chat.call_count,count)


    def test_same_language_review_escalates_unresolved_technical_objects(self):
        from deepthort_local.translation_modern_morphology import MANIFEST_SHA256,model_name
        from hashlib import sha256
        import re
        src='The carpenter placed a chisel and mallet on the bench.'
        tokens=[]
        for match in re.finditer(r'\w+|[^\w\s]',src):
            w=match.group()
            tokens.append({'text':w,'start':match.start(),'end':match.end(),'pos':'NOUN' if w in ('carpenter','chisel','mallet','bench') else 'X','morph':'','entity':'','dep':'','head':0,'lemma':w.casefold()})
        digest=sha256(src.encode()).hexdigest()
        gram={'source_language':'en','source_sha256':digest,'manifest_sha256':MANIFEST_SHA256,'model':model_name('en'),'human_reviewed':False,'tokens':tokens}
        raw='Unverified target candidate.'
        r={'pair':'hymt3','source_language_candidates':['en'],'source_sha256':digest,'draft':raw,'roundtrip':'The carpenter put a brush and hammer on the bench.'}
        c=Mock()
        c.completed_exchange.return_value=None
        c.chat.return_value=json.dumps({'status':'uncertain','draft':raw,'note':'Chisel is not brush; check mallet and hammer in context.'})
        got=b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),r,gram,lambda:False)
        self.assertEqual(got[:2],('uncertain',raw))
        self.assertIn('Unresolved same-language',got[2])
        self.assertIn('source_noun_anchors_to_recheck',c.chat.call_args.args[1])
        self.assertEqual(c.chat.call_args.kwargs['triad_role'],'receptionist')
        self.assertIn('chisel',c.chat.call_args.args[1])
        # A verbatim candidate is required even if a model tries to rewrite.
        c.chat.return_value=json.dumps({'status':'draft','draft':'Unrelated candidate.','note':'Equivalent.'})
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),r,gram,lambda:False)[:2],('uncertain',raw))
        # Compact English verdict requires no target-language regeneration.
        c.chat.return_value=json.dumps({'status':'uncertain','draft':'different','note':'Chisel and brush are different.'})
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),r,gram,lambda:False)[:2],('uncertain',raw))
        self.assertNotIn(raw,c.chat.call_args.args[1])
        payload=json.loads(c.chat.call_args.args[1].split('TRANSLATION INPUT:\n',1)[1])
        self.assertEqual(payload['target'],'English')
        self.assertNotIn('candidate_a',payload)
        c.chat.return_value=json.dumps({'status':'draft','draft':'equivalent','note':'Equivalent descriptions.'})
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),r,gram,lambda:False)[:2],('draft',raw))
        c.chat.return_value=json.dumps({'status':'draft','draft':'different','note':'Contradictory status.'})
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),r,gram,lambda:False)[:2],('uncertain',raw))
        # The reverse may be a paraphrase, not a material contradiction.
        c.chat.return_value=json.dumps({'status':'draft','draft':raw,'note':'Same facts and technical terms in context.'})
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),r,gram,lambda:False)[:2],('draft',raw))
        c.reset_mock()
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft','Edited candidate.',''),r,gram,lambda:False)[:2],('draft','Edited candidate.'))
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),{**r,'source_sha256':'wrong'},gram,lambda:False)[:2],('draft',raw))
        self.assertEqual(b._check_roundtrip_content(c,'test','Romanian',src,('draft',raw,''),{**r,'roundtrip':src},gram,lambda:False)[:2],('draft',raw))
        c.chat.assert_not_called()

class RecentLexicalContrasts(unittest.TestCase):
    def test_material_object_and_number(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts as f
        r={'source_language':'en'}
        for src,bad,good,lang in [
            ('A blue scarf lay on the chair.','n Blou hemp lê op die stoel.','n Blou serp lê op die stoel.','Afrikaans'),
            ('The painting stayed in storage.','Sýningin var í geymslu.','Málverkið var í geymslu.','Icelandic'),
            ('A carpenter carried a table.','Dailidės nešė stalą.','Dailidė nešė stalą.','Lithuanian'),
        ]:
            self.assertTrue(f(src,bad,lang,r))
            self.assertFalse(f(src,good,lang,r))
        self.assertFalse(f('The painting was in an exhibition.','Málverkið var á sýningu.','Icelandic',r))
        self.assertFalse(f('The carpenter’s son carried the chair.','Dailidės sūnus nešė kėdę.','Lithuanian',r))
        self.assertFalse(f('A shirt and a scarf were on the bench.','n Hemp en n serp was op die bank.','Afrikaans',r))
class RecentSourceBoundPublicationAndFruit(unittest.TestCase):
    def test_korean_publication_and_source_movement(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts as f
        r={'source_language':'ko'}
        self.assertTrue(f('도서관에서 잡지를 가져왔다.', 'She brought a book from the library.', 'English',r))
        self.assertTrue(f('도서관에서 잡지를 가져왔다.', 'She is bringing a magazine to the library.', 'English',r))
        self.assertFalse(f('도서관에서 잡지를 가져왔다.', 'She brought a magazine from the library.', 'English',r))
        self.assertFalse(f('도서관에서 책과 잡지를 가져왔다.', 'She brought a book and a magazine from the library.', 'English',r))
    def test_swahili_quantity_and_fruit(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts as f
        r={'source_language':'sw'}
        for fruit in ('pears','maize','wheat','mangoes'):
            self.assertTrue(f('Vikapu vinne vya mapera.', 'Four baskets of '+fruit+'.', 'English',r))
        self.assertTrue(f('Vikapu vinne vya mapera.', 'Five baskets of guavas.', 'English',r))
        self.assertFalse(f('Vikapu vinne vya mapera.', 'Four baskets of guavas.', 'English',r))
        self.assertFalse(f('Mapera na maembe.', 'Guavas and mangoes.', 'English',r))
        self.assertFalse(f('Vikapu vinne na vitano.', 'Four and five baskets.', 'English',r))

class OccupationalTitleEvidence(unittest.TestCase):
    def test_no_unlicensed_rank(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts as f
        r={'source_language':'af'}
        for src,good,bad in [
            ('Die bibliotekaris pak die rakke.','The librarian arranges the shelves.','The library manager arranges the shelves.'),
            ('Die apteker lees die verslag.','The pharmacist reads the report.','The pharmacy assistant reads the report.'),
        ]:
            self.assertTrue(f(src,bad,'English',r))
            self.assertFalse(f(src,good,'English',r))
        self.assertFalse(f('Die apteker is ook die bestuurder.','The pharmacist is also the pharmacy manager.','English',r))
        self.assertFalse(f('Die bibliotekaris lees.','The library manager reads.','English',r,context='Sy is ook die hoofbestuurder.'))

    def test_terminology_source_only(self):
        from deepthort_local.translation_neural import specialist_terminology as f
        self.assertEqual(f('Die bibliotekaris lees die boek.','af','en'),(('bibliotekaris','librarian'),))
        self.assertEqual(f('Die engineer lees die boek.','af','en'),())
        self.assertEqual(f('Die apteker ontmoet die tandarts.','af','en'),(('apteker','pharmacist / chemist'),('tandarts','dentist')))
        self.assertEqual(f('Wat beteken die woord "apteker"?','af','en'),())
        self.assertEqual(f('Die apteker lees die verslag.','af','de'),())

class SwahiliCountedObjectEvidence(unittest.TestCase):
    def test_mixed_counted_objects_and_action(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts,swahili_utensil_phrases
        from deepthort_local.translation_neural import specialist_terminology
        src="Neema aliosha vijiko vinne na vikombe vitatu."
        rec={"source_language":"sw"}
        self.assertEqual(swahili_utensil_phrases(src),(("vijiko vinne",4,"spoons"),("vikombe vitatu",3,"cups")))
        self.assertEqual(specialist_terminology(src,"sw","en"),(("vijiko vinne","four spoons"),("vikombe vitatu","three cups")))
        self.assertFalse(lexical_conflicts(src,"Neema washed four spoons and three cups.","English",rec))
        self.assertTrue(lexical_conflicts(src,"Neema washed four bowls and three cups.","English",rec))
        self.assertTrue(lexical_conflicts(src,"Neema washed three spoons and four cups.","English",rec))
        self.assertTrue(lexical_conflicts(src,"Neema set down four spoons and three cups.","English",rec))
    def test_ambiguity_and_compounds(self):
        from deepthort_local.translation_lexical_evidence import swahili_utensil_phrases
        self.assertFalse(swahili_utensil_phrases("Alishinda vikombe vitatu katika mashindano."))
        self.assertFalse(swahili_utensil_phrases("Osha vijiko vitano na viwili."))
        self.assertFalse(swahili_utensil_phrases("Osha vijiko vitano na nusu."))
        self.assertFalse(swahili_utensil_phrases("Osha vikombe ishirini na vitatu."))
        self.assertFalse(swahili_utensil_phrases('Neno "vijiko vinne" lina maana gani?'))

class SwahiliLocativeEvidence(unittest.TestCase):
    def test_location_preservation(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts as f
        from deepthort_local.translation_neural import specialist_terminology as terms
        r={'source_language':'sw'}
        for src,good,bad in [
            ('Aliweka kalamu mezani.','They put the pen on the table.','They put the pen away.'),
            ('Asha alienda jikoni.','Asha went into the kitchen.','Asha went away.'),
            ('Vitabu viko kabatini.','The books are in the cabinet.','The books are there.'),
            ('Watoto walifika shuleni.','The children arrived at school.','The children arrived.'),
        ]:
            self.assertFalse(f(src,good,'English',r))
            self.assertTrue(f(src,bad,'English',r))
            self.assertTrue(terms(src,'sw','en'))
        self.assertFalse(f('Neno "kabatini" lina maana gani?', 'What does the word mean?', 'English',r))
        self.assertFalse(f('Aliimba jioni.', 'They sang in the evening.', 'English',r))
        self.assertTrue(f('Asha alimpa Baraka kalamu.', 'Asha gave Barak a pen.', 'English',r))

if __name__=='__main__':unittest.main()

class SourceLicensedNeutralPronoun(unittest.TestCase):
    def test_neutral_subject_modal_preserves_every_other_word(self):
        from deepthort_local.translation_lexical_evidence import neutral_subject_pronoun as f
        for src,code,draft,expected in [
            ('Gidala ni Neri ang tasa. Mobalik siya unya.','ceb','Neri carried the cup. She will return later.','Neri carried the cup. They will return later.'),
            ("Nahita boky i Tiana. Tsy nalainy ilay izy.",'mg','Tiana saw a book. He did not take it.','Tiana saw a book. They did not take it.'),
        ]:
            self.assertEqual(f(src,draft,'English',{'source_language':code}),expected)
        self.assertEqual(f('Gidala ni Neri ang tasa. Mobalik siya unya.','Neri carried the cup. She returns later.','English',{'source_language':'ceb'}),'Neri carried the cup. She returns later.')
        self.assertEqual(f('Gidala ni Neri ang tasa. Mobalik siya unya.','Neri carried the cup. She will return later.','English',{'source_language':'ceb'},context='Si Neri usa ka babaye.'),'Neri carried the cup. She will return later.')
        self.assertEqual(f('Mobalik siya unya.','She will return later.','English',{'source_language':'ceb'}),'She will return later.')

    def test_glossary_metadata_is_not_translation(self):
        from deepthort_local.translation_lexical_evidence import lexical_conflicts as f
        r={'source_language':'sw'}
        self.assertTrue(f('Alinunua vitabu sita.', 'They bought six (numeral component; preserve quantity and compound context) books.', 'English',r))
        self.assertTrue(f('Alinunua machungwa.', 'They bought dates.', 'English',r))
        self.assertFalse(f('Alinunua machungwa.', 'They bought oranges.', 'English',r))

class RelativeDayKinshipAndWetnessEvidence(unittest.TestCase):
    def test_relative_day_is_not_yesterday(self):
        receipt={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Tulifika juzi.', 'We arrived yesterday.', 'English', receipt))
        self.assertFalse(lexical_conflicts('Tulifika juzi.', 'We arrived two days ago.', 'English', receipt))
        self.assertFalse(lexical_conflicts('Tulifika juzi.', 'We arrived the day before yesterday.', 'English', receipt))
    def test_source_kinship_and_concrete_fruit(self):
        receipt={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Baba alipika wali.', 'Four cooked rice.', 'English', receipt))
        self.assertFalse(lexical_conflicts('Baba alipika wali.', 'Dad cooked rice.', 'English', receipt))
        self.assertTrue(lexical_conflicts('Ameleta maembe.', 'They brought horns.', 'English', receipt))
        self.assertFalse(lexical_conflicts('Ameleta maembe.', 'They brought mangoes.', 'English', receipt))
    def test_wetness_not_age(self):
        receipt={'source_language':'mg'}
        self.assertTrue(lexical_conflicts('Lena ny akanjo.', 'The clothes are old.', 'English', receipt))
        self.assertFalse(lexical_conflicts('Lena ny akanjo.', 'The clothes are wet.', 'English', receipt))

class SourcePredicateAndContinuationEvidence(unittest.TestCase):
    def test_cebuano_subject_marker_and_past_tense(self):
        from deepthort_local.translation_lexical_evidence import neutral_subject_pronoun as normalize
        r={'source_language':'ceb'}
        src='Nagdala si Mara og libro. Gibilin niya kini sa eskwelahan.'
        draft='Mara brought a book. She left it at school.'
        self.assertEqual(normalize(src,draft,'English',r),'Mara brought a book. They left it at school.')
        self.assertEqual(normalize(src,draft,'English',r,context='Si Mara usa ka babaye.'),draft)
        other='Nagdala si Mara og libro. Gibilin ni Jose kini sa eskwelahan.'
        self.assertEqual(normalize(other,draft,'English',r),draft)
    def test_finite_verb_and_kinship(self):
        r={'source_language':'sw'}
        self.assertTrue(lexical_conflicts('Dada alipika wali. Akala wali.', 'Dada cooked rice. She took rice.', 'English',r))
        self.assertFalse(lexical_conflicts('Dada alipika wali. Akala wali.', 'Sister cooked rice. She ate rice.', 'English',r))
        self.assertTrue(lexical_conflicts('Dada alipika wali. Akala wali.', 'Sister cooked rice. He ate rice.', 'English',r))
        self.assertFalse(lexical_conflicts('Tulilala jana.', 'We slept yesterday.', 'English',r))
    def test_malagasy_wetness_and_relative_time(self):
        r={'source_language':'mg'}
        self.assertTrue(lexical_conflicts('Lena ny kiraro omaly.', 'The shoes were cold.', 'English',r))
        self.assertFalse(lexical_conflicts('Lena ny kiraro omaly.', 'The shoes were damp yesterday.', 'English',r))
    def test_counted_objects_and_implicit_female_subject(self):
        r={'source_language':'ceb'}
        self.assertTrue(lexical_conflicts('Nagpalit siya og tulo ka libro.', 'They bought a book.', 'English',r))
        self.assertFalse(lexical_conflicts('Nagpalit siya og tulo ka libro.', 'They bought three books.', 'English',r))
        self.assertTrue(lexical_conflicts('Akala wali.', 'He ate rice.', 'English',{'source_language':'sw'},context='Dada alipika wali. Akala wali.'))
        self.assertFalse(lexical_conflicts('Akala wali.', 'She ate rice.', 'English',{'source_language':'sw'},context='Dada alipika wali. Akala wali.'))

class NeutralReferenceAndLoanEvidence(unittest.TestCase):
    def test_cebuano_neutral_sibling_and_possessive(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as normalize
        r={'source_language':'ceb'}
        src='Gidala ni Mara ang tasa. Gihatag niya kini sa iyang igsoon.'
        draft='Mara carried the cup. She gave it to her sister.'
        expected='Mara carried the cup. They gave it to their sibling.'
        self.assertTrue(lexical_conflicts(src,draft,'English',r))
        self.assertEqual(normalize(src,draft,'English',r),expected)
        self.assertFalse(lexical_conflicts(src,expected,'English',r))
        self.assertEqual(normalize(src,draft,'English',r,context='Si Mara usa ka babaye.'),draft)
        other='Gidala ni Mara ang tasa. Gihatag ni Jose kini sa iyang igsoon.'
        self.assertEqual(normalize(other,draft,'English',r),draft)
        present='Mara carries the cup. She gives it to her sister.'
        self.assertEqual(normalize(src,present,'English',r),present)

    def test_malagasy_referent_and_locative(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as normalize,malagasy_metalinguistic
        r={'source_language':'mg'}
        src="Nahita boky i Tiana. Nomeny an'i Miro ilay izy, ary novakiny ny taratasy."
        draft='Tiana saw a book. He gave it to Miro, and he read the letter.'
        expected='Tiana saw a book. They gave it to Miro, and they read the letter.'
        self.assertEqual(normalize(src,draft,'English',r),expected)
        self.assertFalse(lexical_conflicts(src,expected,'English',r))
        self.assertTrue(lexical_conflicts(src,expected.replace('Miro','someone'),'English',r))
        loc='Nividy tavoahangy i Nala teny am-baravarana.'
        self.assertFalse(malagasy_metalinguistic(loc))
        self.assertTrue(lexical_conflicts(loc,'Someone bought a bottle at the door.','English',r))
        self.assertFalse(lexical_conflicts(loc,'Nala bought a bottle at the door.','English',r))
        self.assertTrue(malagasy_metalinguistic('Inona ny dikany ny teny?'))

    def test_swahili_direction_and_return(self):
        from deepthort_local.translation_neural import specialist_terminology
        r={'source_language':'sw'}
        src='Asha aliazima kalamu kutoka kwa daktari. Aliirudisha kesho yake.'
        good='Asha borrowed a pen from the doctor. They returned it the next day.'
        self.assertFalse(lexical_conflicts(src,good,'English',r))
        self.assertTrue(lexical_conflicts(src,good.replace('borrowed','lent'),'English',r))
        self.assertTrue(lexical_conflicts(src,good.replace('returned it','kept it'),'English',r))
        self.assertFalse(lexical_conflicts('Asha aliazima kalamu.', 'Asha lent a pen.', 'English',r))
        self.assertTrue(any('borrow' in v for _,v in specialist_terminology(src,'sw','en')))


class DaypartObjectIdentityEvidence(unittest.TestCase):
    def test_cebuano_morning_not_dawn(self):
        r={'source_language':'ceb'}
        source='Naglakaw si Mila sa buntag.'
        self.assertFalse(lexical_conflicts(source,'Mila walked in the morning.','English',r))
        self.assertTrue(lexical_conflicts(source,'Mila walked at dawn.','English',r))
        self.assertFalse(lexical_conflicts('Naglakaw si Mila sa kaadlawon.','Mila walked at dawn.','English',r))

    def test_swahili_time_plural_object_and_gender(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as normalize
        r={'source_language':'sw'}
        src='Jioni Salim aliazima vikombe kutoka kwa jirani wake. Alivirudisha asubuhi iliyofuata.'
        good='In the evening, Salim borrowed cups from their neighbor. They returned them the following morning.'
        self.assertFalse(lexical_conflicts(src,good,'English',r))
        for bad in (good.replace('In the evening, ',''),good.replace('them','something'),good.replace('following morning','morning'),good.replace('They returned','He returned')):
            self.assertTrue(lexical_conflicts(src,bad,'English',r),bad)
        raw=good.replace('their neighbor','his neighbor').replace('They returned','He returned')
        self.assertEqual(normalize(src,raw,'English',r),good)
        self.assertEqual(normalize(src,raw,'English',r,context='Salim ni mwanamume.'),raw)

    def test_malagasy_key_vs_password(self):
        r={'source_language':'mg'}
        src='Nividy lakile i Sari.'
        self.assertFalse(lexical_conflicts(src,'Sari bought a key.','English',r))
        self.assertTrue(lexical_conflicts(src,'Sari bought a password.','English',r))

class AlignedMovementDeadlineEvidence(unittest.TestCase):
    def test_cebuano_carry_then_leave(self):
        from deepthort_local.translation_neural import specialist_terminology
        r={'source_language':'ceb'}
        source='Gidala ni Rosa ang libro sa balay. Gibilin niya kini didto.'
        good='Rosa carried the book home. They left it there.'
        self.assertFalse(lexical_conflicts(source,good,'English',r))
        self.assertTrue(lexical_conflicts(source,good.replace('carried','left'),'English',r))
        self.assertIn(('gidala','carry / take / bring'),specialist_terminology(source,'ceb','en'))

    def test_swahili_deadline_and_named_participant(self):
        from deepthort_local.translation_neural import specialist_terminology
        r={'source_language':'sw'}
        src='Asubuhi Neema alipokea barua. Aliirudisha kabla ya adhuhuri.'
        good='In the morning, Neema received a letter. They returned it before noon.'
        self.assertFalse(lexical_conflicts(src,good,'English',r))
        self.assertTrue(lexical_conflicts(src,good.replace('noon','dawn'),'English',r))
        self.assertTrue(lexical_conflicts(src,good.replace('Neema','Grace'),'English',r))
        self.assertIn(('adhuhuri','noon / midday'),specialist_terminology(src,'sw','en'))
        self.assertIn(('Neema','Neema'),specialist_terminology(src,'sw','en'))
        self.assertFalse(lexical_conflicts('Neema alifika kabla ya alfajiri.','Neema arrived before dawn.','English',r))

    def test_source_bound_deadline_repair(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        src='Musa alifunga duka baada ya alfajiri.'
        self.assertEqual(edit(src,'Musa closed the shop after noon.','English',r),'Musa closed the shop after dawn.')
        self.assertEqual(edit(src,'Musa closed the shop before noon.','English',r),'Musa closed the shop before noon.')
        ambiguous='Musa alifunga duka asubuhi baada ya adhuhuri.'
        self.assertEqual(edit(ambiguous,'Musa closed the shop after dawn.','English',r),'Musa closed the shop after dawn.')
        self.assertEqual(edit('Musa alifika kabla ya adhuhuri.','Musa arrived before dawn. Then left.','English',r),'Musa arrived before dawn. Then left.')

    def test_derived_receipt_alignment(self):
        from deepthort_local.book_translation import specialist_comparison_candidate
        src='Asubuhi Rafi alipokea sahani. Aliirudisha kabla ya adhuhuri.'
        raw='In the morning Rafi received a plate. He returned it before dawn.'
        receipt={'source_language':'sw','draft':raw,'aligned_units':[
            {'source':'Asubuhi Rafi alipokea sahani.','draft':'In the morning Rafi received a plate.'},
            {'source':'Aliirudisha kabla ya adhuhuri.','draft':'He returned it before dawn.'}]}
        revised,rows=specialist_comparison_candidate(src,receipt,'English')
        self.assertEqual(revised,'In the morning Rafi received a plate. They returned it before noon.')
        self.assertEqual(receipt['draft'],raw)
        self.assertEqual(receipt['aligned_units'][1]['draft'],'He returned it before dawn.')
        self.assertEqual(rows[1]['draft'],'They returned it before noon.')

class VisayanSharedAndEsperantoEvidence(unittest.TestCase):
    def test_neutrality_survives_related_language_ambiguity(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        from hashlib import sha256
        source='Gipalit ni Aki ang upat ka tasa. Gibilin niya ang usa.'
        raw='Aki bought four cups. She left one.'
        candidate='Aki bought four cups. They left one.'
        r={'source_language':'ceb','source_language_candidates':['ceb','hil'],'draft':raw,
           'source_sha256':sha256(source.encode()).hexdigest()}
        self.assertTrue(lexical_conflicts(source,raw,'English',r))
        self.assertEqual(source_licensed_comparison_postedit(source,raw,'English',r),candidate)
        self.assertEqual(b.specialist_comparison_candidate(source,r,'English')[0],candidate)
        self.assertEqual(r['draft'],raw)
        self.assertFalse(lexical_conflicts(source,candidate,'English',r))
        self.assertEqual(source_licensed_comparison_postedit(source,raw,'English',r,context='Si Aki isa ka babaye.'),raw)
        other=dict(r,source_language_candidates=['ceb','hil','war'])
        self.assertEqual(source_licensed_comparison_postedit(source,raw,'English',other),raw)
        # Shared check must not activate unrelated Cebuano-only rules.
        self.assertFalse(lexical_conflicts('Nagpalit siya og tulo ka libro.','They bought a book.','English',r))
    def test_esperanto_direction_senses_and_strict_deadlines(self):
        r={'source_language':'eo'}
        for src,bad,correct in [
            ('Hieraŭ, Ada pruntis tri krajonojn al kolego.','Yesterday, Ada borrowed three pencils from a colleague.','Yesterday, Ada lent three pencils to a colleague.'),
            ('Oni pruntis ilojn de najbaro.','They lent tools to a neighbor.','They borrowed tools from a neighbor.'),
            ('Mi redonos ĝin antaŭ lundo.','I will return it by Monday.','I will return it before Monday.'),
        ]:
            self.assertTrue(lexical_conflicts(src,bad,'English',r))
            self.assertFalse(lexical_conflicts(src,correct,'English',r))
        self.assertFalse(lexical_conflicts('Mi pruntis librojn.','I borrowed books.','English',r))
        self.assertFalse(lexical_conflicts('Mi pruntis librojn al mi.','I lent books to myself.','English',r))
        self.assertFalse(lexical_conflicts('Mi pruntis libron al amiko kaj pruntis ilojn de kolego.','I lent a book to a friend and borrowed tools from a colleague.','English',r))
        self.assertFalse(lexical_conflicts('Mi redonos ĝin ĝis lundo.','I will return it by Monday.','English',r))
    def test_swahili_named_temporal_opening_is_fluent(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        src='Asubuhi Amani alinunua mkate.'
        r={'source_language':'sw'}
        self.assertEqual(source_licensed_comparison_postedit(src,'Morning Amani bought bread.','English',r),'In the morning, Amani bought bread.')
        self.assertEqual(source_licensed_comparison_postedit(src,'This morning Amani bought bread.','English',r),'This morning Amani bought bread.')
        self.assertEqual(source_licensed_comparison_postedit(src,'Morning Chidi bought bread.','English',r),'Morning Chidi bought bread.')
    def test_cebuano_excluded_location_preserves_polarity(self):
        r={'source_language':'ceb'}
        src='Dad-on ni Mateo ang libro ngadto sa balay, dili sa opisina.'
        self.assertTrue(lexical_conflicts(src,'Mateo will bring the book to the house, to the office.','English',r))
        self.assertFalse(lexical_conflicts(src,'Mateo will bring the book home, not to the office.','English',r))
        self.assertFalse(lexical_conflicts(src,'Mateo will bring the book home rather than to the office.','English',r))
        self.assertFalse(lexical_conflicts('Dad-on ni Mateo ang libro ngadto sa balay ug sa opisina.','Mateo will bring the book to the house and office.','English',r))
    def test_swahili_bare_daypart_omission_is_aligned_and_source_bound(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        src='Jioni Neema alipika wali. Asubuhi Zawadi alisoma kitabu.'
        raw='Neema cooked rice. Zawadi read a book.'
        desired='In the evening, Neema cooked rice. In the morning, Zawadi read a book.'
        self.assertEqual(edit(src,raw,'English',r),desired)
        self.assertFalse(lexical_conflicts(src,desired,'English',r))
        # Same word in another sentence is not evidence for the omitted one.
        self.assertTrue(lexical_conflicts('Asubuhi Neema alipika wali. Asubuhi Zawadi alisoma kitabu.',
                        'Neema cooked rice. In the morning, Zawadi read a book.','English',r))
        self.assertEqual(edit('Asubuhi Neema alipika wali.','Neema cooked rice.','English',r),
                         'In the morning, Neema cooked rice.')
        for source,target in [
            ('Asubuhi Neema alipika wali.','Zawadi cooked rice.'),
            ('Asubuhi Neema alipika wali.','Neema cooked rice yesterday.'),
            ('Asubuhi Neema alipika wali.','Neema cooked rice at dawn.'),
            ('Asubuhi Neema alipika wali baada ya saa mbili.','Neema cooked rice.'),
            ('Asubuhi Neema alipika wali. Jioni Zawadi alisoma kitabu.','Neema cooked rice and Zawadi read a book.'),
        ]:
            self.assertEqual(edit(source,target,'English',r),target)
    def test_esperanto_bounded_comparison_repair_keeps_raw_and_arguments(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        r={'source_language':'eo'}
        src='Hieraŭ, Ada pruntis tri krajonojn al kolego. La kolego redonos ilin antaŭ mardo.'
        raw='Yesterday, Ada borrowed three pencils from a colleague. The colleague will return them by Tuesday.'
        expected='Yesterday, Ada lent three pencils to a colleague. The colleague will return them before Tuesday.'
        self.assertEqual(source_licensed_comparison_postedit(src,raw,'English',r),expected)
        self.assertFalse(lexical_conflicts(src,expected,'English',r))
        src2='Mi pruntis ilojn de najbaro.'
        self.assertEqual(source_licensed_comparison_postedit(src2,'I lent tools to a neighbor.','English',r),'I borrowed tools from a neighbor.')
        self.assertEqual(source_licensed_comparison_postedit('Mi pruntis ilojn al mi.','I borrowed tools for myself.','English',r),'I borrowed tools for myself.')
        complex='Yesterday, Ada borrowed three pencils from a colleague who works nearby. The colleague will return them by Tuesday.'
        self.assertEqual(source_licensed_comparison_postedit(src,complex,'English',r),'Yesterday, Ada borrowed three pencils from a colleague who works nearby. The colleague will return them before Tuesday.')

    def test_swahili_after_daybreak_keeps_relation(self):
        r={'source_language':'sw'}
        src='Zuri alifungua dirisha baada ya alfajiri.'
        self.assertTrue(lexical_conflicts(src,'Zuri opened the window at dawn.','English',r))
        self.assertFalse(lexical_conflicts(src,'Zuri opened the window after daybreak.','English',r))
        self.assertFalse(lexical_conflicts('Zuri alifika alfajiri.','Zuri arrived at dawn.','English',r))

    def test_esperanto_name_and_passive_abstention(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        r={'source_language':'eo'}
        src='Hieraŭ, Emilia pruntis du plumojn al najbaro.'
        self.assertTrue(lexical_conflicts(src,'Yesterday, Emily lent two pens to a neighbor.','English',r))
        self.assertFalse(lexical_conflicts(src,'Yesterday, Emilia lent two pens to a neighbor.','English',r))
        raw='Yesterday, Emilia was borrowed two pens from a neighbor.'
        self.assertEqual(source_licensed_comparison_postedit(src,raw,'English',r),raw)

class SwahiliBareRoleReference(unittest.TestCase):
    def test_neutral_bare_role_with_following_return(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        source='Jioni Nuru alipokea vitabu kutoka kwa mwalimu. Alivirudisha asubuhi.'
        draft='In the evening Nuru received books from his teacher. She returned them in the morning.'
        good='In the evening Nuru received books from a teacher. They returned them in the morning.'
        self.assertEqual(edit(source,draft,'English',r),good)
        self.assertFalse(lexical_conflicts(source,good,'English',r))
        self.assertEqual(edit(source,draft,'English',r,context='Nuru ni mwanamke.'),draft)
        self.assertEqual(edit(source,draft.replace('teacher','doctor'),'English',r),draft.replace('teacher','doctor'))
        self.assertEqual(edit(source.replace('mwalimu.','mwalimu wake.'),draft,'English',r),good.replace('a teacher','their teacher'))

class SwahiliReturnConcordEvidence(unittest.TestCase):
    def test_past_singular_object_and_relative_day(self):
        r={'source_language':'sw'}
        source='Kito alipokea kalamu. Aliirudisha kesho yake.'
        good='Kito received a pen. They returned it the next day.'
        self.assertFalse(lexical_conflicts(source,good,'English',r))
        for bad in (good.replace('returned it','returned something'),
                    good.replace('returned it','returned'),
                    good.replace('returned it','will return it'),
                    good.replace('next day','tomorrow')):
            self.assertTrue(lexical_conflicts(source,bad,'English',r),bad)
        self.assertFalse(lexical_conflicts('Atakirudisha kesho.','They will return it tomorrow.','English',r))

    def test_yake_human_role_possessive(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as edit
        r={'source_language':'sw'}
        source='Tunu alipokea kalamu kutoka kwa rafiki yake. Aliirudisha asubuhi.'
        draft='Tunu received a pen from her friend. She returned it in the morning.'
        self.assertEqual(edit(source,draft,'English',r),
                         'Tunu received a pen from their friend. They returned it in the morning.')

class TransitiveAndCountedEvidenceTests(unittest.TestCase):
    def test_sw_locative_and_transitive_concord_in_aligned_clauses(self):
        sw={'source_language':'sw'}
        # Independent regression examples, not acceptance passages.
        src='Amina alinunua kitabu. Kesho yake alikipeleka sokoni.'
        self.assertTrue(any('market' in i for i in lexical_conflicts(src,'Amina bought a book. The next day they took it to a street.','English',sw)))
        self.assertTrue(any('transitive' in i for i in lexical_conflicts(src,'Amina bought a book. The next day they went to the market.','English',sw)))
        self.assertFalse(lexical_conflicts(src,'Amina bought a book. The next day they took it to the market.','English',sw))
        self.assertTrue(any('chronology' in i for i in lexical_conflicts('Jana alifungua dirisha. Alilifunga.','Yesterday they opened a window. They had shut it.','English',sw)))
        self.assertFalse(lexical_conflicts('Jana alifungua dirisha. Alilifunga.','Yesterday they opened a window. They shut it.','English',sw))
        self.assertFalse(lexical_conflicts('Walikwenda sokoni.','They went to the market.','English',sw))

    def test_cebuano_daypart_and_counted_bedding(self):
        ceb={'source_language':'ceb'}
        src='Magdala sila og tulo ka habol sa hapon.'
        self.assertTrue(any('daypart' in i for i in lexical_conflicts(src,'They will carry three blankets.','English',ceb)))
        self.assertTrue(any('counted habol' in i for i in lexical_conflicts(src,'They will carry three bags in the afternoon.','English',ceb)))
        self.assertFalse(lexical_conflicts(src,'They will carry three blankets in the afternoon.','English',ceb))
        self.assertFalse(lexical_conflicts('Ang habol usa ka pulong.','Habol is a word.','English',ceb))

    def test_independent_term_conditioning(self):
        from deepthort_local.translation_neural import specialist_terminology
        sw=dict(specialist_terminology('Amina alinunua kitabu. Alikipeleka sokoni.','sw','en'))
        self.assertEqual(sw['alikipeleka'],'took it')
        self.assertIn('market',sw['sokoni'])
        ceb=dict(specialist_terminology('Magdala sila og tulo ka habol sa hapon.','ceb','en'))
        self.assertIn('blanket',ceb['habol'])
        self.assertIn('afternoon',ceb['hapon'])

class SwahiliNeutralTemporalAction(unittest.TestCase):
    def test_distinct_finite_actions_without_object_concord(self):
        sw={'source_language':'sw'}
        src='Jioni Sifa alifungua mlango. Alifunga dirisha.'
        good='In the evening Sifa opened the door. They closed the window.'
        self.assertFalse(lexical_conflicts(src,good,'English',sw))
        self.assertTrue(any('fungua' in i for i in lexical_conflicts(src,good.replace('opened','closed'),'English',sw)))
        self.assertTrue(any('funga' in i for i in lexical_conflicts(src,good.replace('closed','opened'),'English',sw)))
        from deepthort_local.translation_neural import specialist_terminology
        self.assertEqual(dict(specialist_terminology(src,'sw','en'))['alifungua'],'opened')
        self.assertEqual(dict(specialist_terminology(src,'sw','en'))['alifunga'],'closed')

    def test_temporal_neutral_reference_and_explicit_gender(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as edit
        sw={'source_language':'sw'}
        src='Nuru alipokea zawadi. Kesho ataipeleka nyumbani.'
        raw='Nuru received a gift. Tomorrow she will take it home.'
        self.assertEqual(edit(src,raw,'English',sw),'Nuru received a gift. Tomorrow they will take it home.')
        self.assertEqual(edit(src,raw,'English',sw,context='Nuru ni mwanamke.'),raw)
        self.assertEqual(edit(src,raw.replace('Tomorrow','Yesterday'),'English',sw),raw.replace('Tomorrow','Yesterday'))

class NeutralContrastAndTemporalContinuation(unittest.TestCase):
    def test_cebuano_single_negative_contrast(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as edit
        r={'source_language':'ceb'}
        src='Gidala ni Lino ang duha ka payong, apan wala niya dad-a ang bag.'
        raw='Lino brought two umbrellas, but he did not bring the bag.'
        good='Lino brought two umbrellas, but they did not bring the bag.'
        self.assertEqual(edit(src,raw,'English',r),good)
        self.assertEqual(edit(src,raw,'English',r,context='Lino usa ka lalaki.'),raw)
        self.assertEqual(edit(src.replace('niya','ni Berto'),raw,'English',r),raw)
        self.assertEqual(edit(src,raw.replace('but','and'),'English',r),raw.replace('but','and'))

    def test_swahili_later_and_future_contraction(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as edit
        r={'source_language':'sw'}
        src='Juma alifungua mlango. Baadaye alifunga mlango.'
        raw='Juma opened the door. Then he closed the door.'
        self.assertEqual(edit(src,raw,'English',r),'Juma opened the door. Then they closed the door.')
        self.assertEqual(edit(src,raw,'English',r,context='Juma ni mwanamume.'),raw)
        src='Juma alipokea barua. Kesho ataipeleka ofisini.'
        raw="Juma received a letter. Tomorrow she'll take it to the office."
        self.assertEqual(edit(src,raw,'English',r),'Juma received a letter. Tomorrow they will take it to the office.')

class RepeatedActionAndNeutralConcordEvidence(unittest.TestCase):
    def test_cebuano_purchase_action_checked_per_clause(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        receipt={'source_language':'ceb'}
        source='Gipalit ni Ramon ang sapatos, pero wala niya palita ang payong.'
        wrong='Ramon purchased the shoes, but they did not polish the umbrella.'
        good='Ramon purchased the shoes, but they did not purchase the umbrella.'
        self.assertTrue(any('purchase contrast' in x for x in lexical_conflicts(source,wrong,'English',receipt)))
        self.assertFalse(lexical_conflicts(source,good,'English',receipt))
        self.assertEqual(source_licensed_comparison_postedit(source,wrong,'English',receipt),good)
        # Different source action: do not force lexical repetition.
        other='Gipalit ni Ramon ang sapatos, pero wala niya gidala ang payong.'
        self.assertEqual(source_licensed_comparison_postedit(other,wrong,'English',receipt),wrong)
        # Source quotation: no automated rewrite.
        quoted='“'+source+'”'
        self.assertEqual(source_licensed_comparison_postedit(quoted,wrong,'English',receipt),wrong)

    def test_swahili_neutral_reading_and_explicit_writing_object(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        receipt={'source_language':'sw'}
        source='Jana Neema alisoma ripoti. Kesho ataiandika.'
        good='Yesterday Neema read the report. Tomorrow they will write it.'
        gendered='Yesterday Neema read the report. Tomorrow she will write it.'
        missing='Yesterday Neema read the report. Tomorrow they will write.'
        self.assertTrue(any('natural sex' in x for x in lexical_conflicts(source,gendered,'English',receipt)))
        self.assertFalse(lexical_conflicts(source,good,'English',receipt))
        self.assertTrue(any('explicit patient' in x for x in lexical_conflicts(source,missing,'English',receipt)))
        self.assertEqual(source_licensed_comparison_postedit(source,gendered,'English',receipt),good)
        explicit='Jana mama Neema alisoma ripoti. Kesho ataiandika.'
        self.assertEqual(source_licensed_comparison_postedit(explicit,gendered,'English',receipt),gendered)

    def test_swahili_neutrality_not_limited_to_specific_verb_roots(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit
        receipt={'source_language':'sw'}
        for source,draft,good in (
            ('Mosi alipokea barua. Kisha aliisoma.', 'Mosi received a letter. Then he read it.', 'Mosi received a letter. Then they read it.'),
            ('Amani alinunua kalamu. Baadaye aliiuza.', 'Amani bought a pen. Later she sold it.', 'Amani bought a pen. Later they sold it.'),
            ('Pendo alibeba kikapu. Kisha alikiweka mezani.', 'Pendo carried a basket. Then she put it on the table.', 'Pendo carried a basket. Then they put it on the table.'),
        ):
            with self.subTest(source=source):
                self.assertTrue(any('natural sex' in x for x in lexical_conflicts(source,draft,'English',receipt)))
                self.assertEqual(source_licensed_comparison_postedit(source,draft,'English',receipt),good)
                self.assertFalse(any('natural sex' in x for x in lexical_conflicts(source,good,'English',receipt)))
                self.assertEqual(source_licensed_comparison_postedit(source,draft,'English',receipt,context='Pendo ni mwanamke.'),draft)
        # A distinct named subject in the second sentence is not a
        # continuation: no forced gender edit for that pattern.
        source='Amani alinunua kalamu. Baadaye Mosi aliiuza.'
        draft='Amani bought a pen. Later Mosi sold it.'
        self.assertEqual(source_licensed_comparison_postedit(source,draft,'English',receipt),draft)

class ParticipantRetentionAndSharedContrast(unittest.TestCase):
    def test_swahili_neutral_past_action_and_name_retention(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as edit,retry_retains_source_participants as retains
        r={'source_language':'sw'}
        src='Neema alipokea zawadi. Kisha aliisogeza.'
        raw='Neema received a gift. Then she moved it.'
        self.assertEqual(edit(src,raw,'English',r),'Neema received a gift. Then they moved it.')
        self.assertFalse(retains(src,raw,'The grace received a gift. Then it moved it.',r))
        self.assertTrue(retains(src,raw,'Neema received a gift. Then they moved it.',r))
        self.assertEqual(edit(src,raw,'English',r,context='Neema ni mwanamke.'),raw)
        self.assertEqual(edit(src,raw.replace('moved','moves'),'English',r),raw.replace('moved','moves'))

    def test_shared_visayan_named_negative_contrast(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit as edit
        r={'source_language':'ceb','source_language_candidates':['ceb','hil']}
        src='Gihugas ni Lira ang plato, apan wala niya hugasa ang tasa.'
        raw='Lira washed the plate, but she did not wash the cup.'
        good='Lira washed the plate, but they did not wash the cup.'
        self.assertEqual(edit(src,raw,'English',r),good)
        self.assertTrue(any('preserve the participant' in h for h in lexical_conflicts(src,raw.replace('Lira','The person'),'English',r)))
        uncertain={'source_language':'ceb','source_language_candidates':['ceb','hil','tl']}
        self.assertEqual(edit(src,raw,'English',uncertain),raw)


class SourceBoundSwahiliActionsAndKinship(unittest.TestCase):
    def test_explicit_kinship_continuation_only(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        for src,raw,expected in (
            ('Dada yangu alisoma barua. Baadaye aliihifadhi.','My sister read the letter. Later he saved it.','My sister read the letter. Later she saved it.'),
            ('Kaka yangu alinunua kitabu. Kisha alikisoma.','My brother bought the book. Then she read it.','My brother bought the book. Then he read it.'),
        ):
            self.assertTrue(any('kinship antecedent' in x for x in lexical_conflicts(src,raw,'English',r)))
            self.assertEqual(edit(src,raw,'English',r),expected)
            self.assertEqual(edit(src,expected,'English',r),expected)
        src='Dada yangu aliona kaka. Baadaye alienda.'
        raw='My sister saw my brother. Later he went.'
        self.assertEqual(edit(src,raw,'English',r),raw)

    def test_physical_object_action_and_near_copy(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        self.assertTrue(any('physical material' in x for x in lexical_conflicts('Juma alikata kamba.','Juma rejected the rope.','English',r)))
        self.assertFalse(any('physical material' in x for x in lexical_conflicts('Juma alikata kamba.','Juma cut the rope.','English',r)))
        self.assertFalse(any('physical material' in x for x in lexical_conflicts('Juma alikata shauri.','Juma decided the matter.','English',r)))
        self.assertTrue(any('ordinary surface' in x for x in lexical_conflicts('Juma alifuta dirisha.','Juma swept the window away.','English',r)))
        self.assertFalse(any('ordinary surface' in x for x in lexical_conflicts('Juma alifuta dirisha.','Juma wiped the window.','English',r)))
        source='Zawadi alifungua dirisha. Kisha alilipangusa.'
        raw='Zawad opened the window. Then she polished it.'
        self.assertEqual(edit(source,raw,'English',r),'Zawadi opened the window. Then they polished it.')
        self.assertEqual(edit(source,raw.replace('polished','polishes'),'English',r),'Zawadi opened the window. Then she polishes it.')
        self.assertEqual(edit(source,'A gift opened the window. Then she polished it.','English',r),'A gift opened the window. Then she polished it.')

class SourceBoundShortTransitiveConcord(unittest.TestCase):
    def test_finite_object_concord_not_stress_support(self):
        from deepthort_local.translation_lexical_evidence import swahili_short_transitives as parse,source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        self.assertEqual(parse('Nilikunywa.')[0][-1],'')
        self.assertEqual(parse('Nilizila.')[0][-1],'them')
        self.assertEqual(parse('Nitakinywa.')[0][-1],'it')
        self.assertEqual(parse('Nilikunywa.')[0][2],'nywa')
        self.assertEqual(parse('Niliwala.')[0][-1],'plural animate object (them or plural you)')
        self.assertEqual(parse('Alinila.')[0][-1],'me')
        self.assertEqual(parse('Walitula.')[0][-1],'us')
        self.assertEqual(parse('Alimla.')[0][-1],'singular animate object (sex unspecified)')
        self.assertTrue(any('lexical action' in h for h in lexical_conflicts('Aliwala.','They prepared them.','English',r)))
        self.assertTrue(any('object concord' in h for h in lexical_conflicts('Aliwala.','They ate.','English',r)))
        self.assertFalse(lexical_conflicts('Aliwala.','They ate them.','English',r))
        self.assertEqual(edit('Aliwala.','They ate.','English',r),'They ate.')
        self.assertEqual(edit('Niliinunua. Kisha niliila.','I bought it. Then I ate.','English',r),'I bought it. Then I ate it.')
        self.assertEqual(edit('Nilizipika. Baadaye nilizila.','I cooked them. Later I ate.','English',r),'I cooked them. Later I ate them.')
        self.assertEqual(edit('Nilikunywa.','I drank.','English',r),'I drank.')
        self.assertEqual(edit('Niliinywa chai.','I drank tea.','English',r),'I drank tea.')
        self.assertEqual(edit('Niliinywa.','I drank the tea.','English',r),'I drank the tea.')
        self.assertEqual(edit('Niliinywa.','I drank it.','English',r),'I drank it.')
        self.assertEqual(edit('Niliinywa.','I ate.','English',r),'I ate.')
        self.assertEqual(edit('Niliinywa.','I drank.','English',r),'I drank it.')
        self.assertEqual(edit('“Niliinywa.”','“I drank.”','English',r),'“I drank.”')
        self.assertTrue(any('object concord' in h for h in lexical_conflicts('Nilivila.','I ate.','English',r)))
    def test_possible_name_is_diagnostic_not_rewrite(self):
        from deepthort_local.translation_lexical_evidence import swahili_possible_names as names,source_licensed_comparison_postedit as edit
        r={'source_language':'sw'}
        self.assertEqual(names('Furaha alifunga dirisha.'),('Furaha',))
        self.assertEqual(names('Dereva alifunga dirisha.'),())
        self.assertEqual(names('Paka alifungua mlango.'),())
        self.assertTrue(any('may be a name' in h for h in lexical_conflicts('Furaha alifunga dirisha.','Joy closed the window.','English',r)))
        self.assertEqual(edit('Furaha alifunga dirisha.','Joy closed the window.','English',r),'Joy closed the window.')
        self.assertTrue(any('ordinary surface' in h for h in lexical_conflicts('Daktari alifuta dawati.','The doctor removed the desk.','English',r)))

class CebuanoReadingEvidence(unittest.TestCase):
    def test_read_action_and_negation(self):
        r={'source_language':'ceb'}
        src='Gibasa ni Lina ang mantalaan, pero wala niya basaha ang pahina.'
        self.assertFalse(lexical_conflicts(src,'Lina read the newspaper, but they did not read the page.','English',r))
        self.assertTrue(any('reading' in x for x in lexical_conflicts(src,'Lina wrote the newspaper, but they did not read the page.','English',r)))
        self.assertTrue(any('negation' in x for x in lexical_conflicts(src,'Lina read the newspaper, but they read the page.','English',r)))
        self.assertFalse(lexical_conflicts('Gibasa ni Lina ang sinina.','Lina wet the clothes.','English',r))

class SwahiliPhysicalObjectAndAction(unittest.TestCase):
    def test_baskets_are_not_location_or_other_objects(self):
        receipt={'source_language':'sw'}
        source='Juma alinunua vikapu viwili. Kisha aliviweka jikoni.'
        self.assertTrue(any('physical sense' in x for x in lexical_conflicts(source,'Juma bought two tables. Then they put them in the kitchen.','English',receipt)))
        self.assertFalse(lexical_conflicts(source,'Juma bought two baskets. Then they put them in the kitchen.','English',receipt))

    def test_literal_cooking_and_ambiguous_uses(self):
        receipt={'source_language':'sw'}
        source='Tulipika wali jana.'
        self.assertTrue(any('physical sense' in x for x in lexical_conflicts(source,'We gathered rice yesterday.','English',receipt)))
        self.assertFalse(lexical_conflicts(source,'We cooked rice yesterday.','English',receipt))
        self.assertFalse(any('physical sense' in x for x in lexical_conflicts('Alipika majungu.','They plotted.','English',receipt)))
        self.assertTrue(any('physical sense' in x for x in lexical_conflicts('Tulinunua ndizi.','We bought strawberries.','English',receipt)))
        self.assertFalse(lexical_conflicts('Tulinunua ndizi.','We bought plantains.','English',receipt))

class TentativeMalagasyParticipantTests(unittest.TestCase):
    source="Namaky boky i Lova, dia natory izy."
    receipt={'source_language':'mg','source_language_candidates':['mg','xmv']}

    def test_tentative_name_and_gender_are_advisory(self):
        issues=lexical_conflicts(self.source,'A book was read, then he slept.','English',self.receipt)
        self.assertEqual(len(issues),2)
        self.assertIn('Lova',issues[0])
        self.assertIn('Possible standard-Malagasy',issues[1])
        self.assertFalse(lexical_conflicts(self.source,'Lova read a book and then went to sleep.','English',self.receipt))

    def test_tentative_restrictions_and_explicit_gender(self):
        self.assertFalse(lexical_conflicts(self.source,'A book was read, then he slept.','English',{'source_language':'mg','source_language_candidates':['mg','sw']}))
        self.assertFalse(lexical_conflicts('Ny lehilahy dia natory izy.','The man slept.','English',self.receipt))
        self.assertFalse(lexical_conflicts('"Namaky boky i Lova"','A quotation.','English',self.receipt))
        self.assertFalse(lexical_conflicts(self.source,'A book was read, then he slept.','French',self.receipt))

    def test_retry_cannot_remove_retained_participant(self):
        from deepthort_local.translation_lexical_evidence import retry_retains_source_participants
        self.assertFalse(retry_retains_source_participants(self.source,'Lova read a book and then he slept.','A book was read, then someone slept.',self.receipt))
        self.assertTrue(retry_retains_source_participants(self.source,'Lova read a book and then he slept.','Lova read a book and slept.',self.receipt))

    def test_copied_predicate_requires_source_noun_evidence(self):
        bad='Namaky a book, and Lova slept.'
        with patch('deepthort_local.translation_reference_malagasy.indexed_lexical_context',return_value=(('indexed-lexical','boky','noun; book','fixture','1','fixture'),)):
            hits=lexical_conflicts(self.source,bad,'English',self.receipt)
            self.assertEqual(len(hits),1)
            self.assertIn('remains in the draft',hits[0])
        with patch('deepthort_local.translation_reference_malagasy.indexed_lexical_context',return_value=()):
            self.assertFalse(lexical_conflicts(self.source,bad,'English',self.receipt))

class ParticipantAndQuantityEvidence(unittest.TestCase):
    def test_inclusive_consequence(self):
        source='Kung dili moabot ang doktor, tawagan nato ang ospital.'
        r={'source_language':'ceb'}
        self.assertTrue(any('inclusive agent' in h for h in lexical_conflicts(source,'If the doctor does not arrive, call the hospital.','English',r)))
        self.assertFalse(lexical_conflicts(source,'If the doctor does not arrive, we will call the hospital.','English',r))
        self.assertFalse(any('inclusive agent' in h for h in lexical_conflicts('Kung dili moabot ang doktor, tawagan niya ang ospital.','If the doctor does not arrive, they will call the hospital.','English',r)))

    def test_quantity_attaches_to_object(self):
        r={'source_language':'sw'}
        source='Tutavuka mito miwili kesho.'
        self.assertTrue(any('counts two' in h for h in lexical_conflicts(source,'We will cross the river twice tomorrow.','English',r)))
        self.assertFalse(lexical_conflicts(source,'We will cross two rivers tomorrow.','English',r))

    def test_passive_agent_and_patient(self):
        source="Tsy novidin'i Soa ilay akanjo mena fa novidiny ilay manga."
        r={'source_language':'mg'}
        self.assertTrue(any('reversed' in h for h in lexical_conflicts(source,'The red dress was not bought by Soa but was bought by the blue one.','English',r)))
        self.assertFalse(lexical_conflicts(source,'Soa did not buy the red dress but bought the blue one.','English',r))

    def test_target_conditional_relative_day(self):
        r={'source_language':'en'}
        source='If the store closes, we will return tomorrow.'
        self.assertTrue(lexical_conflicts(source,'Alang sa ubang mga dapit sa mao gihapon nga ngalan, tan-awa ang store.','Cebuano',r))
        self.assertFalse(lexical_conflicts(source,'Kung magsira ang tindahan, mobalik kami ugma.','Cebuano',r))

class ClockAndContrastGeneralizationTests(unittest.TestCase):
    def test_night_clock_source_context(self):
        r={'source_language':'ceb'}
        source='Mobalik kami sa alas dyes sa gabii.'
        self.assertFalse(lexical_conflicts(source,'We will return at ten at night.','English',r))
        self.assertTrue(lexical_conflicts(source,'We will return at ten in the morning.','English',r))
        self.assertTrue(lexical_conflicts(source,'We will return at eleven at night.','English',r))

    def test_malagasy_concrete_container_and_neutral_agent(self):
        from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit
        r={'source_language':'mg'}
        source="Tsy nentin'i Lova ilay harona mena fa nentiny ilay manga."
        raw="Lova did not carry the red basket, but he carried the blue one."
        self.assertEqual(source_licensed_gender_postedit(source,raw,'English',r),
                         'Lova did not carry the red basket, but carried the blue one.')
        self.assertTrue(any('concrete harona' in h for h in lexical_conflicts(source,'Lova did not carry the red bag but carried the blue one.','English',r)))
        self.assertFalse(lexical_conflicts(source,'Lova did not carry the red basket but carried the blue one.','English',r))
        self.assertFalse(any('concrete harona' in h for h in lexical_conflicts('Nentina ilay harona plastika.','The plastic bag was taken.','English',r)))

    def test_swahili_crossing_object_and_demonstrative(self):
        r={'source_language':'sw'}
        source='Tutavuka daraja hilo kesho.'
        self.assertFalse(lexical_conflicts(source,'We will cross that bridge tomorrow.','English',r))
        self.assertTrue(any('crossing a bridge' in h for h in lexical_conflicts(source,'We will cross that river tomorrow.','English',r)))
        self.assertTrue(any('demonstrative' in h for h in lexical_conflicts(source,'We will cross the bridge tomorrow.','English',r)))

    def test_cebuano_arrival_subject_not_second_person(self):
        r={'source_language':'en'}
        source='If the train does not arrive, we will wait.'
        self.assertTrue(any('second-person' in h for h in lexical_conflicts(source,'Kung dili mo maabot ang tren, maghulat kami.','Cebuano',r)))
        self.assertFalse(lexical_conflicts(source,'Kung dili moabot ang tren, maghulat kami.','Cebuano',r))

    def test_malagasy_neutral_locative_leave_behind(self):
        r={'source_language':'mg'}
        source="Tsy nentin'i Hery tany am-pianarana ny boky fa navelany tao an-trano."
        bad="The book was not taken to school by Hery, but she put it at home."
        issues=lexical_conflicts(source,bad,'English',r)
        self.assertTrue(any('agent/pronoun has no source gender' in h for h in issues))
        self.assertTrue(any('leaving behind' in h for h in issues))
        self.assertFalse(lexical_conflicts(source,'Hery did not take the book to school but left it at home.','English',r))

    def test_cebuano_negative_coordination(self):
        r={'source_language':'en'}
        source='Neither the librarian nor the guard came.'
        self.assertTrue(any('neither/nor' in h for h in lexical_conflicts(source,'Miabot ang librarian ug ang guwardiya.','Cebuano',r)))
        self.assertFalse(lexical_conflicts(source,'Wala moabot ang librarian ug ang guwardiya.','Cebuano',r))

    def test_swahili_demonstrative_on_non_crossing_object(self):
        r={'source_language':'sw'}
        source='Hawakuona nyumba ile.'
        self.assertTrue(any('demonstrative' in h for h in lexical_conflicts(source,'They did not see the house.','English',r)))
        self.assertFalse(lexical_conflicts(source,'They did not see that house.','English',r))
