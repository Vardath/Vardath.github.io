"""Hosted variety: render the fixed offline page while another project remains unchanged."""
import argparse
import json
import os
from pathlib import Path
import sys

from deepthort_local.owned_browser_preview import fixture_command,render as render_preview


def hosted_output(path,env,platform,*,chat=False,embedded=False):
    if platform!='win32' or env.get('GITHUB_ACTIONS')!='true':
        raise ValueError('Disposable hosted Windows required')
    base=Path(env['RUNNER_TEMP']).resolve(strict=True)
    path=path.absolute()
    parent=path.parent.resolve(strict=True)
    filename=('Varied-Cobble-chat-WebView-proof.json' if embedded else
              'Varied-Cobble-chat-Edge-proof.json' if chat else 'Varied-Cobble-owned-Edge-proof.json')
    if parent!=base or path.name!=filename or path.exists() or path.is_symlink():
        raise ValueError('New evidence file under runner temporary root required')
    return parent/path.name


def render(proof,*,chat=False,embedded=False):
    from deepthort_local.browser_devtools import disposable_browser_directory
    root=Path(__file__).resolve().parent
    if chat:
        import unittest
        sys.path.insert(0,str(root/'tests'))
        from test_interface_acceptance import IntegratedInterfaceTests

        class LiveComposer(IntegratedInterfaceTests):
            state_workspace=root

            def live_edge(self):
                # Keep the fixed JavaScript benchmark while genuinely varying app state.
                app=self.app
                original_chat=app.current_chat
                project=(self.state/'Museum archive workspace')
                project.mkdir()
                scope=str(project.resolve())
                chat=app.chats.create(scope,'Unrelated exhibit planning')
                jid=app.jobs.submit(scope,chat,'vision','Synthetic exhibit scan')
                app.jobs.change(jid,'running','3 of 9 exhibit scans complete')
                before=app.jobs.get(jid)
                app.geometry('1138x765')
                app.update()
                self.observed=self._exercise_background_browser_chat(embedded=embedded)
                self.assertEqual(app.current_chat,original_chat)
                self.assertEqual(app.jobs.get(jid),before)
                view=app._simple_view
                view.show_advanced(5)
                app.update()
                self.assertEqual(app.tabs.index('current'),5)
                app._open_simple_workspace()
                app.update()
                self.assertTrue(view.visible)
                self.assertIn(self.observed,view.chat.transcript.get('1.0','end-1c'))
                self.assertEqual(app.jobs.get(jid),before)

        test=LiveComposer('live_edge')
        if embedded:
            # Capped children need not inherit a visible stderr. Keep bounded,
            # hosted-only unittest output for the fixed synthetic fixture.
            from unittest.mock import patch
            from deepthort_local import owned_webview_preview

            real_render=owned_webview_preview.render
            trace=proof.with_suffix('.trace')
            with trace.open('x',encoding='utf-8') as stream:
                def observed_render(*args,**kwargs):
                    stream.write('Renderer entered\n')
                    stream.flush()
                    try:
                        value=real_render(*args,**kwargs)
                    except (OSError,RuntimeError,ValueError) as error:
                        stream.write(type(error).__name__+': '+str(error)[:240]+'\n')
                        stream.flush()
                        raise
                    stream.write('Renderer returned verified fixture\n')
                    stream.flush()
                    return value

                with patch.object(owned_webview_preview,'render',side_effect=observed_render):
                    outcome=unittest.TextTestRunner(stream=stream,verbosity=2).run(unittest.TestSuite([test]))
        else:
            outcome=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([test]))
        if not outcome.wasSuccessful() or outcome.testsRun!=1 or outcome.skipped:
            raise RuntimeError('The hosted live composer test did not pass')
        if test.state.exists():
            raise RuntimeError('The hosted live composer state was not cleaned')
        observed=test.observed
    else:
        with disposable_browser_directory(prefix='cobble-browser-state-',dir=root) as workspace:
            observed=render_preview(root,workspace)
    result=dict(platform='win32',source_commit=os.environ['GITHUB_SHA'],browser='Microsoft Edge',
         observed_text=observed,owned_offline_fixture=True,disposable_profile_cleaned=True,
         external_accounts_used=False,from_cobble_chat=chat,embedded_webview2=embedded,
         full_browser_feature_verified=False,variant='independent-museum-work-v1',
         unrelated_project_unchanged=bool(chat),transcript_after_navigation=bool(chat))
    with proof.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('proof',type=Path)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--chat',action='store_true')
    modes.add_argument('--embedded-chat',action='store_true')
    parser.add_argument('--capped',action='store_true')
    args=parser.parse_args()
    chat=args.chat or args.embedded_chat
    proof=hosted_output(args.proof,os.environ,sys.platform,chat=chat,embedded=args.embedded_chat)
    if args.capped:
        render(proof,chat=chat,embedded=args.embedded_chat)
    else:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        return run_capped([sys.executable,'-E',__file__,str(proof),'--capped'] +
            (['--embedded-chat'] if args.embedded_chat else ['--chat'] if args.chat else []),
            cwd=str(Path(__file__).resolve().parent),percent=DESKTOP_CPU_PERCENT,
            ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
            policy_event=lambda line:print(line,flush=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
