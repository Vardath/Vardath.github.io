"""Direct model-role observations, not simulated cognition.

Old database columns and historic snapshots are retained for compatibility.
New observations contain real scheduler state and durable advisory receipts,
with no fabricated faculties, peer exchanges, scores or model calls.
"""
from .interface_outbox import digest

LABELS={'janus':'Planner','sentinel':'Independent reviewer','implementation':'Coding','receptionist':'Receptionist','multimedia':'Gemma','gemma':'Gemma','memory':'Memory','host':'Host (not AI)'}

def snapshot(*,role,observation,focus,decision,goal='',alternatives=(),findings=(),previous=None):
    if role not in ('janus','sentinel'):raise ValueError('Unrecognized observation role')
    previous=previous or {}
    material={'schema':'cobble-direct-role-observation-v1','role':role,'role_label':LABELS[role],
              'observation':observation,'focus':focus,'decision':decision,'goal':goal,
              'alternatives':list(alternatives)[:6],'recursive_deliberation':False,
              'model_calls':0,'execution_authority':False}
    fingerprint=digest(material)
    choice=None
    for candidate in findings:
        if (candidate.get('origin') in ('janus','sentinel','local_model') and
            candidate.get('finding','').strip() and candidate.get('proposal','').strip()):
            choice=dict(candidate=candidate,evidence_sha=digest(candidate))
            break
    return dict(material,fingerprint=fingerprint,changed=previous.get('fingerprint')!=fingerprint,
                advisory=choice)


def inference_activity_text(status):
    """Describe actual admitted attempts, without inventing token progress."""
    if not isinstance(status,dict):return ''
    lines=[]
    rows=status.get('active_generations')
    if isinstance(rows,list):
        for row in rows:
            if not isinstance(row,dict) or row.get('role') not in LABELS:continue
            elapsed,budget=row.get('elapsed_seconds'),row.get('max_tokens')
            if type(elapsed) is not int or elapsed<0 or type(budget) is not int or budget<1:continue
            lines.append(f"{LABELS[row['role']]}: admitted inference {elapsed}s elapsed; output limit {budget} tokens.")
    if not lines and status.get('inference_busy'):
        elapsed,budget=status.get('inference_elapsed_seconds'),status.get('inference_max_tokens')
        if type(elapsed) is int and elapsed>=0 and type(budget) is int and budget>0:
            lines.append(f"Admitted inference {elapsed}s elapsed; output limit {budget} tokens.")
        else:lines.append('Model request is waiting or active; no generation timing observed yet.')
    return '\n'.join(lines)
