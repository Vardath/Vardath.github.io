"""Small read-only reply lane while the primary task lane is occupied."""
import re
from .chat_action_router import normalized

COMMANDS={
    'stop this build':'stop', 'stop the build':'stop', 'cancel this build':'stop',
    'cancel the build':'stop','stop this job':'stop','stop working on this':'stop',
    'status':'status','progress':'status','what are you working on':'status',
    'how is the build going':'status','what is the build status':'status',
    'how goes it':'status','progress report':'status','how is it going':'status',
    'what is the progress':'status','how far along are you':'status',
}
def command(text):
    raw=text.strip()
    match=re.fullmatch(r'(?i)(?:amend|correction|change direction)\s*:\s*(\S[\s\S]*)',raw)
    if match:return 'amend',match[1].strip()
    norm=normalized(raw)
    match=re.fullmatch(r'(stop|cancel|open|show) job ([1-9][0-9]*)',norm)
    if match and len(match[2])<=12:
        return ('open' if match[1] in ('open','show') else 'stop'),int(match[2])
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
