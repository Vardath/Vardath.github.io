"""Owned cross-project historical example proof on the existing single native worker."""
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
import json,sqlite3
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.conversation_memory import run_once,advice
from deepthort_local.client import LocalModelClient
from deepthort_local.reasoning_council import ReasoningCouncil
from deepthort_local.triad_profiles import MEMORY_PROFILE
from ci_broker_memory_evidence import instances,snapshots

SOURCE='Vessel ownership serialization: regression test saves, reloads, and checks the original owner identifier.'
CURRENT='Implement a vessel ownership serialization regression test to check the owner survives save and reload.'

def exercise(folder,client,health,*,pid):
    folder=Path(folder)
    conversations=ConversationStore(folder/'conversations.sqlite3')
    jobs=folder/'jobs.sqlite3'
    council=ReasoningCouncil(folder/'reasoning.sqlite3')
    def past(chat,project,mode,text):
        ident=conversations.submit(chat,project,mode,text)
        conversations.change(ident,'responded','Synthetic fixture',response='Unverified assistant output, not evidence.')
        return ident
    past('general','(general)','draft_plan','Vessel ownership serialization: unrelated general instruction.')
    past('ordinary','foreign-chat','chat','Vessel ownership serialization: unrelated ordinary conversation.')
    past('music','old-music','draft_plan','Compose a harp melody with a quiet cadence.')
    source=past('old','old-vessels','draft_plan',SOURCE)
    current=conversations.submit('current','new-vessels','draft_plan',CURRENT)
    calls=[]
    def select(key,prompt,tokens):
        answer=council._run(client,role='MEMORY_SELECT',session='observer-'+key[:24],
                            evidence_sha=key,prompt=prompt,max_tokens=tokens)
        calls.append({'prompt':prompt,'answer':answer})
        return answer
    before=health()
    if before.get('pid')!=pid or before.get('backend')!='native-openvino-ir-cpu' or before.get('memory_model',{}).get('revision')!=MEMORY_PROFILE[2]:
        raise ValueError('Expected exact installed single memory worker')
    body=None
    for _ in range(12):
        selected=run_once(jobs,select)
        if selected and selected['identity']['id']==current:body=selected;break
    expected_id='X'+str(source)
    if body is None or len(calls)!=1 or [x['id'] for x in body['selected']]!=[expected_id]:
        raise ValueError('Scoped historical example was not selected by native memory')
    evidence=json.loads(calls[0]['prompt'].split('CANDIDATES: ',1)[1])
    if evidence!=[{'id':expected_id,'kind':'cross_project_user_statement','observation':SOURCE}]:
        raise ValueError('Unrelated or non-planning source reached native packet')
    reopened=ConversationStore(conversations.path)
    recalled=advice(jobs,reopened.get(current),budget=1200)
    if SOURCE not in recalled or 'cross_project_example_not_requirement' not in recalled or 'Unverified assistant output' in recalled:
        raise ValueError('Persisted example lost source or advisory meaning')
    after=health()
    proof=snapshots(before,after,'long_term',generations=1)
    ordinary=conversations.submit('another','new-vessels','chat',CURRENT)
    for _ in range(12):
        body=run_once(jobs,select)
        if body and body['identity']['id']==ordinary:break
    else:raise ValueError('Ordinary chat did not settle')
    if body['selected'] or advice(jobs,reopened.get(ordinary),budget=1200) or len(calls)!=1:
        raise ValueError('Cross-project data leaked into ordinary chat')
    # Restrict reuse when original historical evidence changes.
    with closing(sqlite3.connect(conversations.path)) as db,db:
        db.execute('UPDATE conversation_requests SET prompt=? WHERE id=?',('Changed prior source fixture',source))
    if advice(jobs,reopened.get(current),budget=1200):
        raise ValueError('Stale historical example was reused')
    last=health();before_pid,before_row=instances(after);after_pid,after_row=instances(last)
    if before_pid!=after_pid or any(before_row[k]!=after_row[k] for k in ('pid','attempted','completed','failed','empty_answers','restart_attempts')):
        raise ValueError('No-recall controls changed native worker counters')
    return dict(proof,memory_revision=MEMORY_PROFILE[2],scope='installed-broker-cross-project-example',
                cross_project_example_verified=True,advisory_not_requirement=True,ordinary_chat_excluded=True,
                stale_source_rejected=True,unrelated_sources_excluded=True,native_selection_count=1,
                whole_release_verified=False)

def probe(process,health,temp):
    with TemporaryDirectory(prefix='cobble-cross-project-memory-',dir=temp) as folder:
        client=LocalModelClient(Path(folder)/'sessions.sqlite3',timeout=None)
        return exercise(folder,client,health,pid=process.pid)
