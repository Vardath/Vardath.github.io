"""Conservative CI routing. Unknown or mixed operational changes run all tests."""
import os
import subprocess
import sys

ROOT='DeepThorT-Triad/'
DOCS={ROOT+x for x in ('README.md','TRIAD_README.md','USER_GUIDE.html',
    'INTERFACE_REDESIGN_REGISTER.md','INTERFACE_REDESIGN_PROGRESS.md',
    'DIAGNOSTIC_REPAIR_PROGRESS.md','FIXES_REGISTER.md','FIXES_PROGRESS.md')}
GUI={ROOT+x for x in ('deepthort_local/ui_help.py','deepthort_local/interface_preferences.py')}

def classify(paths):
    # Never infer that a mixed desktop_app.py change is presentation-only.
    # Test, workflow, shared runtime and all unidentified paths fail closed.
    paths=set(paths)
    if not paths:return 'full'
    if paths<=DOCS:return 'docs'
    if paths<=DOCS|GUI:return 'gui'
    return 'full'

def detect(base,head):
    try:
        if not base or not head or set(base)=={'0'}:return 'full'
        raw=subprocess.check_output(['git','diff','--no-renames','--name-only','-z',base,head,'--'],
                                    stderr=subprocess.DEVNULL,timeout=30)
        return classify(os.fsdecode(p) for p in raw.split(b'\0') if p)
    except (OSError,ValueError,subprocess.SubprocessError):
        return 'full'

if __name__=='__main__':
    mode='full' if os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch' else detect(
        os.environ.get('BASE_SHA',''),os.environ.get('HEAD_SHA',''))
    print('Verification scope:',mode)
    with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as out:out.write('mode='+mode+'\n')
