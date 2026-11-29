"""Exercise the installed chat router and real desktop dispatch without Tk startup."""
import ast
import inspect
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local.chat_action_router import (
    actions,resolve,candidates,select_model,is_status_request,invoke,
    needs_typed_preparation,prepare_typed,typed_paths,
)
from deepthort_local.latest_acceptance import guarded_native_probe


class Composer:
    def __init__(self,text=''):self.text=text
    def get(self,*args):return self.text
    def delete(self,*args):self.text=''
    def insert(self,index,text):self.text=text


class ChatRoutingTests(unittest.TestCase):
    def test_registry_targets_existing_desktop_handlers_and_typed_allowlist(self):
        import desktop_app as app
        source=Path(app.__file__).read_text(encoding='utf-8')
        tree=ast.parse(source)
        methods={node.name:node for node in ast.walk(tree) if isinstance(node,ast.FunctionDef)}
        method=methods['_review_typed_tool']
        table=next(ast.literal_eval(node.value) for node in method.body
                   if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='allowed' for t in node.targets))
        self.assertGreater(len(actions()),300)
        for ident,row in actions().items():
            with self.subTest(ident=ident):
                handler=getattr(app.DeepThorTDesktop,row['method'])
                inspect.signature(handler).bind(None,*row['args'],**row['kwargs'])
                if row['method']=='_review_typed_tool':
                    name,suffix,label=row['args']
                    self.assertEqual(table[name],(suffix,label))
                    self.assertTrue((Path(app.__file__).parent/'deepthort_local'/(name+'.py')).is_file())

    def test_clear_natural_commands_preserve_ordinary_conversation(self):
        cases={
            'JANUS, please run the latest test':'run_latest_test',
            'Could you export the diagnostics?':'export_diagnostics',
            'Pause the queue':'pause_queue',
            'Resume the queue':'resume_queue',
            'JANUS, stop the AI':'stop_ai',
            'Build an Android space management game':'queue_input.plan',
            'Redesign your own interface with an indigo palette':'run_github_self_update',
            'Create a Word document about game mechanics':'tool.word_document',
            'Generate an image of a dragon':'queue_image',
            'Run Python unit tests':'python_tests',
            '/action tool.word_document':'tool.word_document',
        }
        # The definite article is ordinary language, not a requirement for
        # the user to reproduce a UI label exactly.
        for text,ident in cases.items():
            with self.subTest(text=text):
                found=resolve(text)
                self.assertIsNotNone(found,text)
                self.assertEqual(found['id'],ident)
        for text in ('What does run latest test do?','How do I stop AI?',
                     'Do not stop AI','Explain how to create a spreadsheet',
                     '"Run latest test" is a button','Hello JANUS'):
            self.assertIsNone(resolve(text),text)
            self.assertFalse(candidates(text),text)
        self.assertTrue(is_status_request('JANUS, report current status'))
        self.assertFalse(is_status_request('JANUS, create a game'))

    def test_unknown_model_selection_never_becomes_python_or_unoffered_action(self):
        offered=candidates('Inspect the installed game sources')
        self.assertTrue(offered)
        client=Mock()
        client.chat.return_value='{"action":"_quit"}'
        self.assertIsNone(select_model(client,'selection','Inspect sources',offered))
        client.chat.return_value=json.dumps({'action':offered[0]['id'],'args':['untrusted']})
        self.assertIsNone(select_model(client,'selection','Inspect sources',offered))
        client.chat.return_value=json.dumps({'action':offered[0]['id']})
        self.assertEqual(select_model(client,'selection','Inspect sources',offered),offered[0])

    def test_existing_handlers_receive_exact_brief_or_supplied_typed_paths(self):
        ui=SimpleNamespace(input=Composer(),_queue_input=Mock(),_review_typed_tool=Mock(),
                           _run_github_self_update=Mock())
        brief='Build a project using Python; preserve every constraint.'
        invoke(ui,'queue_input.plan',brief)
        ui._queue_input.assert_called_once_with('plan')
        self.assertEqual(ui.input.text,brief)
        command='Create a Word document using "request.json" as "report.docx"'
        invoke(ui,'tool.word_document',command)
        ui._review_typed_tool.assert_called_once_with(*actions()['tool.word_document']['args'],
                                                      source='request.json',output='report.docx')
        self.assertFalse(needs_typed_preparation(actions()['tool.word_document'],command))
        self.assertTrue(needs_typed_preparation(actions()['tool.word_document'],'Create a Word document about my project'))
        invoke(ui,'run_github_self_update','Redesign your own interface.')
        ui._run_github_self_update.assert_called_once_with(brief='Redesign your own interface.')

    def test_model_prepares_native_typed_spec_without_writing_or_executing(self):
        from deepthort_local.word_document import checked
        spec={'title':'Project','subtitle':'','theme':'navy','page_size':'A4',
              'blocks':[{'type':'paragraph','text':'Exact project information.'}]}
        with tempfile.TemporaryDirectory() as folder:
            client=Mock()
            client.chat.return_value=json.dumps({'spec':spec,'output':'report.docx'})
            result=prepare_typed(client,'spec',actions()['tool.word_document'],
                                 'Create a Word document titled Project with exact project information.',folder)
            self.assertEqual(checked(result['spec']),spec)
            self.assertEqual(list(Path(folder).iterdir()),[])
            client.chat.return_value=json.dumps({'spec':spec,'output':'../escape.docx'})
            with self.assertRaises(ValueError):
                prepare_typed(client,'bad',actions()['tool.word_document'],'Create a Word document',folder)
            client.chat.return_value=json.dumps({'missing':'document content'})
            self.assertEqual(prepare_typed(client,'missing',actions()['tool.word_document'],
                                           'Create a Word document',folder),{'missing':'document content'})

    def test_actual_desktop_send_invokes_existing_test_button_without_inference(self):
        import desktop_app as app
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            ui=SimpleNamespace(input=Composer('JANUS, please run the latest test'),
                imported_spec_source=None,attachments=[],current_chat='chat',project=root,
                _project_key=lambda:str(root),conversations=app.ConversationStore(root/'conversations.sqlite3'),
                _clear_imported_specification=Mock(),_run_latest_test=Mock(),
                _reload_chat=Mock(),_render_reply_notice=Mock())
            ui._invoke_chat_action=lambda action,original:app.DeepThorTDesktop._invoke_chat_action(ui,action,original)
            with patch.object(app,'record'):
                app.DeepThorTDesktop._queue_input(ui,'chat')
            ui._run_latest_test.assert_called_once_with()
            item=ui.conversations.thread('chat')[-1]
            self.assertEqual(item['state'],'responded')
            self.assertIn('Invoked existing operation: Run latest test',item['response'])
            self.assertEqual(item['prompt'],'JANUS, please run the latest test')

    def test_game_priority_deferral_not_a_backend_failure(self):
        cancel=threading.Event()
        probe=Mock(side_effect=ValueError('Speech synthesis deferred'))
        self.assertEqual(guarded_native_probe(probe,cancelled=cancel,gaming=lambda:True)['status'],'blocked')
        probe.assert_not_called()
        game=Mock(side_effect=[False,True])
        self.assertEqual(guarded_native_probe(probe,cancelled=cancel,gaming=game)['status'],'blocked')
        cancel.set()
        self.assertEqual(guarded_native_probe(probe,cancelled=cancel,gaming=lambda:False)['status'],'cancelled')


if __name__=='__main__':unittest.main()
