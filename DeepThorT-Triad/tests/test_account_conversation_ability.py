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

if __name__=='__main__':unittest.main()
