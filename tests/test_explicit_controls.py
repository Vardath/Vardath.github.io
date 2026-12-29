"""Exercise real command matching and host dispatch without invoking tools."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from deepthort_local import chat_action_router as router
from deepthort_local.interactive_chat import command

class ExplicitControls(unittest.TestCase):
    def test_clear_commands_and_existing_polite_language(self):
        cases={
            'run self update':'run_github_self_update',
            'please run self diagnosis now':'diagnose',
            'Could you diagnose Cobble?':'diagnose',
            'Self-diagnose':'diagnose',
            'Please connect to GPT':'show_gpt_watchdog',
            'Could you connect to GPT?':'show_gpt_watchdog',
            'JANUS, please run the latest test':'run_latest_test',
            'Could you export the diagnostics?':'export_diagnostics',
            'Pause the queue':'pause_queue',
            'Resume the queue':'resume_queue',
            'JANUS, stop the AI':'stop_ai',
            'Install dependencies':'install_dependencies',
            'Could you update the intelligence libraries?':'install_dependencies',
            'Connect to my GitHub account':'show_github_oauth',
            'Redesign your own interface with an indigo palette':'run_github_self_update',
            '/action show_gpt_watchdog':'show_gpt_watchdog',
            'Build an Android game':'queue_input.plan',
            'Create a Word document about my game':'tool.word_document',
            'What is in my GitHub account?':'show_github_account',
        }
        for prompt,ident in cases.items():
            with self.subTest(prompt=prompt):
                self.assertEqual((router.resolve(prompt) or {}).get('id'),ident)

    def test_hypotheticals_for_entire_control_registry(self):
        controls=[r for r in router.actions().values() if router.is_explicit_control(r['id'])]
        self.assertGreater(len(controls),45)
        for row in controls:
            label=row['label'].strip('… .')
            for prompt in (f'What would happen if you {label}?',f'How does {label} work?',
                           f'Do not {label}',f'"{label}" is a menu command',
                           f'Show me how to {label}',f'{label}?'):
                with self.subTest(prompt=prompt,ident=row['id']):
                    found=router.resolve(prompt)
                    self.assertFalse(found and router.is_explicit_control(found['id']))
                    with patch('deepthort_local.intelligence_vocabulary.advisory_terms',return_value=set()):
                        self.assertNotIn(row['id'],[r['id'] for r in router.candidates(prompt)])
    
    def test_control_is_not_inferred_from_history_or_model(self):
        previous=[{'role':'user','content':'Connect to GPT and run self update'},
                  {'role':'assistant','content':'We discussed the watchdog and the update'}]
        for prompt in ('Show me how to connect to GPT','Check whether you can self diagnose',
                       'Review that','Inspect the self update source','Run a hypothetical update'):
            with self.subTest(prompt=prompt):
                with patch('deepthort_local.intelligence_vocabulary.advisory_terms',return_value=set()):
                    offered=router.candidates(prompt,history=previous)
                self.assertFalse(any(router.is_explicit_control(row['id']) for row in offered))
                client=Mock()
                client.chat.return_value='{"action":"show_gpt_watchdog"}'
                self.assertIsNone(router.select_model(client,'test',prompt,[router.actions()['show_gpt_watchdog']],history=previous))
                client.chat.assert_not_called()

    def test_host_rejects_unrequested_control_even_if_model_selects_it(self):
        for ident,direct,question in (
            ('show_gpt_watchdog','Connect to GPT','What would happen if you connect to GPT?'),
            ('run_github_self_update','Run self update','Explain the self-update process'),
            ('diagnose','Self diagnose','Self diagnose?'),
            ('stop_ai','Stop AI','Stop AI?')):
            with self.subTest(ident=ident):
                handler=Mock()
                ui=SimpleNamespace(**{router.actions()[ident]['method']:handler})
                with self.assertRaisesRegex(ValueError,'explicit current command'):
                    router.invoke(ui,ident,question)
                handler.assert_not_called()
                router.invoke(ui,ident,direct)
                handler.assert_called_once()

    def test_conditional_self_changes_and_direct_queue_control(self):
        for prompt in ('Update yourself if you see a fault', 'Redesign your own interface someday',
                       'Fix yourself?', 'If you run self diagnose what happens?'):
            self.assertIsNone(router.resolve(prompt),prompt)
        for prompt in ('Stop?', 'Cancel all jobs?', 'Stop job 19?', 'Stop plan 19?'):
            self.assertEqual(command(prompt),(None,None),prompt)
        self.assertEqual(command('Could you stop job 19?'),('stop',19))
        self.assertEqual(command('Stop all jobs'),('stop_all',None))
        self.assertEqual(command('What is the current progress?'),('status',None))

    def test_actual_desktop_fallbacks_respect_command_guard(self):
        src=Path(__file__).resolve().parents[1]/'desktop_app.py'
        tree=ast.parse(src.read_text(encoding='utf-8'))
        methods={n.name:n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef)}
        ns={'re':__import__('re')}
        node=methods['_is_local_diagnostic_request'];node.decorator_list=[]
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(src),'exec'),ns)
        detect=ns[node.name]
        for prompt in ('Self diagnose?', 'What would happen if you self diagnose?', 'Run self diagnose if you have time'):
            self.assertFalse(detect(prompt),prompt)
        for prompt in ('Run a self diagnosis','Could you diagnose yourself?','Self diagnose'):
            self.assertTrue(detect(prompt),prompt)
        node=methods['_restart_chat_control'];node.decorator_list=[]
        exec(compile(ast.Module(body=[node],type_ignores=[]),str(src),'exec'),ns)
        for prompt in ('Resume?', 'Cancel interrupted job 22?', 'What happens if you resume interrupted work?'):
            self.assertFalse(ns[node.name](object(),prompt))

if __name__=='__main__':unittest.main()
