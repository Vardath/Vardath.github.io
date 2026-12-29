import tempfile
import unittest
import urllib.request,urllib.parse,urllib.error,http.cookiejar
from pathlib import Path
from dataclasses import replace
from owned_audio_service_fixture import Ledger,Request,waveform,verify_download,service
class FixtureTest(unittest.TestCase):
    def setUp(self):
        self.req=Request('A synthetic chime','Loop',1,'1'*32)
    def test_approval_tampering(self):
        ledger=Ledger()
        with self.assertRaises(ValueError):ledger.generate(self.req)
        ledger.approve(self.req)
        for req in (replace(self.req,prompt='different'),replace(self.req,kind='One-shot'),replace(self.req,max_credits=2),replace(self.req,request_id='2'*32)):
            with self.assertRaises(ValueError):ledger.generate(req)
        self.assertEqual(ledger.credits,2)
        with self.assertRaises(ValueError):ledger.approve(replace(self.req,prompt='different'))
    def test_restart_reuses_exact_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'ledger.json'
            ledger=Ledger(path);ledger.approve(self.req);first=ledger.generate(self.req)
            reopened=Ledger(path)
            self.assertEqual(reopened.generate(self.req),first)
            self.assertEqual(reopened.credits,1)
            second=replace(self.req,request_id='2'*32)
            reopened.approve(second);reopened.generate(second)
            third=replace(self.req,request_id='3'*32)
            reopened.approve(third)
            with self.assertRaises(ValueError):reopened.generate(third)
            self.assertEqual(reopened.generate(self.req),first)
    def test_real_http_service(self):
        ledger=Ledger()
        with tempfile.TemporaryDirectory() as tmp,service(ledger) as url:
            jar=http.cookiejar.CookieJar()
            client=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            form=urllib.parse.urlencode(dict(prompt=self.req.prompt,kind=self.req.kind,request_id=self.req.request_id)).encode()
            with self.assertRaises(urllib.error.HTTPError) as blocked:
                client.open(url+'/generate',form)
            self.assertEqual(blocked.exception.code,403)
            self.assertIn(b'Open synthetic session',client.open(url).read())
            self.assertIn(b'Sound effect studio',client.open(url+'/session',b'').read())
            with self.assertRaises(urllib.error.HTTPError) as declined:
                client.open(url+'/generate',form)
            self.assertEqual(declined.exception.code,422)
            self.assertEqual(ledger.credits,2)
            ledger.approve(self.req)
            first=client.open(url+'/generate',form).read()
            second=client.open(url+'/generate',form).read()
            self.assertEqual(first,second)
            self.assertEqual(ledger.credits,1)
            r=ledger.receipts[self.req.request_id]
            self.assertIn(r['sha256'].encode(),first)
            path=Path(tmp)/'download.wav'
            path.write_bytes(client.open(url+'/download?id='+self.req.request_id).read())
            self.assertTrue(verify_download(path,r))
    def test_download(self):
        ledger=Ledger();ledger.approve(self.req);receipt=ledger.generate(self.req)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'audio.wav';path.write_bytes(waveform('Loop'))
            self.assertTrue(verify_download(path,receipt))
            path.write_bytes(waveform('One-shot'))
            with self.assertRaises(ValueError):verify_download(path,receipt)
if __name__=='__main__':unittest.main()
