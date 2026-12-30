import hashlib,io,sqlite3,tarfile,unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_apertium as a

class ApertiumTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.name='apertium-afr-nld';self.rev='a'*40;self.src,self.idx=a._paths(self.root,self.name);self.src.parent.mkdir(parents=True)
        self.raw=b'<dictionary><section id="main"><e><p><l>stoel<s n="n"/></l><r>stoel<s n="n"/></r></p></e><e r="LR"><p><l>gou</l><r>snel</r></p></e><e vr="dialect"><p><l>huis</l><r>dialecthuis</r></p></e></section></dictionary>'
        self.filename=self.name+'.afr-nld.dix';self.notice=b'GNU GENERAL PUBLIC LICENSE Version 2, June 1991';self.grammar=b'<transfer></transfer>'
        with tarfile.open(self.src,'w:gz') as tar:
            for name,data in ((self.filename,self.raw),('COPYING',self.notice),(self.name+'.afr-nld.t1x',self.grammar)):
                f=tarfile.TarInfo(self.name+'-'+self.rev+'/'+name);f.size=len(data);tar.addfile(f,io.BytesIO(data))
        digest=lambda v:hashlib.sha256(v).hexdigest()
        self.spec={'name':self.name,'revision':self.rev,'bytes':self.src.stat().st_size,'sha256':digest(self.src.read_bytes()),'license':'GPL-2.0 source notice','pairs':[['afr','nld']],'dictionaries':{self.filename:{'bytes':len(self.raw),'sha256':digest(self.raw),'entries':3}},'notices':{'COPYING':{'bytes':len(self.notice),'sha256':digest(self.notice)}},'grammar_files':{self.name+'.afr-nld.t1x':len(self.grammar)}}
        p=patch.object(a,'sources',return_value={self.name:self.spec});p.start();self.addCleanup(p.stop)
    def test_complete_index_and_direction(self):
        self.assertFalse(a.ready(self.root));info=a.build(self.name,self.root,0);self.assertEqual(info['entries'],3);self.assertEqual(info['indexed_directions'],3);self.assertEqual(info['grammar_files'],1);self.assertTrue(a.ready(self.root))
        self.assertEqual(a.lookup_many('af','nl',['gou'],self.root)['gou'][0]['candidates'][0]['form'],'snel')
        self.assertFalse(a.lookup_many('nl','af',['snel'],self.root))
        self.assertFalse(a.lookup_many('af','nl',['huis'],self.root))
        self.assertIn('Apertium direct',a.translation_hint('af','nl','gou',self.root,max_chars=500))
        self.assertTrue(a.coverage(self.root)[0]['installed'])
    def test_multiword_and_analysis(self):
        import xml.etree.ElementTree as E
        self.assertEqual(a._reading(E.fromstring('<l>good<b/>morning<s n="ij"/></l>')),{'form':'good morning','tags':['ij']})
        self.assertEqual(list(a._lexc_rows('LEXICON Nouns\nkitap:kitap Noun ; ! book\n%{A%}:0 Noun ;\n'.encode()))[0][:3],('kitap','Nouns','Noun'))
        self.assertIsNone(a._file_pair('apertium-dan-nor.dan-nor.dix',{'pairs':[['dan','nob'],['dan','nno']]}))
    def test_source_and_ownership(self):
        stage=self.idx.with_suffix('.part')
        with closing(sqlite3.connect(stage)) as db,db:
            db.execute('CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL)');db.execute('INSERT INTO metadata VALUES(?,?)',('identity','other'))
        with self.assertRaises(ValueError):a.build(self.name,self.root,0)
        self.assertTrue(stage.exists());stage.unlink()
        self.src.write_bytes(b'invalid')
        with self.assertRaises(ValueError):a.build(self.name,self.root,0)

if __name__=='__main__':unittest.main()
