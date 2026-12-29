"""Native ordinary-conversation acceptance on one exact installed runtime."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event

archive,chat_model,recall_model,receipt=(Path(value).resolve() for value in sys.argv[1:])
assert sys.platform=='win32'
runtime=Path(sys.executable).resolve()
assert runtime.is_relative_to(archive.parent) and archive.name=='Cobble.pyz'
sys.path.insert(0,str(archive))
from cobble.chat_process import ChatProcess
from cobble.memory_workers import RecallWorkers
from cobble.model_profiles import PROFILES
from cobble.reception import Reception
from cobble.state import State


def verify_model(path,role):
    expected=PROFILES[role]
    on_disk=json.loads((path/'source-receipt.json').read_text(encoding='utf-8'))
    assert (on_disk['repo'],on_disk['revision'])==(expected.repository,expected.revision)
    return expected.revision


chat_revision=verify_model(chat_model,'receptionist')
recall_revision=verify_model(recall_model,'recall')
topic='ScenarioA'
with TemporaryDirectory(prefix='cobble-native-scenario-a-') as scratch:
    state_path=Path(scratch).resolve()/'conversation.sqlite'
    command=[runtime,'-I',archive,'--state',state_path,'--project',topic,'--model-dir',chat_model]
    def different_process(*prompts,chat='main'):
        output=subprocess.run([*command,'--chat',chat,*(value for prompt in prompts for value in ('--ask',prompt))],
                              capture_output=True,encoding='utf-8',check=True,timeout=210)
        return tuple(json.loads(line)['response'] for line in output.stdout.splitlines() if line.strip())

    question='A blue cup and an amber plate are on the table. Which object is amber? Answer briefly.'
    first,=different_process(question)
    assert re.search(r'\bplate\b',first,re.I),first
    active='Remember for this chat that the orchid exhibit uses a jade label.'
    long_term='Remember that the orchid collection is called Night Harbor.'
    later,new_active,new_long=different_process(
        'What color was the cup mentioned earlier? Answer briefly.',active,long_term)
    assert re.search(r'\bblue\b',later,re.I),later
    assert 'active memory' in new_active.lower() and 'long-term memory' in new_long.lower()
    state=State(state_path)
    past=state.history(topic,'main')
    assert tuple(past[0])==(question,first,'answered')
    assert any(row['response']==later and row['state']=='answered' for row in past)
    decoy='The orchid display shows a private marker.'
    saved_decoy,=different_process('Remember that '+decoy,chat='other')
    assert 'long-term memory' in saved_decoy.lower(),saved_decoy
    assert any(row['body']==decoy for row in state.recalled(topic,'other','orchid',lane='long_term'))
    entered=Event()
    proceed=Event()
    recall_process=ChatProcess(recall_model)

    class ObservedModel:
        def answer(self,frames,prompt,**options):
            entered.set()
            if not proceed.wait(12):
                raise RuntimeError('The concurrency proof did not release the recall worker')
            return recall_process.answer(frames,prompt,**options)

    front_process=ChatProcess(chat_model)
    front=Reception(state,topic,'main',front_process,recall_workers=RecallWorkers(state,topic,'main',ObservedModel()))
    try:
        collecting=front.submit('Recall the saved notes about the orchid.')
        assert entered.wait(8) and not collecting.done()
        immediate=front.submit('Progress?').result(timeout=3)
        assert 'no recorded work' in immediate.lower() and not collecting.done(),immediate
        proceed.set()
        found=collecting.result(timeout=130)
        assert 'jade label' in found and 'Night Harbor' in found and 'private marker' not in found,found
        assert 'local recall model stopped' not in found.lower()
        assert not state.list_work(topic,'main')
        with closing(sqlite3.connect(state_path)) as db:
            lanes=db.execute("SELECT detail,new_state FROM events WHERE kind='recall_lane' AND project=? AND chat='main' ORDER BY detail",
                             (topic,)).fetchall()
        assert lanes==[('active','model_order_verified'),('long_term','model_order_verified')],lanes
    finally:
        proceed.set()
        front.close()
        front_process.close()
        recall_process.close()

proof=dict(platform='win32', scenario='A', ordinary_local_model_reply_checked=True,
           exact_prior_transcript_reopened_in_new_process=True, ordinary_followup_used_prior_context=True,
           async_recall_used_pinned_local_model_in_both_lanes=True, scoped_saved_notes_retained=True,
           status_answered_before_recall_finished=True, work_queued=False,
           receptionist_revision=chat_revision, recall_revision=recall_revision,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
