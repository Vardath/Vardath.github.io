"""Verify installed conversation, saved context, and independent recall on one setup."""
import argparse
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


PROBE = r"""
import json,sys,threading
from pathlib import Path
archive,state,model=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.__main__ import OpenVINOChat
from cobble.memory_workers import RecallWorkers
from cobble.reception import Reception
from cobble.state import State

store=State(Path(state))
active=threading.Event()
release=threading.Event()
original=store.recalled
def checkpoint(project,chat,query,**kw):
    if threading.current_thread().name.startswith('cobble-active-recall'):
        active.set()
        if not release.wait(105):
            raise RuntimeError('Recall was not released after chat')
    return original(project,chat,query,**kw)

store.recalled=checkpoint
workers=RecallWorkers(store,'conversation-proof','main')
reception=Reception(store,'conversation-proof','main',OpenVINOChat(Path(model)),recall_workers=workers)
try:
    recalling=reception.submit('Recall the saved notes about the orchid.')
    if not active.wait(15) or recalling.done():
        raise ValueError('The persisted recall did not start independently')
    live=reception.submit('I am comparing Maple at $64 and River at $51. Which costs less and by how much?')
    reply=live.result(timeout=90)
    if 'River' not in reply or '13' not in reply or recalling.done():
        raise ValueError('Local chat was incorrect or waited for recall: '+reply)
    release.set()
    recalled=recalling.result(timeout=20)
    if 'lavender' not in recalled or 'Fern-93' not in recalled:
        raise ValueError('Both saved recall lanes were not recovered: '+recalled)
finally:
    release.set()
    reception.close()
"""


def observe(root, model, state):
    archive=root/'Cobble.pyz'
    def ask(text):
        result=subprocess.run([sys.executable,'-I',archive,'--state',state,
                              '--project','conversation-proof','--model-dir',model,'--ask',text],
                              capture_output=True,encoding='utf-8',timeout=110,check=True)
        return json.loads(result.stdout)['response']
    first=ask('I am comparing Cedar at $60 and Slate at $48. Which costs less and by how much?')
    corrected=ask('What changes if Slate now costs $72? Which costs less and by how much?')
    if 'Slate' not in first or '12' not in first or 'Cedar' not in corrected or '12' not in corrected:
        raise ValueError('Local conversation failed to apply the saved context or correction')
    if 'active memory' not in ask('Remember for this chat that the orchid render is lavender.'):
        raise ValueError('Active memory was not saved')
    if 'long-term memory' not in ask('Remember that the orchid library label is Fern-93.'):
        raise ValueError('Long-term memory was not saved')
    probe=subprocess.run([sys.executable,'-I','-c',PROBE,archive,state,model],
                         capture_output=True,encoding='utf-8',timeout=135)
    if probe.returncode:
        raise RuntimeError('Live local chat/recall check failed: '+probe.stderr)
    with closing(sqlite3.connect(state)) as db:
        saved=db.execute("SELECT response FROM chats WHERE project=? AND chat=? ORDER BY id",
                         ('conversation-proof','main')).fetchall()
        lanes=db.execute("SELECT detail FROM events WHERE kind='recall_lane' ORDER BY detail").fetchall()
        if len(saved)!=6 or saved[:2]!=[(first,),(corrected,)] or lanes!=[('active',),('long_term',)]:
            raise ValueError('Persisted transcript or recall events did not match the run')
        if db.execute('SELECT COUNT(*) FROM work').fetchone()[0]:
            raise ValueError('Ordinary conversation or recall incorrectly queued work')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('installer',type=Path)
    parser.add_argument('model',type=Path)
    parser.add_argument('receipt',type=Path)
    args=parser.parse_args()
    if sys.platform!='win32':
        parser.error('this acceptance fixture requires native Windows')
    root,setup,model=(x.resolve(strict=True) for x in (args.root,args.installer,args.model))
    with TemporaryDirectory(prefix='cobble-installed-conversation-') as folder:
        observe(root,model,Path(folder)/'conversation.sqlite')
    evidence={'platform':sys.platform,'installer_sha256':digest(setup),
              'app_archive_sha256':digest(root/'Cobble.pyz'),'local_model_applied_correction_after_restart':True,
              'conversation_preserved_after_restart':True,'saved_recall_did_not_block_chat':True,
              'both_saved_note_lanes_answered':True,'no_work_queued':True}
    args.receipt.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps(evidence))


if __name__=='__main__':
    main()
