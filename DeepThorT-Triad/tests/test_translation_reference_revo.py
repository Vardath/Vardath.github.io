import hashlib, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_revo as m,translation_reference_db as db

class RevoReferenceTests(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);base=m._base(self.root);base.mkdir()
  source=base/'revo-source.zip';dtd=base/'voko-grundo.zip'
  with zipfile.ZipFile(source,'w') as z:
   z.writestr('source/LICENSE','Synthetic fixture only')
   z.writestr('source/revo/akv.xml',b'<?xml version="1.0"?><!DOCTYPE vortaro SYSTEM "../dtd/vokoxml.dtd"><vortaro><art><kap><rad>akv</rad>/o</kap><drv mrk="akv.0o"><kap><tld/>o</kap><gra>subst.</gra><snc mrk="akv.0o.likv"><dif>Likva&ccirc;o<ekz>QUOTATION_SENTINEL<trd lng="en">unrelated</trd></ekz></dif><trd lng="en">water<pr>waw-ter</pr><klr>liquid</klr></trd><trdgrp lng="sw"><trd>maji</trd></trdgrp><ref tip="sin" cel="likv.0o">likvo</ref><klr><trd lng="en">context-only</trd></klr></snc></drv></art></vortaro>')
  with zipfile.ZipFile(dtd,'w') as z:
   z.writestr('dtd-root/dtd/vokosgn.dtd','<!ENTITY ccirc "&#x0109;">')
   z.writestr('dtd-root/dtd/vokomll.dtd','')
   z.writestr('dtd-root/dtd/vokourl.dtd','')
  files={p.name:{"bytes":p.stat().st_size,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in (source,dtd)}
  exp={"article":1,"scope":3,"alias":3,"translation":3,"reverse":2,"relation":1,"languages":2,"direct":2,"contextual":1,"empty_translation_text":0}
  for k,v in (("FILES",files),("META",{"schema":1,"synthetic":True}),("EXPECTED",exp),("INDEX_RESERVE",0)):
   p=patch.object(m,k,v);p.start();self.addCleanup(p.stop)
 def test_full_index_lookup_sense_and_no_example(self):
  self.assertEqual(m.build(self.root,0),m.EXPECTED)
  self.assertTrue(m.ready(self.root))
  a=m.lookup("eo","en","akvo",self.root);self.assertEqual(a[0]["target_form"],"water")
  self.assertEqual(a[0]["definition_eo"],"Likvaĉo")
  self.assertEqual(a[0]["sense_marker"],"akv.0o.likv")
  self.assertEqual(a[0]["qualifier"],"liquid")
  self.assertEqual(m.lookup("en","eo","water",self.root)[0]["target_form"],"akvo")
  self.assertEqual(m.lookup("eo","sw","akvo",self.root)[0]["target_form"],"maji")
  self.assertEqual(m.lookup("en","eo","context-only",self.root),[])
  self.assertEqual(m.lookup("en","eo","unrelated",self.root),[])
  self.assertNotIn("QUOTATION_SENTINEL",str(a))
  self.assertEqual(m.lookup("en","sw","water",self.root),[])
 def test_app_route_hints_and_questions(self):
  m.build(self.root,0)
  self.assertIn("water",db.target_translation_hint("eo","English","akvo",self.root,1200))
  self.assertIn("akvo",db.target_translation_hint("en","Esperanto","water",self.root,1200))
  self.assertIn("water",db.reference_question('What does "akvo" mean in Esperanto?',self.root,1500))
  self.assertEqual(m.translation_hint("en","sw","water",self.root),"")
 def test_tamper_and_unsafe_entity(self):
  m.build(self.root,0)
  p=m._base(self.root)/"revo-source.zip";p.write_bytes(p.read_bytes()+b"x")
  with self.assertRaises(ValueError):m.verify(self.root)
  with self.assertRaises(ValueError):m.parse(b'<!DOCTYPE vortaro [<!ENTITY ext SYSTEM "file:///secret">]><vortaro>&ext;</vortaro>',b'')
