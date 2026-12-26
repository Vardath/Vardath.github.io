import unittest
from dataclasses import replace
from deepthort_local.verified_music.extension_request import recognize,Source,select_source
class ExtensionRequestTests(unittest.TestCase):
    def test_total(self):
        self.assertEqual(recognize("Please extend my original song to 21 minutes").target(180),1260)
        self.assertEqual(recognize("Make the finished song 1 hour long").target(180),3600)
    def test_additional(self):
        self.assertEqual(recognize("Lengthen my song by four minutes").target(180),420)
        self.assertEqual(recognize("Add another 36 seconds to the song").target(180),216)
    def test_not_a_work_request(self):
        for text in ["How can you extend a song to 8 minutes?", "Can Cobble extend a song?",
                     "Make me a 3 minute song", "Create a song player", '"Extend my song to 8 minutes"']:
            self.assertIsNone(recognize(text),text)
    def test_ambiguous_and_invalid(self):
        for text in ["Extend my song 5 minutes","Extend my song to 2 minutes by 30 seconds",
                     "Extend my song to 0 seconds","Extend my song to 0.02 minutes"]:
            with self.assertRaises(ValueError):recognize(text)
        with self.assertRaises(ValueError):recognize("Extend my song to 2 minutes").target(180)
    def test_unbounded_integer_duration(self):
        self.assertEqual(recognize("Extend my song to 3 hours").target(180),10800)
    def test_source_scope_and_ambiguity(self):
        source=Source(17,"Project A","c1","Night garden","cobble-original",180,"a"*64,"b"*64)
        other=replace(source,request_id=18,chat_id="c2")
        self.assertEqual(select_source([source,other],project="Project A",chat_id="c1"),source)
        with self.assertRaises(ValueError):select_source([source,other],project="Project A",chat_id="c1",explicit_request_id=18)
        with self.assertRaises(ValueError):select_source([source,replace(source,request_id=19)],project="Project A",chat_id="c1")
    def test_reject_unverified_or_foreign(self):
        source=Source(17,"Project A","c1","Night garden","external-unknown",180,"a"*64,"b"*64)
        for bad in [source,replace(source,provenance="cobble-original",receipt_sha256="bad")]:
            with self.assertRaises(ValueError):select_source([bad],project="Project A",chat_id="c1")
        with self.assertRaises(ValueError):select_source([source],project="Project B",chat_id="c1")
if __name__=="__main__":unittest.main()
