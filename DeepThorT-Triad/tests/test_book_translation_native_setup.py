from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from ci_native_book_translation import ensure_fixture_chat


class NativeFixtureSetup(TestCase):
    def test_starts_first_chat_through_new_chat_control(self):
        app=SimpleNamespace(current_chat=None,update=Mock())
        button=Mock()
        button.winfo_class.return_value='Button'
        button.cget.return_value='New chat'
        button.winfo_children.return_value=[]
        button.invoke.side_effect=lambda:setattr(app,'current_chat','created')
        toolbar=Mock()
        toolbar.winfo_class.return_value='Frame'
        toolbar.winfo_children.return_value=[button]
        frame=Mock()
        frame.winfo_class.return_value='Frame'
        frame.winfo_children.return_value=[toolbar]
        self.assertEqual(ensure_fixture_chat(app,frame),'created')
        button.invoke.assert_called_once_with()
        self.assertEqual(ensure_fixture_chat(app,frame),'created')
        button.invoke.assert_called_once_with()

    def test_produces_no_chat_identity_without_a_working_real_control(self):
        app=SimpleNamespace(current_chat=None,update=Mock())
        button=Mock()
        button.winfo_class.return_value='TButton'
        button.cget.return_value='New chat'
        button.winfo_children.return_value=[]
        with self.assertRaisesRegex(RuntimeError,'did not create a chat'):
            ensure_fixture_chat(app,button)
        button.cget.return_value='Not the New chat control'
        with self.assertRaisesRegex(RuntimeError,'Cannot find'):
            ensure_fixture_chat(app,button)
