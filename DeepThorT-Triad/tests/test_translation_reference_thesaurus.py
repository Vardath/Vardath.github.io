import hashlib,io,tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_thesaurus as t

class ThesaurusReference(TestCase):
    def test_scoped_synset_and_license(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);source=root/'omw-source.tar.xz'
            with tarfile.open(source,'w:xz') as arc:
                for code in ('xx','yy','zz'):
                    lex='omw-'+code
                    text=f'<LexicalResource><Lexicon id="{lex}" language="{code}" label="{code}" license="fixture" citation="fixture citation"><LexicalEntry id="a"><Lemma writtenForm="form"/><Sense synset="s"/></LexicalEntry><LexicalEntry id="b"><Lemma writtenForm="{code} synonym"/><Sense synset="s"/></LexicalEntry><Synset id="s" partOfSpeech="n" ili="i1"><Definition>{code} meaning</Definition></Synset></Lexicon></LexicalResource>'
                    for n,v in ((lex+'.xml',text),('LICENSE','fixture license')):
                        b=v.encode();member=tarfile.TarInfo(f'omw-2.0/{lex}/{n}');member.size=len(b);arc.addfile(member,io.BytesIO(b))
            data=source.read_bytes()
            with patch.object(t,'SOURCE',{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}),patch.object(t,'ACCEPTED',{'omw-xx','omw-yy'}),patch.object(t,'META','fixture'):
                self.assertEqual(t.build(source,root)['lexicons'],2)
                self.assertEqual(t.lookup('xx','form',root)[0]['data']['senses'][0]['synonyms'],[{'word':'xx synonym'}])
                self.assertEqual(t.lookup('yy','form',root)[0]['data']['senses'][0]['glosses'],['yy meaning'])
                self.assertEqual(t.lookup('zz','form',root),[])
                self.assertIn("yy synonym",t.translation_hint("xx","yy","form",root))
                self.assertFalse(t.translation_hint("xx","zz","form",root))
                self.assertEqual(t.lookup('xx','form',root)[0]['license'],'fixture')
                source.write_bytes(b'bad')
                with self.assertRaises(ValueError):t.verify(root,source)
