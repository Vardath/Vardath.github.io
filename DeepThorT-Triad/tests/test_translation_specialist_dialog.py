import tempfile,unittest,queue
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from contextlib import contextmanager
from deepthort_local import translation_specialist_dialog as d
class DialogTest(unittest.TestCase):
    def ui(self):
        return SimpleNamespace(installing=False,install_process=None,current_chat='chat',_project_key=lambda:'project',
          _direct_chat_notice=Mock(),conversations=Mock(),input=Mock(),_clear_imported_specification=Mock(),
          _reload_chat=Mock(),_quitting=False,events=queue.Queue())
    def receipt(self,pair):
        row=d.PACKS[pair]
        return dict(pair=pair,archive_sha256=row['archive_sha256'],model_sha256=row['files']['model.bin']['sha256'],license=row['license'],downloaded=True)
    def test_literal_routing(self):
        for text in ('Install an English-French translation pack','Cobble, install the English to French translation pack','/action install_translation_en_fr'):
            self.assertEqual(d.intent(text),'en-fr')
        for text in ('Install translation pack it-fr','Please install an Italian-French translation pack'):
            self.assertEqual(d.intent(text),'it-fr')
        for text in ('Install translation pack en-fr and delete data','Install a Sanskrit-French translation pack','"Install translation pack en-fr"','Install translation pack en-fr?','Install https://bad.invalid','Install translation pack en-fr\nOther'):
            self.assertIsNone(d.intent(text))
    def test_decline_no_install_or_state_change(self):
        ui=self.ui();run=Mock()
        d.start(ui,'root','state','Install translation pack en-fr','en-fr',approve=lambda _:False,run=run)
        run.assert_not_called();ui.conversations.submit.assert_not_called()
        self.assertFalse(ui.installing);self.assertIsNone(ui.install_process);ui._direct_chat_notice.assert_called_once()
    def test_approved_receipt_returns_to_original_turn(self):
        ui=self.ui();ui.conversations.submit.return_value=74
        reviews=[]
        handle=d.start(ui,'root','state','Install translation pack it-fr','it-fr',approve=lambda t:reviews.append(t) or True,run=lambda *args:self.receipt('it-fr'))
        event=ui.events.get(timeout=3)
        self.assertEqual((event[0],event[1],event[3]),('translation_pack_reply',74,True))
        self.assertIn('Italian to French',event[2]);self.assertIs(event[4],handle)
        self.assertEqual(handle.poll(),0);self.assertIn(d.PACKS['it-fr']['archive_sha256'],reviews[0])
    def test_wrong_receipt_fails_visible_turn(self):
        ui=self.ui();ui.conversations.submit.return_value=75
        r=self.receipt('en-fr');r['model_sha256']='bad'
        handle=d.start(ui,'root','state','Install translation pack en-fr','en-fr',approve=lambda _:True,run=lambda *args:r)
        event=ui.events.get(timeout=3)
        self.assertEqual((event[1],event[3],handle.poll()),(75,False,1));self.assertNotIn('Verified English',event[2])
    def test_failure_stage_retains_only_allowlisted_fixed_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            log=Path(folder)/'install.log'
            log.write_text('COBBLE_PACK_STAGE runtime_compatibility\nPIP private incidental text\n'
                           'COBBLE_PACK_STAGE injected_value\n')
            self.assertEqual(d.installer_failure_stage(log),'runtime_compatibility')
            log.write_text('COBBLE_PACK_STAGE publisher_archive\nCOBBLE_PACK_STAGE native_conversion\n')
            self.assertEqual(d.installer_failure_stage(log),'native_conversion')
            self.assertEqual(d.installer_failure_stage(log.with_name('missing')),'unknown')

    def test_nested_process_scope_closed_on_cancel(self):
        h=d.InstallHandle();closed=[]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve(strict=True);state=root/'state';state.mkdir()
            @contextmanager
            def child(*args,**kw):
                def alive():
                    h.terminate();return True
                alive.member=lambda pid:pid==101
                try:yield 101,alive
                finally:closed.append(True)
            with patch('deepthort_local.triad_job.verify_root_cap'),patch('deepthort_local.triad_job.child_server',child):
                with self.assertRaises(InterruptedError):d.supervised(root,state,'en-fr',h,lambda:False)
            self.assertEqual(closed,[True]);self.assertEqual(h.pid,101)
    def test_path_and_receipt_rejected(self):
        with self.assertRaises(ValueError):d.checked_receipt('en-fr',self.receipt('it-fr'))
        with self.assertRaises(ValueError):d.start(self.ui(),'root','state','Install translation pack en-fr','it-fr',approve=lambda _:True)
    def test_complete_reference_install_discloses_corpus_and_disk(self):
        text=d.approval_text(d.reference.PACK)
        self.assertIn('28 editions, 224 source archives',text)
        self.assertIn('90.0 GB',text)
        self.assertIn('Coverage varies by language',text)
        self.assertIn('No translation text is sent online',text)
