"""Real conversation-memory store proof on the existing capped native broker.

Synthetic records only. No project files, owner memories, or second worker.
This gate checks explicit corrected historical statements, not arbitrary NLP
amendment comprehension or full product acceptance.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.conversation_memory import run_once,advice
from deepthort_local.client import LocalModelClient
from deepthort_local.reasoning_council import ReasoningCouncil
from deepthort_local.triad_profiles import MEMORY_PROFILE
from ci_broker_memory_evidence import instances,snapshots


def exercise(folder, client, health, *, pid):
    folder=Path(folder)
    conversations=ConversationStore(folder/'conversations.sqlite3')
    jobs=folder/'jobs.sqlite3'
    council=ReasoningCouncil(folder/'reasoning.sqlite3')

    def past(chat,project,text):
        ident=conversations.submit(chat,project,'chat',text)
        conversations.change(ident,'responded','Synthetic fixture',response='Assistant claim, not user evidence')
        return ident

    old=past('same','(general)','Use red as the indicator accent color.')
    updated=past('same','(general)','Correction: use indigo as the indicator accent color, not red.')
    other=past('foreign','(general)','Correction: use gold as the indicator accent color, not indigo.')
    foreign_project=past('same','separate-project','Correction: use green as the indicator accent color, not indigo.')
    current=conversations.submit('same','(general)','chat','What accent color should the indicator use?')
    calls=[]

    def select(evidence,prompt,tokens):
        # Exactly the actual independent background-memory invocation.
        calls.append(prompt)
        return council._run(client,role='MEMORY_SELECT',session='observer-'+evidence[:24],
                            evidence_sha=evidence,prompt=prompt,max_tokens=tokens)

    before=health()
    if before.get('pid')!=pid or before.get('backend')!='native-openvino-ir-cpu' or before.get('memory_model',{}).get('revision')!=MEMORY_PROFILE[2]:
        raise ValueError('Expected exact native broker and memory checkpoint')
    selected=None
    for _ in range(8):
        body=run_once(jobs,select)
        if body and body['identity']['id']==current:
            selected=body;break
    if selected is None or len(calls)!=1:
        raise ValueError('Corrected chat recall did not complete through exactly one native selector')
    evidence=json.loads(calls[0].split('CANDIDATES: ',1)[1])
    if [r['id'] for r in evidence]!=['C'+str(updated)]:
        raise ValueError('Stale or foreign history was offered')
    if [r['id'] for r in selected['selected']]!=['C'+str(updated)]:
        raise ValueError('Native memory did not choose the explicit correction')
    reopened=ConversationStore(folder/'conversations.sqlite3')
    recalled=advice(jobs,reopened.get(current))
    if ('use indigo as the indicator accent color' not in recalled or
            'Use red as the indicator accent color.' in recalled or 'use gold' in recalled or 'use green' in recalled):
        raise ValueError('Wrong persisted memory advisory')
    if reopened.get(old)['prompt']!='Use red as the indicator accent color.':
        raise ValueError('Original user history was changed')
    after=health()
    proof=snapshots(before,after,'long_term',generations=1)
    # An unrelated request must be empty without another native call.
    other_case=past('arithmetic','(general)','The homepage background is indigo.')
    no_recall=conversations.submit('arithmetic','(general)','chat','Calculate seven plus eleven.')
    none=None
    for _ in range(8):
        body=run_once(jobs,select)
        if body and body['identity']['id']==no_recall:
            none=body;break
    if none is None or none['selected'] or len(calls)!=1 or advice(jobs,conversations.get(no_recall)):
        raise ValueError('Unrelated arithmetic triggered an unnecessary memory selection')
    last=health();before_pid,before_row=instances(after);after_pid,after_row=instances(last)
    if before_pid!=after_pid or any(before_row[k]!=after_row[k] for k in ('pid','attempted','completed','failed','empty_answers','restart_attempts')):
        raise ValueError('Unrelated request changed the memory worker counters')
    return dict(proof,memory_revision=MEMORY_PROFILE[2],scope='installed-broker-explicit-conversation-correction',
                explicit_correction_verified=True,unrelated_no_native_call_verified=True,
                original_history_preserved=True,other_chat_and_project_excluded=True,
                persisted_advisory_verified=True,whole_release_verified=False)


def probe(process,health,temp):
    with TemporaryDirectory(prefix='cobble-native-memory-correction-',dir=temp) as folder:
        client=LocalModelClient(Path(folder)/'sessions.sqlite3',timeout=None)
        return exercise(folder,client,health,pid=process.pid)
