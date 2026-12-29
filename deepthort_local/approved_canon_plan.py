"""File-backed approval for large, read-only canon writing operations.

Long source sets cannot fit the existing Windows argv or ten direct process
guards. Keep the strict process guard limit: bind the exact reviewed plan file
and trusted worker code, then the worker independently revalidates all original
source guards before creating any output. No arbitrary module or command.
"""
from __future__ import annotations
import argparse,hashlib,json,os,sys,uuid
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local.action_guards import snapshot_file
from deepthort_local.source_security import linked
from deepthort_local.typed_project_tool import read_bound
from deepthort_local.structured_source import strict_json

SCHEMA='cobble-approved-canon-plan-v1'
MODULES=frozenset(('canon_series_assemble','canon_saga_audit','canon_chapter_rebase'))
MAX_BYTES=8*1024*1024
APP_ROOT=Path(__file__).resolve().parents[1]

def approval_folder(app_root,state,*,create=False):
    root=Path(app_root).resolve(strict=True);state=Path(state)
    if linked(state) or state.resolve(strict=True)!=root/'state':raise ValueError('Expected private installed application state')
    dest=state/'approved-canon-plans'
    if (dest.exists() or dest.is_symlink()) and linked(dest):raise ValueError('Linked approval folder is not allowed')
    if create:dest.mkdir(mode=0o700,exist_ok=True)
    if not dest.is_dir() or dest.resolve(strict=True)!=root/'state'/'approved-canon-plans':
        raise ValueError('Invalid approval folder')
    return dest

def seal_action(app_root,state,project,module,plan,exclusion_path):
    """Call only AFTER an explicit review accepted by the owner."""
    if module not in MODULES or not isinstance(plan,dict):raise ValueError('Unapproved large-plan operation')
    project=Path(project).resolve(strict=True)
    if plan.get('root')!=str(project):raise ValueError('Approved project scope changed')
    folder=approval_folder(app_root,state,create=True);root=Path(app_root).resolve(strict=True)
    runner=root/'deepthort_local'/'approved_canon_plan.py'
    tool=root/'deepthort_local'/(module+'.py')
    if any(linked(p) for p in (runner,tool)):raise ValueError('Linked trusted worker code')
    # Plan has already been validated at review; the restricted runner repeats
    # the exact same per-source validation before any read-only audit/output.
    raw=json.dumps({'schema':SCHEMA,'module':module,'project':str(project),'plan':plan},
                   ensure_ascii=True,sort_keys=True,separators=(',',':')).encode('utf8')
    if len(raw)>MAX_BYTES:raise ValueError('Reviewed large plan exceeds safe file bound')
    file=folder/(uuid.uuid4().hex+'.json')
    fd=os.open(file,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(raw);stream.flush();os.fsync(stream.fileno())
        digest=hashlib.sha256(raw).hexdigest()
        pin=snapshot_file(file)
        if pin['expected']!=digest:raise ValueError('Reviewed plan changed during staging')
        exclusion=Path(exclusion_path)
        output=project/plan['output']
        guards=[snapshot_file(runner),snapshot_file(tool),pin,snapshot_file(output,kind='absent'),
                snapshot_file(exclusion,kind='sha256' if exclusion.exists() else 'absent')]
        argv=[sys.executable,'-I','-B',str(runner),'--root',str(project),'--approval',str(file),'--sha256',digest]
        return argv,guards,file
    except BaseException:
        file.unlink(missing_ok=True);raise

def dispatch(project,approval,fingerprint,*,app_root=APP_ROOT):
    import importlib,re
    root=Path(app_root).resolve(strict=True)
    folder=approval_folder(root,root/'state')
    p=Path(approval)
    if linked(p) or p.parent.resolve(strict=True)!=folder or p.resolve(strict=True)!=p or not re.fullmatch(r'[0-9a-f]{32}\.json',p.name):
        raise ValueError('Expected exact private reviewed approval file')
    if not isinstance(fingerprint,str) or not re.fullmatch(r'[0-9a-f]{64}',fingerprint):
        raise ValueError('Invalid approved plan digest')
    raw=read_bound(p,MAX_BYTES)
    if hashlib.sha256(raw).hexdigest()!=fingerprint:raise ValueError('Reviewed approval bytes changed')
    body=strict_json(raw.decode('utf8'))
    project=Path(project).resolve(strict=True)
    if (not isinstance(body,dict) or set(body)!={'schema','module','project','plan'} or body['schema']!=SCHEMA
        or body['module'] not in MODULES or body['project']!=str(project) or not isinstance(body['plan'],dict)
        or body['plan'].get('root')!=str(project)):
        raise ValueError('Invalid approved canon operation scope')
    tool=importlib.import_module('deepthort_local.'+body['module'])
    return tool.execute(project,body['plan'])

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--approval',required=True);p.add_argument('--sha256',required=True);a=p.parse_args()
    try:print(json.dumps(dispatch(a.root,a.approval,a.sha256),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
