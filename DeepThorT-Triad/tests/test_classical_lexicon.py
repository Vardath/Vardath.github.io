import unittest,tempfile
from pathlib import Path
from deepthort_local.classical_lexicon import lookup,language,gloss,words,valid,PACKS

class OfflineLexiconTests(unittest.TestCase):
    def test_language_and_noncommand(self):
        for question,k in [('Translate this Old English text','old english'),('Translate Biblical Aramaic literally','aramaic'),('Translate Koine Greek','ancient greek'),('Translate Gothic text','gothic'),('Translate Vedic Sanskrit','sanskrit')]:
            self.assertEqual(language(question),k)
        for question in ['What if I translate Greek?','Compare the undeciphered Voynich to Latin','Translate Rongorongo into Latin','What is Latin grammar?','Translate this English text into Latin']:
            self.assertIsNone(language(question))
    def test_word_boundaries(self):
        self.assertEqual(words('Hǣlend, Hǣlend; ἔστιν, 𐌰𐌱𐌰.'),['Hǣlend','ἔστιν','𐌰𐌱𐌰'])
    def test_aliases_and_ambiguous_accents(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'dictionary.tsv'
            path.write_text('λόγος|λόγου\t<i>noun</i><br><ol><li>word; account</li></ol>\n'
                            'λόγος\t<i>noun</i> alternative sense\n',encoding='utf8')
            rows=lookup('λόγου λογος ἀβγ',path,'ancient greek')
            self.assertEqual(rows[0]['match'],'exact form/alias')
            self.assertIn('word',rows[0]['candidates'][0]['meaning_options'])
            self.assertEqual(rows[1]['match'],'accent-folded, ambiguous')
            self.assertEqual(rows[2]['match'],'no entry found')
    def test_no_markup(self):
        self.assertEqual(gloss('<i>noun</i><br><li>river</li>'),'noun; river')
    def test_pinned_data_manifest(self):
        self.assertEqual(len(PACKS),18)
        self.assertTrue(all(len(i['sha256'])==64 and i['bytes']>0 for i in PACKS.values()))
class LexiconPacketContractTests(unittest.TestCase):
    def test_ordinary_attachment_routes_lexical_evidence(self):
        from unittest.mock import patch
        from deepthort_local.chat_capabilities import interactive_attachment_packet
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.txt';source.write_text('Agricola aquam portat.',encoding='utf8')
            q='Translate this Latin text literally and provide word meanings.'
            entries=[{'filename':'source.txt','language':'Latin','credit':'test fixture only','terms':[{
                'form':'aquam','match':'exact form/alias','candidates':[{'lemma_or_headword':'aqua','meaning_options':'water'}]}]}]
            with patch('deepthort_local.classical_lexicon.evidence',return_value=entries) as aid:
                packet=interactive_attachment_packet(q,[str(source)])
            aid.assert_called_once()
            self.assertIn('Source-form dictionary candidates, not a verified translation',packet)
            self.assertIn('Agricola aquam portat.',packet)
            self.assertIn('aquam',packet)
            self.assertIn('water',packet)
            self.assertTrue(packet.endswith(q))

import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from deepthort_local.classical_lexicon import lookup
from deepthort_local.chat_capabilities import interactive_attachment_packet

class LexiconBudgetTests(unittest.TestCase):
    def test_pointed_aramaic_is_ambiguous_not_exact(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'lex.tsv';p.write_text('עלמא\tnoun; eternity; world\n',encoding='utf8')
            row=lookup('עָלְמָ֖א',p,'aramaic')[0]
            self.assertEqual(row['match'],'accent-folded, ambiguous')
            self.assertIn('eternity',row['candidates'][0]['meaning_options'])
            self.assertIn('world',row['candidates'][0]['meaning_options'])

    def test_compact_keeps_alternatives_and_full_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'source.txt';p.write_text('λόγος καὶ ὕδωρ',encoding='utf8')
            q='Translate this Ancient Greek text literally and provide word meanings.'
            term={'form':'λόγος','match':'accent-folded, ambiguous','candidates':[
                {'lemma_or_headword':'λόγος','meaning_options':'word or speech'},
                {'lemma_or_headword':'λόγος','meaning_options':'account or explanation'}]}
            # The full list cannot fit but two genuine alternate senses can.
            entries=[{'filename':'source.txt','language':'Greek','credit':'fixture reference',
                'terms':[term]+[{'form':'unmatched'+str(i),'match':'no entry found','candidates':[]} for i in range(150)]}]
            with patch('deepthort_local.classical_lexicon.evidence',return_value=entries):
                packet=interactive_attachment_packet(q,[str(p)],budget=2000)
            self.assertLessEqual(len(packet),2000)
            self.assertTrue(packet.endswith(q))
            self.assertIn('λόγος καὶ ὕδωρ',packet)
            self.assertIn('Compact source-form dictionary candidates',packet)
            self.assertIn('word or speech',packet)
            self.assertIn('account or explanation',packet)
            self.assertIn('"unmatched_forms":150',packet)
            self.assertIn('omitted glosses unverified',packet)
    def test_shared_reference_and_dictionary_budget(self):
        # A moderately long exact reference can fit by itself yet starve
        # the independent lexical source. Both witnesses must remain visible.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'source.txt';p.write_text('הָאָ֜רֶץ דֶּ֠שֶׁא עֵ֣שֶׂב',encoding='utf8')
            q='Translate this Biblical Hebrew text into English with literal translation and word meanings.'
            reference=[{'filename':'source.txt','edition':'fixture-only','credit':'source credit',
                'terms':[['דֶּ֠שֶׁא','1877','HNcmsa','sprout; grass']]*30,
                'published_reference_translation':{'quoted_published_translation':'The earth brought forth grass.'}}]
            entries=[{'filename':'source.txt','language':'Hebrew','credit':'dictionary credit',
                'terms':[{'form':'דֶּ֠שֶׁא','match':'accent-folded, ambiguous','candidates':[
                {'lemma_or_headword':'דשא','meaning_options':'grass; herb; vegetation'}]}]}]
            with patch('deepthort_local.classical_reference.aid',return_value=reference),patch('deepthort_local.classical_lexicon.evidence',return_value=entries):
                packet=interactive_attachment_packet(q,[str(p)],reference_root=Path(d),budget=4400)
            self.assertIn('Verified public reference annotations',packet)
            self.assertIn('dictionary candidates',packet)
            self.assertIn('grass; herb; vegetation',packet)
            self.assertIn('The earth brought forth grass.',packet)
            self.assertIn(p.read_text(encoding="utf8"),packet)
            self.assertTrue(packet.endswith(q))
            self.assertLessEqual(len(packet),4400)
    def test_long_aligned_reference_leaves_dictionary_space(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'source.txt';p.write_text('הָאָ֜רֶץ דֶּ֠שֶׁא עֵ֣שֶׂב',encoding='utf8')
            q='Translate this Biblical Hebrew text into English with literal translation and word meanings.'
            reference=[{'filename':'source.txt','edition':'fixture only','credit':'source credit',
                'terms':[['דֶּ֠שֶׁא','1877','HNcmsa','sprout; grass; '+str(i)+'x'*130] for i in range(60)],
                'published_reference_translation':{'quoted_published_translation':'The earth brought forth grass.'}}]
            entries=[{'filename':'source.txt','language':'Hebrew','credit':'dictionary credit',
                'terms':[{'form':'דֶּ֠שֶׁא','match':'accent-folded, ambiguous','candidates':[
                {'lemma_or_headword':'דשא','meaning_options':'grass; herb; vegetation'}]}]}]
            with patch('deepthort_local.classical_reference.aid',return_value=reference),patch('deepthort_local.classical_lexicon.evidence',return_value=entries):
                packet=interactive_attachment_packet(q,[str(p)],reference_root=Path(d),budget=6500)
            self.assertIn('Exact source-aligned reference excerpts',packet)
            self.assertIn('dictionary candidates',packet)
            self.assertIn('grass; herb; vegetation',packet)
            self.assertIn('The earth brought forth grass.',packet)
            self.assertIn(p.read_text(encoding='utf8'),packet)
            self.assertTrue(packet.endswith(q))
            self.assertLessEqual(len(packet),6500)
if __name__=='__main__':unittest.main()

class MorphologyCandidates(unittest.TestCase):
    def test_exact_and_relaxed_are_not_contextual_certainty(self):
        from deepthort_local.classical_lexicon import morphology_lookup
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'forms';p.write_text('aqua\taquam\tN;ACC;SG\n'
                'aquo\taquam\tV;SBJV\nloquor\tloquitur\tV;PRS;3;SG\n',encoding='utf8')
            rows=morphology_lookup('Aquam loquitur ignotum',p,'latin')
            self.assertEqual([r['form'] for r in rows],['Aquam','loquitur'])
            self.assertEqual(rows[0]['candidate_count'],2)
            self.assertTrue(all(r['match']=='exact form' for r in rows))
    def test_morphology_is_not_queried_for_unknown_script(self):
        from deepthort_local.classical_lexicon import language
        self.assertIsNone(language('Translate the undeciphered Rongorongo into Latin'))

class VedicDependencyPacketTests(unittest.TestCase):
    def test_compact_packet_prioritizes_critical_dependency_rows_and_keeps_citation(self):
        with tempfile.TemporaryDirectory() as d:
            from pathlib import Path
            from unittest.mock import patch
            from deepthort_local.chat_capabilities import interactive_attachment_packet
            p=Path(d)/'source.txt';p.write_text('devaḥ phalaṃ khādati',encoding='utf8')
            q='Translate this Vedic Sanskrit sentence into English with literal translation and word meanings.'
            rows=[['form'+str(i),'lemma','NOUN','Case=Gen','nmod (nominal modifier)','form'] for i in range(60)]
            core=[['devaḥ','deva','NOUN','Case=Nom','nsubj (subject)','khādati'],
                  ['phalaṃ','phala','NOUN','Case=Acc','obj (direct object)','khādati'],
                  ['khādati','khād','VERB','Person=3','root (main predicate)','ROOT']]
            reference=[{'filename':'source.txt','edition':'long exact witness','credit':'witness credit',
                'terms':[['form','lemma','NOUN','masc','gloss'+str(i)+'x'*100] for i in range(70)],
                'published_reference_translation':{'quoted_published_translation':'fixture only.'}},
                {'filename':'source.txt','edition':'UD fixture','source_key':'exact complete annotated sentence',
                 'credit':'UD credit CC BY-SA 4.0','columns':'form,lemma,pos,morph,role,head','terms':rows+core}]
            with patch('deepthort_local.classical_reference.aid',return_value=reference),patch('deepthort_local.classical_lexicon.evidence',return_value=[]):
                packet=interactive_attachment_packet(q,[str(p)],reference_root=Path(d),budget=4400)
            for text in ('nsubj (subject)','obj (direct object)','root (main predicate)','UD credit CC BY-SA 4.0','fixture only.','devaḥ phalaṃ khādati'):
                self.assertIn(text,packet)
            self.assertLessEqual(len(packet),4400)
            self.assertTrue(packet.endswith(q))


import unittest
from copy import deepcopy
from deepthort_local.chat_capabilities import _concise_dictionary_options,_bounded_lexical_packet

class ClassicalContextualGlossTests(unittest.TestCase):
    def test_brief_senses_unchanged(self):
        value='grass; herb; vegetation'
        self.assertEqual(_concise_dictionary_options(value),value)
    def test_verbose_repetitive_dictionary_is_bounded(self):
        value='wind; air; wind; a movement through the atmosphere; '+('a long alternative; '*20)
        result=_concise_dictionary_options(value)
        self.assertLessEqual(len(result),92)
        self.assertEqual(result.count('wind'),1)
        self.assertTrue(result.endswith('…'))
        self.assertIn('air',result)
    def test_full_dictionary_evidence_is_not_mutated(self):
        evidence=[{'filename':'sample.txt','terms':[{'form':'x','candidates':[
            {'lemma_or_headword':'y','meaning_options':'sense; another sense; '+('a long alternative; '*20)}]}]}]
        original=deepcopy(evidence)
        shortened=_bounded_lexical_packet(evidence)
        self.assertEqual(evidence,original)
        self.assertEqual(shortened[0]['terms'][0]['form'],'x')
        self.assertTrue(shortened[0]['terms'][0]['candidates'][0]['meaning_options'].endswith('…'))
