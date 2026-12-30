import hashlib,io,tarfile,json
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_giella as g

class GiellaReference(TestCase):
    def test_source_archives_and_exact_target_language(self):
        xml=b'<r xml:lang="sme"><e><lg><l pos="N">giella</l><mini_paradigm><wordform>giela</wordform></mini_paradigm></lg><mg><tg xml:lang="eng"><t>language</t></tg><tg xml:lang="nob"><t>sprak</t></tg></mg></e></r>'
        lic=b'Attribution 4.0 International'
        def meta(s):return {'bytes':len(s),'sha256':hashlib.sha256(s).hexdigest()}
        with TemporaryDirectory() as tmp:
            root=Path(tmp);name='dict-sme-mul';src,dest=g._paths(root,name);src.parent.mkdir(parents=True)
            with tarfile.open(src,'w:gz') as z:
                for path,data in [('LICENSE',lic),('src/N.xml',xml)]:
                    member=tarfile.TarInfo('pack/'+path);member.size=len(data);z.addfile(member,io.BytesIO(data))
            spec={'name':name,'revision':'a'*40,**meta(src.read_bytes()),'license':'CC BY 4.0','notices':{'LICENSE':meta(lic)},'files':{'src/N.xml':{**meta(xml),'entries':1}}}
            with patch.object(g,'sources',return_value={name:spec}):
                self.assertEqual(g.build(name,root,0)['entries'],1)
                self.assertEqual(g.lookup_many('sme','en',['giela'],root)['giela'][0]['candidates'],['language'])
                self.assertEqual(g.lookup_many('sme','nob',['giella'],root)['giella'][0]['candidates'],['sprak'])
                self.assertEqual(g.lookup_many('sme','fr',['giella'],root),{})
                self.assertEqual(g.english_lookup('sme','giela',root)[0]['data']['senses'][0]['glosses'],['language'])
                self.assertTrue(g.ready(root))
    def test_unknown_multilingual_target_and_variant_not_guessed(self):
        xml=b'<r><e><lg><l>word</l></lg><mg><tg><t>unknown</t></tg></mg></e></r>'
        e,v,eligible=next(g._entries(xml,{'name':'dict-sme-mul'}))
        self.assertEqual(v['senses'],[])
        self.assertFalse(next(g._entries(xml,{'name':'dict-sme-fin-x-vest'}))[2])
