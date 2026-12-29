"""Read-only background browser diagnostic. Accepts no user URL or HTML."""
import secrets
import sys
import time
from pathlib import Path

from .owned_browser_fixture import MAX_HTML,fixture,verify_rendered_document

_REQUESTS={'run the background browser test','test the background browser','test cobble’s background browser','test cobble\'s background browser'}
_EMBEDDED={'test the built-in browser','test the built in browser','run the built-in browser test'}
_CANCEL={'cancel the background browser test','stop the background browser test',
         'cancel the built-in browser test','stop the built-in browser test'}


def intent(prompt):
    value=' '.join(prompt.strip().rstrip('.!?').split()).casefold()
    if value in _REQUESTS:return 'test'
    if value in _EMBEDDED:return 'test_embedded'
    if value in _CANCEL:return 'cancel'
    return None


def fixture_command(exe,profile,page):
    from .browser_devtools import command
    return [arg for arg in command(exe,profile)[:-1] if not arg.startswith('--remote-debugging-')]+[
        '--dump-dom',page.as_uri()]


def render(root,state,cancelled=lambda:False):
    if sys.platform!='win32':
        raise RuntimeError('Background browser diagnostic requires Windows')
    from .action_guards import verify_guards
    from .browser_devtools import disposable_browser_directory,runtime
    from .triad_job import child_server,verify_root_cap

    verify_root_cap(include_cpu=True)
    root=Path(root).resolve(strict=True)
    state=Path(state).absolute()
    if state.is_symlink() or state.resolve()!=state or state.parent!=root:
        raise RuntimeError('Browser staging is not owned by this app')
    state.mkdir(exist_ok=True)
    if cancelled():raise RuntimeError('Background browser diagnostic cancelled')
    guard=runtime(root,{'browser':'edge'})
    with disposable_browser_directory(prefix='cobble-offline-edge-',dir=state) as tmp:
        stage=Path(tmp)
        profile=stage/'profile'
        profile.mkdir()
        page=stage/'owned-fixture.html'
        page.write_text(fixture(secrets.token_hex(20)),encoding='utf-8')
        log=stage/'rendered.txt'
        verify_guards([guard])
        with child_server(fixture_command(guard['path'],profile,page),stage,log) as (pid,alive):
            deadline=time.monotonic()+45
            while alive():
                if cancelled():raise RuntimeError('Background browser diagnostic cancelled')
                if time.monotonic()>=deadline or (log.exists() and log.stat().st_size>MAX_HTML):
                    raise RuntimeError('Offline Edge exceeded diagnostic limits')
                time.sleep(.15)
            if alive.code()!=0:
                raise RuntimeError('Offline Edge did not finish rendering')
            with log.open('rb') as stream:
                raw=stream.read(MAX_HTML+1)
            if len(raw)>MAX_HTML:
                raise RuntimeError('Offline Edge output exceeded the diagnostic limit')
            document=raw.decode('utf-8',errors='strict')
            if '<html' not in document or '</html>' not in document:
                raise RuntimeError('Edge did not return a complete rendered document')
            start=document.index('<html')
            end=document.rindex('</html>')+len('</html>')
            observed=verify_rendered_document(document[start:end])
    if cancelled():raise RuntimeError('Background browser diagnostic cancelled')
    return observed
