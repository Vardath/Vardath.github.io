import unittest
from unittest.mock import patch
from deepthort_local import social_publish as tool

class SocialPublishTests(unittest.TestCase):
    def setUp(self):
        self.s={'account':'owner','text':'Hello & world','visibility':'unlisted'}
        self.account={'id':'123','acct':'owner','username':'owner'}
        self.token='dummy_token'
    def test_exact_account_and_single_post(self):
        posted={'id':'456','visibility':'unlisted','account':self.account}
        with patch.object(tool,'request',side_effect=[self.account,posted]) as req:
            r=tool.publish(self.s,self.token,approved=True)
            self.assertEqual(r['post_id'],'456')
            self.assertEqual(req.call_count,2)
            self.assertEqual(req.call_args_list[0].args[0],'/api/v1/accounts/verify_credentials')
            self.assertEqual(req.call_args_list[1].kwargs['body'],b'status=Hello+%26+world&visibility=unlisted')
            self.assertFalse(r['rendered_text_verified'])
        with self.assertRaises(PermissionError):tool.publish(self.s,self.token)
    def test_mismatch_and_uncertain_never_retry(self):
        with patch.object(tool,'request',return_value=dict(self.account,acct='different')) as req:
            with self.assertRaises(ValueError):tool.publish(self.s,self.token,approved=True)
            self.assertEqual(req.call_count,1)
        with patch.object(tool,'request',side_effect=[self.account,OSError('unknown')]) as req:
            with self.assertRaises(OSError):tool.publish(self.s,self.token,approved=True)
            self.assertEqual(req.call_count,2)
        with patch.object(tool,'request',side_effect=[self.account,{'id':'bad'}]) as req:
            with self.assertRaises(ValueError):tool.publish(self.s,self.token,approved=True)
            self.assertEqual(req.call_count,2)
    def test_persistent_account_bound_grant_without_post(self):
        from unittest.mock import Mock
        vault=Mock()
        with patch.object(tool,'request',return_value=self.account) as req:
            tool.save_authorization('owner',self.token,approved=True,backend=vault)
            self.assertEqual(req.call_count,1)
            self.assertEqual(req.call_args.args[0],'/api/v1/accounts/verify_credentials')
        name=tool.credential_target('owner')
        vault.put.assert_called_once_with(name,self.token)
        vault.get.return_value=self.token
        self.assertEqual(tool.saved_authorization('owner',approved=True,backend=vault),self.token)
        self.assertNotEqual(name,tool.credential_target('different'))
        with self.assertRaises(PermissionError):tool.saved_authorization('owner',backend=vault)
        with patch.object(tool,'request',return_value=dict(self.account,acct='different')):
            with self.assertRaises(ValueError):tool.save_authorization('owner',self.token,approved=True,backend=vault)
        self.assertEqual(vault.put.call_count,1)
        tool.forget_authorization('owner',approved=True,backend=vault)
        vault.remove.assert_called_once_with(name)

    def test_uncertain_post_retains_key_and_blocks_replay_after_restart(self):
        import tempfile,sqlite3
        from pathlib import Path
        from contextlib import closing
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'post.sqlite3';attempts=tool.PostAttempts(path)
            with patch.object(tool,'request',side_effect=[self.account,TimeoutError('lost response')]) as req:
                with self.assertRaises(TimeoutError):
                    tool.publish(self.s,self.token,approved=True,attempts=attempts)
                key=req.call_args_list[-1].kwargs['key']
            restarted=tool.PostAttempts(path);ident=restarted.unresolved(self.s)
            self.assertIsNotNone(ident)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT operation_key FROM social_post_attempts').fetchone()[0],key)
            with patch.object(tool,'request',return_value=self.account) as req:
                with self.assertRaisesRegex(ValueError,'unresolved'):
                    tool.publish(self.s,self.token,approved=True,attempts=restarted)
                req.assert_called_once()
            with self.assertRaises(PermissionError):restarted.reconcile(ident,self.s,published=False)
            self.assertFalse(restarted.reconcile(ident,dict(self.s,visibility='public'),published=False,owner_confirmed=True))
            self.assertTrue(restarted.reconcile(ident,self.s,published=False,owner_confirmed=True))
            posted={'id':'456','visibility':'unlisted','account':self.account}
            with patch.object(tool,'request',side_effect=[self.account,posted]) as req:
                self.assertEqual(tool.publish(self.s,self.token,approved=True,attempts=restarted)['post_id'],'456')
                self.assertNotEqual(req.call_args_list[-1].kwargs['key'],key)
            self.assertIsNone(tool.PostAttempts(path).unresolved(self.s))
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute('SELECT phase,provider_id FROM social_post_attempts ORDER BY id').fetchall(),
                                 [('owner_reviewed_not_published',None),('accepted','456')])
                rows=str(db.execute('SELECT * FROM social_post_attempts').fetchall())
                self.assertNotIn(self.token,rows);self.assertNotIn(self.s['text'],rows)

    def test_competing_post_attempts_admit_only_one(self):
        import tempfile
        from pathlib import Path
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as tmp:
            attempts=tool.PostAttempts(Path(tmp)/'post.sqlite3')
            def claim(_):
                try:return attempts.begin(self.s)
                except ValueError:return None
            with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(claim,range(4)))
            self.assertEqual(sum(x is not None for x in results),1)
            self.assertTrue(attempts.reconcile(attempts.unresolved(self.s),self.s,published=True,owner_confirmed=True))
            self.assertIsNone(attempts.unresolved(self.s))

    def test_bounds(self):
        for change in ({'account':'owner@elsewhere'},{'visibility':'direct'},{'text':'a'*401},{'text':'a\x00b'},{'text':'  '}):
            with self.assertRaises(ValueError):tool.checked(dict(self.s,**change))

if __name__=='__main__':unittest.main()
