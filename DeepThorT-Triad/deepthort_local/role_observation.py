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
