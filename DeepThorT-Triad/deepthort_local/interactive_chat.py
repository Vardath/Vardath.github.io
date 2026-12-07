"""Local receptionist and spare-worker chat, separate from project execution."""
import re
from .chat_action_router import normalized

COMMANDS={
    'stop this build':'stop', 'stop the build':'stop', 'cancel this build':'stop',
    'cancel the build':'stop','stop this job':'stop','stop working on this':'stop',
    'status':'status','progress':'status','what are you working on':'status',
    'how is the build going':'status','what is the build status':'status',
    'how goes it':'status','progress report':'status','how is it going':'status',
    'what is the progress':'status','how far along are you':'status',
    'is the job running':'status',
    'has the build started':'status','is the build done':'status',
    'did the build finish':'status','what happened to the job':'status',
    'are you still working':'status','what is happening':'status',
    'what is the team doing':'status','what are the models doing':'status',
    'what is taking so long':'status','why is it taking so long':'status',
    'is anyone working on it':'status','has anything been built yet':'status',
    'what happened to my request':'status','what happened to the rebuild':'status',
    'how is the rebuild going':'status',
}
def command(text):
    raw=text.strip()
    match=re.fullmatch(r'(?i)(?:amend|correction|change direction)\s*:\s*(\S[\s\S]*)',raw)
    if match:return 'amend',match[1].strip()
    norm=normalized(raw)
    # The name is optional; never strip it from a substantive team request.
    norm=re.sub(r'^(?:(?:hey|hi) )?receptionist ', '', norm)
    if norm in ('hi','hello','hey','receptionist','hi receptionist','hey receptionist',
                'hello receptionist','are you there','can we talk while you work',
                'can i still talk to you','what can the receptionist do'):
        return 'greet',None
    match=re.fullmatch(r'(stop|cancel|open|show) job ([1-9][0-9]*)',norm)
    if match and len(match[2])<=12:
        return ('open' if match[1] in ('open','show') else 'stop'),int(match[2])
    clauses=[normalized(part) for part in re.split(r'[?;]+',raw) if normalized(part)]
    if clauses and COMMANDS.get(clauses[0])=='status' and all(
            COMMANDS.get(part)=='status' or part in ('has it run','what is going on') for part in clauses[1:]):
        return 'status',None
    return COMMANDS.get(norm),None

def available_role(health,expected_pid,*,planning=False):
    if not isinstance(health,dict) or health.get('pid')!=expected_pid or not expected_pid:return None
    models=health.get('models',{})
    # Prefer JANUS when Granite is building; do not use Sentinel or Memory
    # as a generic chat worker. Keep priority and admission in the broker.
    for name in (('implementation','janus') if planning else ('janus','implementation')):
        row=models.get(name,{})
        if row.get('resident') is True and not row.get('busy') and not row.get('generating'):
            return name
    return None
