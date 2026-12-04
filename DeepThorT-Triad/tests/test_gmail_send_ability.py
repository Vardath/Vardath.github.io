from email import policy
from email.parser import BytesParser
import unittest
from unittest.mock import patch
from deepthort_local import gmail_send as tool

class GmailSendTests(unittest.TestCase):
    def spec(self):
        return {'account':'owner@example.com','to':'friend@example.net','subject':'Hello 世界','body':'Plain text\nSecond line'}
    def test_exact_plain_text_and_no_extra_recipient(self):
        s=self.spec();msg=BytesParser(policy=policy.default).parsebytes(tool.prepare(s))
        self.assertEqual(str(msg['To']),s['to']);self.assertEqual(str(msg['Subject']),s['subject'])
        # SMTP wire format uses CRLF. Normalize only line endings; preserve body whitespace.
        self.assertEqual(msg.get_content().replace('\r\n','\n'),s['body']+'\n');self.assertIsNone(msg['Bcc'])
        self.assertIsNone(msg['Cc']);self.assertEqual(str(msg['From']),s['account'])
        self.assertEqual(msg.get_content_type(),'text/plain')
        for to in ('a@b.com,c@d.com','a@b.com\nBcc: c@d.com','a@b..com'):
            with self.assertRaises(ValueError):tool.prepare(dict(s,to=to))
        with self.assertRaises(ValueError):tool.prepare(dict(s,subject='Hello\nBcc: c@d.com'))
    def test_approval_account_and_single_send(self):
        s=self.spec()
        with patch.object(tool,'request',return_value=({'emailAddress':s['account']},'1')),patch.object(tool,'send_request',return_value=({'id':'abc'},'2')) as post:
            r=tool.send(s,'dummy',approved=True)
            self.assertEqual(r['status'],'provider_send_accepted');self.assertFalse(r['delivery_verified'])
            self.assertEqual(post.call_count,1)
        with patch.object(tool,'request',return_value=({'emailAddress':'other@example.com'},'1')),patch.object(tool,'send_request') as post:
            with self.assertRaises(ValueError):tool.send(s,'dummy',approved=True)
            post.assert_not_called()
        with self.assertRaises(PermissionError):tool.send(s,'dummy')
    def test_no_retry_on_uncertain_response(self):
        s=self.spec()
        with patch.object(tool,'request',return_value=({'emailAddress':s['account']},'1')),patch.object(tool,'send_request',side_effect=TimeoutError) as post:
            with self.assertRaises(TimeoutError):tool.send(s,'dummy',approved=True)
            self.assertEqual(post.call_count,1)

    def test_uncertain_attempt_survives_restart_and_requires_reconciliation(self):
        import tempfile,sqlite3
        from pathlib import Path
        from contextlib import closing
        s=self.spec()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'send.sqlite3'
            attempts=tool.SendAttempts(path)
            with patch.object(tool,'request',return_value=({'emailAddress':s['account']},'1')), \
                 patch.object(tool,'send_request',side_effect=TimeoutError) as post:
                with self.assertRaises(TimeoutError):tool.send(s,'dummy',approved=True,attempts=attempts)
                restarted=tool.SendAttempts(path)
                ident=restarted.unresolved(s)
                self.assertIsNotNone(ident)
                with self.assertRaisesRegex(ValueError,'unresolved'):
                    tool.send(s,'dummy',approved=True,attempts=restarted)
                self.assertEqual(post.call_count,1)
                with self.assertRaises(PermissionError):restarted.reconcile(ident,s,sent=False)
                self.assertFalse(restarted.reconcile(ident,dict(s,subject='Other'),sent=False,owner_confirmed=True))
                self.assertTrue(restarted.reconcile(ident,s,sent=False,owner_confirmed=True))
            with patch.object(tool,'request',return_value=({'emailAddress':s['account']},'1')), \
                 patch.object(tool,'send_request',return_value=({'id':'abc'},'2')) as post:
                self.assertEqual(tool.send(s,'dummy',approved=True,attempts=restarted)['message_id'],'abc')
                post.assert_called_once()
            self.assertIsNone(tool.SendAttempts(path).unresolved(s))
            with closing(sqlite3.connect(path)) as db:
                rows=db.execute('SELECT phase,provider_id FROM gmail_send_attempts ORDER BY id').fetchall()
                self.assertEqual(rows,[('owner_reviewed_not_sent',None),('accepted','abc')])
                self.assertNotIn('dummy',str(db.execute('SELECT * FROM gmail_send_attempts').fetchall()))
                self.assertNotIn(s['body'],str(db.execute('SELECT * FROM gmail_send_attempts').fetchall()))

    def test_durable_claim_is_atomic(self):
        import tempfile
        from pathlib import Path
        from concurrent.futures import ThreadPoolExecutor
        s=self.spec()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'send.sqlite3';attempts=tool.SendAttempts(path)
            def claim(_):
                try:return attempts.begin(s)
                except ValueError:return None
            with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(claim,range(4)))
            self.assertEqual(sum(x is not None for x in results),1)
            ident=attempts.unresolved(s)
            self.assertTrue(attempts.reconcile(ident,s,sent=True,owner_confirmed=True))
            self.assertIsNone(attempts.unresolved(s))

if __name__=='__main__':unittest.main()
