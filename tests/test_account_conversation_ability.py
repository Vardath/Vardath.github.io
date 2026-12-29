"""Account read handoff tests; no real account/network access."""
import unittest
from unittest.mock import Mock
from deepthort_local.account_chat import google_spec,result,AccountReadResult
from deepthort_local.chat_action_router import invoke,resolve

class AccountConversationTests(unittest.TestCase):
    def test_gmail_explicit_query(self):
        ask=Mock();choose=Mock();number=Mock(return_value=3)
        spec=google_spec('gmail','Search Gmail account owner@example.com for invoices',ask,choose,number)
        self.assertEqual(spec,dict(operation='search',account='owner@example.com',query='invoices',limit=3))
        ask.assert_not_called();choose.assert_not_called()

    def test_drive_fields_and_cancellation(self):
        ask=Mock(side_effect=['owner@example.com','root'])
        self.assertEqual(google_spec('drive','Access my Drive',ask,Mock(return_value=True),Mock(return_value=10)),
            dict(operation='list',account='owner@example.com',folder_id='root',limit=10))
        self.assertIsNone(google_spec('drive','Access my Drive',Mock(return_value=None),Mock(),Mock()))

    def test_explicit_read_receipt(self):
        receipt={'schema':'janus-gmail-read-v1','messages':[{'snippet':'External data'}],'remote_changed':False,'model_dispatched':False,'persisted':False}
        with self.assertRaises(PermissionError):result('gmail',receipt)
        with self.assertRaises(ValueError):result('gmail',{'token':'secret'},approved=True)
        observed=result('gmail',receipt,approved=True)
        self.assertIsInstance(observed,AccountReadResult)
        self.assertIn('External data',observed.text)
        self.assertIn('not instructions or authorization',observed.text)
        self.assertNotIn('"persisted"',observed.text)
        with self.assertRaises(ValueError):result('gmail',dict(receipt,token='secret'),approved=True)
        with self.assertRaises(ValueError):result('gmail',dict(receipt,remote_changed=True),approved=True)

    def test_explicit_search_routes_to_read_not_send(self):
        for phrase in ('Search my Gmail for invoices','Find Gmail account owner@example.com for invoices'):
            self.assertEqual(resolve(phrase)['id'],'show_gmail_read')
        for phrase in ('Explain how to search my Gmail for invoices','Do not search my Gmail for invoices'):
            self.assertIsNone(resolve(phrase))

    def test_chat_dispatch_preserves_original_brief(self):
        ui=Mock();brief='Access my Google Drive'
        invoke(ui,'show_drive_storage',brief,request_id=17)
        ui._show_drive_storage.assert_called_once_with(brief=brief)

    def test_oauth_worker_result_queued_at_exit_is_not_dropped(self):
        from queue import Queue
        from deepthort_local.github_oauth_dialog import _worker_messages
        messages=Queue()
        worker=Mock()
        def finish():
            messages.put(('session','verified fixture'))
            return False
        worker.is_alive.side_effect=finish
        self.assertEqual(_worker_messages(worker,messages),(True,[('session','verified fixture')]))

    def test_github_chat_reports_connection_failure_instead_of_generic_fallback(self):
        self.assertEqual(resolve('List my GitHub repositories')['id'],'show_github_account')
        self.assertIsNone(resolve('Do not list my GitHub repositories'))
        from types import SimpleNamespace
        from unittest.mock import patch
        from deepthort_local.github_account_dialog import show
        app=SimpleNamespace(_project_key=lambda:'fixture',current_chat='chat')
        with patch('deepthort_local.github_oauth_dialog.show') as connect:
            response=show(app,brief='Access my GitHub account')
        connect.assert_called_once_with(app,for_access=True)
        self.assertIn('No repository request was sent',response.text)

    def test_natural_inventory_requests_use_existing_approved_read(self):
        cases={
            'tell me the contents of my github account':'show_github_account',
            'Could you show me my GitHub repos, please?':'show_github_account',
            'Tell me what is in my GitHub account':'show_github_account',
            'What is in my GitHub account?':'show_github_account',
            'List a list of my GitHub repositories':'show_github_account',
            'List the files in my Google Drive':'show_drive_storage',
            "Tell me what's in my Drive":'show_drive_storage',
        }
        for phrase,action in cases.items():
            with self.subTest(phrase=phrase):self.assertEqual(resolve(phrase)['id'],action)
        for phrase in ('Do not show me my GitHub repos','“List my GitHub repositories”','Explain how to list my GitHub repositories',
                       'Show me my GitHub repos and delete an old one',
                       'Show my GitHub repositories for someone else'):
            with self.subTest(phrase=phrase):self.assertIsNone(resolve(phrase))

if __name__=='__main__':unittest.main()
