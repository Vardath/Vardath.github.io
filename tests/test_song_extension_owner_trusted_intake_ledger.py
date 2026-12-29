import json,sqlite3,unittest
import test_song_extension_owner_wav_intake as test_wav_intake
from deepthort_local.verified_music.extension_request import recognize
from deepthort_local.verified_music.trusted_intake_ledger import ensure,submit_capture,verify_bound
from deepthort_local.verified_music.wav_intake import _canonical,_inspect,_hash
# Reuse fixture helper without inheriting its test methods.
class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.fixture=test_wav_intake.TestIntake();self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.state,self.r=self.fixture.state,self.fixture.r
        self.db=sqlite3.connect(self.fixture.root/'conversation.sqlite')
        self.addCleanup(self.db.close)
        self.db.execute("""CREATE TABLE conversation_requests(id INTEGER PRIMARY KEY,
          project TEXT, chat_id TEXT, mode TEXT, prompt TEXT, attachments TEXT, state TEXT, source_job_id INTEGER)""")
        ensure(self.db);self.db.commit()
    def insert(self):
        r=self.r
        self.db.execute('INSERT INTO conversation_requests VALUES(?,?,?,?,?,?,?,?)',
          (r['id'],r['project'],r['chat_id'],r['mode'],r['prompt'],r['attachments'],'pending',None))
    def cap(self):
        return submit_capture(self.db,self.state,self.r,recognize)
    def active(self):
        self.db.execute("UPDATE conversation_requests SET state='running'");self.db.commit()
    def check(self,**kw):
        return verify_bound(self.db,self.state,{**self.r,**kw},recognize)
    def test_exact_and_repeat(self):
        self.insert();p,r=self.cap();self.assertEqual((p,r),self.cap());self.db.commit();self.active()
        self.assertEqual(self.check(),(p,r))
        self.fixture.path.unlink();self.assertEqual(self.check(),(p,r))
    def test_requires_open_transaction(self):
        self.insert();self.db.commit()
        with self.assertRaisesRegex(ValueError,'before the submission commits'):self.cap()
    def test_missing_receipt_rejected(self):
        self.insert();self.active()
        with self.assertRaisesRegex(ValueError,'No trusted'):self.check()
    def test_changed_prompt_row_rejected(self):
        self.insert();self.cap();self.active()
        self.db.execute("UPDATE conversation_requests SET prompt='Extend this attached song to 3 seconds'")
        with self.assertRaisesRegex(ValueError,'differs from original'):self.check()
    def test_wrong_scope(self):
        self.insert();self.cap();self.active()
        for k in ('project','chat_id'):
            with self.subTest(k=k),self.assertRaises(ValueError):self.check(**{k:'other'})
    def test_mutated_snapshot_and_matching_untrusted_receipt(self):
        self.insert();p,r=self.cap();self.active()
        raw=bytearray(p.read_bytes());raw[-2]^=1;p.write_bytes(raw)
        r.update(sha256=_hash(p),audio=_inspect(p))
        (p.parent/'receipt.json').write_bytes(_canonical(r))
        with self.assertRaisesRegex(ValueError,'trusted submission-time'):self.check()
    def test_cancelled_request_not_usable(self):
        self.insert();self.cap();self.active();self.db.execute("UPDATE conversation_requests SET state='cancelled'")
        with self.assertRaisesRegex(ValueError,'not bound to an active'):self.check()
    def test_rolled_back_snapshot_not_adopted(self):
        self.insert();old,old_receipt=self.cap();self.db.rollback();self.insert()
        original=old.read_bytes()
        self.fixture.write(self.fixture.path,8001)
        new,new_receipt=self.cap()
        self.assertNotEqual(old,new)
        self.assertNotEqual(old_receipt['binding']['host_capture_nonce'],new_receipt['binding']['host_capture_nonce'])
        self.assertNotEqual(old_receipt['sha256'],new_receipt['sha256'])
        self.assertEqual(old.read_bytes(),original)
        self.active()
        self.assertEqual(self.check(),(new,new_receipt))
    def test_caller_cannot_set_nonce(self):
        self.insert()
        with self.assertRaisesRegex(ValueError,'host-only'):
            submit_capture(self.db,self.state,{**self.r,'_host_capture_nonce':'0'*32},recognize)
    def test_database_nonce_tamper_never_uses_orphan(self):
        self.insert();old,receipt=self.cap();self.db.rollback();self.insert()
        self.cap();self.active()
        self.db.execute('UPDATE attached_audio_source_receipts SET capture_nonce=?',(receipt['binding']['host_capture_nonce'],))
        with self.assertRaisesRegex(ValueError,'trusted submission-time'):self.check()
    def test_legacy_job_not_owner(self):
        self.insert();self.db.execute('UPDATE conversation_requests SET source_job_id=1')
        with self.assertRaisesRegex(ValueError,'original chat submission'):self.cap()
    def test_restart_keeps_exact_provenance(self):
        self.insert();p,r=self.cap();self.active()
        self.db.close()
        self.db=sqlite3.connect(self.fixture.root/'conversation.sqlite');self.addCleanup(self.db.close)
        self.assertEqual(self.check(),(p,r))
if __name__=='__main__':unittest.main()
