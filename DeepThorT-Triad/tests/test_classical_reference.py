from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import classical_reference as c
import hashlib,io,zipfile

class ClassicalReferenceTests(TestCase):
    def test_request_routing(self):
        for prompt in ['What would happen if I translate Sanskrit?', 'Can I translate Biblical Hebrew?', 'Summarise these texts', 'Translate into Spanish']:
            self.assertIsNone(c.requested(prompt))
        self.assertEqual(c.requested('What is the English translation of the attached Sanskrit verse?'),'sanskrit')
        self.assertEqual(c.requested('Translate the attached Biblical Hebrew phrase into English.'),'hebrew')
    def test_download_is_fixed_and_reused(self):
        with TemporaryDirectory() as t:
            root=Path(t);payload=b'public reference';record=('https://example.invalid/file',len(payload),hashlib.sha256(payload).hexdigest())
            with patch.dict(c.PACKS,{'rigveda.csv':record,'rigveda-griffith.txt':record}),patch.object(c.urllib.request,'urlopen',side_effect=lambda *args,**kwargs:io.BytesIO(payload)) as fetch:
                c.prepare('Translate the attached Sanskrit verse',root);c.prepare('Translate the attached Sanskrit verse',root)
                self.assertEqual(fetch.call_count,2)
                self.assertEqual(fetch.call_args.args[0].full_url,record[0])
                self.assertEqual((root/'rigveda.csv').read_bytes(),payload)
                (root/'rigveda.csv').write_bytes(b'invalid')
                with self.assertRaises(ValueError):c.prepare('Translate the attached Sanskrit verse',root)
    def test_unknown_or_duplicate_sanskrit_source_does_not_match(self):
        columns='book#chapter#strophe#verse#position#word#substring_position#surface_form#lemma#coarse_pos#case#number#gender#person#tense_mode#synsets\n'
        row='1#2#3#1#1#deva#1#deva#deva#NOUN#2#1#1#_#_#deity~1~2\n'
        with TemporaryDirectory() as t:
            p=Path(t)/'ref.csv';p.write_text(columns+row,encoding='utf8')
            self.assertEqual(c.sanskrit('देव',p)['edition'],'Ṛgveda 1.2.3')
            self.assertIsNone(c.sanskrit('अग्नि',p))
            p.write_text(columns+row+row.replace('1#2#3#','1#2#4#'),encoding='utf8')
            self.assertIsNone(c.sanskrit('देव',p))
    def test_published_edition_numbers_must_match_and_credit_remains_distinct(self):
        with TemporaryDirectory() as t:
            p=Path(t)/'griffith.txt'
            p.write_text('MANDALA 1\nHYMN 2\n1. first\n2. next\nHYMN 3\n1. other',encoding='utf8')
            out=c.griffith_stanza(p,'1.2.2',{1,2})
            self.assertEqual(out['quoted_published_translation'],'next')
            self.assertTrue(out['reference_only'])
            self.assertIn('Griffith',out['credit'])
            self.assertIsNone(c.griffith_stanza(p,'1.2.2',{1,2,3}))
            self.assertIsNone(c.griffith_stanza(p,'1.2.3',{1,2}))
    def test_hebrew_exact_consonants_and_lexical_evidence(self):
        with TemporaryDirectory() as t:
            p=Path(t);archive=p/'b.zip';lex=p/'lex.xml'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('morphhb-'+'a'*40+'/wlc/Test.xml','<osis><verse osisID="Test.1.1"><w lemma="123" morph="HN">שָלוֹם</w></verse></osis>')
            lex.write_text('<lexicon><entry id="H123"><meaning>peace</meaning></entry></lexicon>',encoding='utf8')
            self.assertEqual(c.hebrew('שלום',archive,lex)['terms'][0][-1],'peace')
            self.assertIsNone(c.hebrew('מלך',archive,lex))

    def test_aramaic_language_and_written_read_alternatives(self):
        with TemporaryDirectory() as t:
            p=Path(t);archive=p/'b.zip';lex=p/'lex.xml'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('morphhb-'+'a'*40+'/wlc/Dan.xml','<osis><verse osisID="Dan.2.1"><w lemma="123" morph="AN" type="x-ketiv">אור</w><note type="variant"><w lemma="124" morph="AN">נהור</w></note><w lemma="125" morph="AV">ידע</w></verse></osis>')
            lex.write_text('<lexicon><entry id="H124"><meaning>light</meaning></entry></lexicon>',encoding='utf8')
            self.assertEqual(c.requested('Translate Biblical Aramaic to English'),'aramaic')
            self.assertIsNone(c.hebrew('נהור ידע',archive,lex))
            self.assertEqual(c.hebrew('נהור ידע',archive,lex,kind='aramaic')['terms'][0][-1],'light')
            self.assertIsNone(c.hebrew('אור נהור ידע',archive,lex,kind='aramaic'))

    def test_pali_requires_complete_unique_source_and_aligned_segments(self):
        import json
        with TemporaryDirectory() as t:
            p=Path(t);packs={}
            for name, data in {'dhp1-20-pli.json':{'dhp1:1':'deva,','dhp1:2':'dhammo.'},
                               'dhp1-20-en.json':{'dhp1:1':'deity,','dhp1:2':'teaching.'}}.items():
                payload=json.dumps(data).encode();(p/name).write_bytes(payload)
                packs[name]=('https://example.invalid/'+name,len(payload),hashlib.sha256(payload).hexdigest())
            with patch.object(c,'PALI_PACKS',packs),patch.dict(c.PACKS,packs):
                self.assertEqual(c.requested('Translate Pali into English'),'pali')
                full=c.pali('deva dhammo',p)
                self.assertEqual(full['published_reference_translation']['quoted_published_translation'],'deity, teaching.')
                self.assertIsNone(c.pali('deva',p))
                (p/'dhp1-20-en.json').write_text('{}')
                self.assertIsNone(c.pali('deva dhammo',p))

    def test_pali_chapter_final_verse_excludes_explicit_editorial_closure_only(self):
        import json
        with TemporaryDirectory() as t:
            p=Path(t);packs={}
            lines={'dhp20:1':'saddhaṁ,','dhp20:2':'dhammo,','dhp20:3':'mittaṁ,','dhp20:4':'sukhaṁ.',
                   'dhp20:5':'Yamakavaggo paṭhamo.','dhp20:6':'Additional editorial matter.'}
            english={'dhp20:1':'faith,','dhp20:2':'teaching,','dhp20:3':'friendship,','dhp20:4':'happiness.',
                     'dhp20:5':'First chapter.','dhp20:6':'Additional editorial matter.'}
            for name,data in {'dhp1-20-pli.json':lines,'dhp1-20-en.json':english}.items():
                payload=json.dumps(data).encode();(p/name).write_bytes(payload)
                packs[name]=('https://example.invalid/'+name,len(payload),hashlib.sha256(payload).hexdigest())
            with patch.object(c,'PALI_PACKS',packs),patch.dict(c.PACKS,packs):
                verse=' '.join(list(lines.values())[:4])
                result=c.pali(verse,p,verse_number=20)
                self.assertEqual(result['edition'],'Dhammapada 20')
                self.assertEqual(len(result['terms']),4)
                self.assertNotIn('First chapter',result['published_reference_translation']['quoted_published_translation'])
                self.assertIsNone(c.pali('saddhaṁ dhammo',p,verse_number=20))
                self.assertIsNone(c.pali(verse,p,verse_number=19))
                full=c.pali(' '.join(lines.values()),p,verse_number=20)
                self.assertEqual(len(full['terms']),6)
                self.assertIsNone(c.pali(verse+' Yamakavaggo paṭhamo.',p,verse_number=20))

    def test_asv_book_order_mismatch_is_rejected(self):
        import json
        with TemporaryDirectory() as t:
            p=Path(t)/'asv.json'
            p.write_text(json.dumps({'translation':'ASV: American Standard Version (1901)',
               'books':[{'name':'Wrong book','chapters':[{'chapter':1,'verses':[{'verse':1,'text':'not Genesis'}]}]}]}))
            self.assertIsNone(c._asv_verse(p,'Gen.1.1',{1}))

    def test_pali_locator_downloads_only_cited_range_and_still_checks_exact_source(self):
        import json
        with TemporaryDirectory() as t:
            root=Path(t);packs={};contents={}
            for name,data in {'dhp1-20-pli.json':{'dhp8:1':'saddhaṁ','dhp8:2':'dhammo'},
                              'dhp1-20-en.json':{'dhp8:1':'faith','dhp8:2':'teaching'},
                              'dhp21-32-pli.json':{'dhp21:1':'other'},
                              'dhp21-32-en.json':{'dhp21:1':'other'}}.items():
                payload=json.dumps(data).encode();url='https://example.invalid/'+name
                packs[name]=(url,len(payload),hashlib.sha256(payload).hexdigest());contents[url]=payload
            question='Translate Pali (Dhammapada 8) into English'
            with patch.object(c,'PALI_PACKS',packs),patch.dict(c.PACKS,packs),patch.object(c.urllib.request,'urlopen',side_effect=lambda request,**kwargs:io.BytesIO(contents[request.full_url])) as fetch:
                c.prepare(question,root)
                self.assertEqual(fetch.call_count,2)
                records=[{'name':'source.txt','content':'saddhaṁ dhammo'}]
                self.assertEqual(c.aid(question,records,root)[0]['edition'],'Dhammapada 8')
                self.assertEqual(c.aid('Translate Pali (Dhammapada 9) into English',records,root),[])
                self.assertEqual(c.aid(question,[{'name':'x','content':'saddhaṁ'}],root),[])

    def test_actual_morphology_labels_expanded_from_archive(self):
        with TemporaryDirectory() as t:
            p=Path(t);archive=p/'b.zip';lex=p/'lex.xml';prefix='morphhb-'+'a'*40
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr(prefix+'/wlc/Dan.xml','<osis><verse osisID="Dan.2.1"><w lemma="123" morph="ANcmsa">מַלְכָּא</w></verse></osis>')
                z.writestr(prefix+'/parsing/Oshm.xml','<TEI><entryFree n="ANcmsa">Aramaic: Noun common masculine singular absolute</entryFree></TEI>')
            lex.write_text('<lexicon><entry id="H123"><meaning>king</meaning></entry></lexicon>',encoding='utf8')
            result=c.hebrew('מלכא',archive,lex,kind='aramaic')
            self.assertIn('masculine singular',result['terms'][0][2])

    def test_hebrew_graphemic_romanization_is_not_original_script(self):
        from deepthort_local.script_transliteration import hebrew_graphemic
        self.assertEqual(hebrew_graphemic('שָׁלוֹם'),'šālōm')
        self.assertEqual(hebrew_graphemic('שָׂם'),'śām')
        self.assertEqual(hebrew_graphemic('וּ'),'ū')
        with self.assertRaises(ValueError):hebrew_graphemic('not Hebrew')

    def test_vedic_dependency_annotation_requires_exact_source_and_keeps_roles(self):
        rows=("# text = devaḥ phalaṃ khādati\n"
              "# sent_id = synthetic-1\n# citation_text=Test corpus\n# citation_chapter=1.1\n"
              "1\tdevaḥ\tdeva\tNOUN\t_\tCase=Nom|Number=Sing\t3\tnsubj\t_\t_\n"
              "2\tphalaṃ\tphala\tNOUN\t_\tCase=Acc\t3\tobj\t_\t_\n"
              "3\tkhādati\tkhād\tVERB\t_\tPerson=3|Number=Sing\t0\troot\t_\t_\n")
        with TemporaryDirectory() as t:
            p=Path(t)/'ref.conllu';p.write_text(rows,encoding='utf8')
            result=c.vedic_dependencies('devaḥ phalaṃ khādati',[p])
            self.assertEqual(result['terms'][0][4],'nsubj (subject)')
            self.assertEqual(result['terms'][1][4],'obj (direct object)')
            self.assertEqual(result['terms'][0][-1],'khādati')
            self.assertIn('CC BY-SA 4.0',result['credit'])
            self.assertNotIn('published_reference_translation',result)
            self.assertIsNone(c.vedic_dependencies('devaḥ khādati',[p]))
            self.assertIsNone(c.vedic_dependencies('devaḥ phalaṃ khādati other',[p]))
            self.assertIsNone(c.vedic_dependencies('devaḥ phalaṃ khādati',[p,p]))

    def test_vedic_optional_data_has_immutable_urls_and_explicit_trigger(self):
        self.assertTrue(c.vedic_requested('Translate Vedic Sanskrit to English'))
        self.assertTrue(c.vedic_requested('Translate Atharvaveda into English'))
        self.assertFalse(c.vedic_requested('Translate modern Sanskrit'))
        self.assertEqual(c.requested('Translate Atharvaveda passage'),'sanskrit')
        self.assertEqual(len(c.VEDIC_PACKS),3)
        for name,(size,digest) in c.VEDIC_PACKS.items():
            url,actual_size,actual_digest=c.PACKS[name]
            self.assertIn(c.VEDIC_REV,url)
            self.assertEqual((actual_size,actual_digest),(size,digest))

    def test_vedic_optional_fetch_failure_preserves_existing_reference_pack(self):
        with TemporaryDirectory() as t:
            root=Path(t);payload=b'public reference'
            rec=('https://example.invalid/old',len(payload),hashlib.sha256(payload).hexdigest())
            def fetch(request,**kwargs):
                if request.full_url==rec[0]:return io.BytesIO(payload)
                raise OSError('optional resource unavailable')
            with patch.dict(c.PACKS,{'rigveda.csv':rec,'rigveda-griffith.txt':rec}),patch.object(c.urllib.request,'urlopen',side_effect=fetch):
                self.assertEqual(c.prepare('Translate Vedic Sanskrit',root),root)
                self.assertTrue(c.validated(root/'rigveda.csv','rigveda.csv'))
                self.assertTrue(c.validated(root/'rigveda-griffith.txt','rigveda-griffith.txt'))
                self.assertFalse(any((root/name).exists() for name in c.VEDIC_PACKS))
