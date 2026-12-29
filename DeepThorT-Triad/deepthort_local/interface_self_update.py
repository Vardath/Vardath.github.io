"""Owner-initiated UI self-development with a separate ordinary project.

Only named presentation modules are eligible for publication. Python source is
still executable and must be reviewed by the owner; compilation is NOT a sandbox
or proof of runtime correctness. No generated source is imported here.
"""
import ast
import difflib
import hashlib
import json
import os
from pathlib import Path
import time
import uuid
from .source_security import linked
from .self_installation import atomic_bytes

FILES=('deepthort_local/interface_style.py','deepthort_local/lattice_ui.py',
       'deepthort_local/interface_preferences.py','deepthort_local/text_context_menu.py',
       'deepthort_local/ui_help.py','USER_GUIDE.html')
MAX_BYTES=512*1024

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def read(root,name):
    root=Path(root)
    path=root/name
    for item in (root,*path.relative_to(root).parents):
        check=item if item.is_absolute() else root/item
        if linked(check):raise ValueError('Linked source folder')
    if linked(path) or not path.is_file() or path.stat().st_size>MAX_BYTES:
        raise ValueError('Missing, linked or oversized UI file: '+name)
    return path.read_bytes()

def folders(root,state):
    root=Path(root).resolve(strict=True);state=Path(state).resolve(strict=True)
    if state!=root/'state' or linked(state):raise ValueError('Expected installed state')
    parent=state/'interface-self-updates'
    if os.path.lexists(parent) and linked(parent):raise ValueError('Linked interface update directory')
    parent.mkdir(exist_ok=True)
    return root,parent

def prepare(root,state,workspace):
    root,parent=folders(root,state)
    workspace=Path(workspace).resolve(strict=True)
    if not workspace.is_dir() or any(workspace.iterdir()):
        raise ValueError('Choose an empty dedicated interface development folder')
    if workspace==root or root in workspace.parents or workspace in root.parents:
        raise ValueError('Use a separate project outside the live application folder')
    ident=uuid.uuid4().hex
    folder=parent/ident;folder.mkdir()
    baseline=folder/'baseline';baseline.mkdir()
    hashes={}
    for name in FILES:
        raw=read(root,name);hashes[name]=sha(raw)
        for dest in (workspace,baseline):
            path=dest/name;path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as f:f.write(raw)
    (workspace/'SELF_UPDATE_SCOPE.md').write_text(
        '# DeepThorTriad interface development\n\n'
        'This is a disposable staging project, not the running application. '
        'Use normal plan approval and implementation. Start with deepthort_local/interface_style.py '
        'for colours. The presentation modules can be revised, but preserve their public interfaces, '
        'commands, permissions, clipboard behaviour, and existing application callbacks. '
        'Do not write outside this project or run the staged application. '
        'Only the original six UI/documentation files are eligible for installation. '
        'Use Updates > Review self-update to inspect changes, approve installation and restart.\n',
        encoding='utf-8')
    manifest={'workspace':str(workspace),'id':ident,'baseline':hashes,'created':time.time()}
    (folder/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    return workspace

def current(root,state,workspace=None):
    root,parent=folders(root,state)
    rows=[]
    for folder in parent.iterdir():
        if linked(folder) or not folder.is_dir() or len(folder.name)!=32:continue
        try:
            manifest=json.loads(read(folder,'manifest.json'))
            if manifest['id']!=folder.name or set(manifest['baseline'])!=set(FILES):continue
            if workspace is not None and Path(manifest['workspace']).resolve()!=Path(workspace).resolve():continue
            rows.append((manifest['created'],folder,manifest))
        except (OSError,ValueError,TypeError,KeyError):continue
    return max(rows,key=lambda x:x[0])[1:] if rows else None

def review(root,state,workspace=None):
    root,_=folders(root,state)
    found=current(root,state,workspace)
    if not found:raise ValueError('No staged interface project. Choose Run self-update first.')
    folder,manifest=found
    if (folder/'receipt.json').exists():raise ValueError('This staged update already has an installation transaction.')
    changed={};diff=[]
    for name in FILES:
        old=read(folder/'baseline',name)
        if sha(old)!=manifest['baseline'][name] or read(root,name)!=old:
            raise ValueError('Live source or retained baseline changed: '+name)
        new=read(Path(manifest['workspace']),name)
        if new==old:continue
        text=new.decode('utf-8')
        if name.endswith('.py'):compile(text,name,'exec')
        diff.extend(difflib.unified_diff(old.decode('utf-8').splitlines(True),
                    text.splitlines(True),fromfile='installed/'+name,tofile='candidate/'+name))
        changed[name]=sha(new)
    if not changed:raise ValueError('No eligible interface changes have been produced yet.')
    plan={'id':manifest['id'],'workspace':manifest['workspace'],'changes':changed,
          'baseline':manifest['baseline']}
    return plan,''.join(diff)

def install(root,state,plan,*,approval=False,idle=lambda:False):
    if approval is not True or not idle():raise PermissionError('Explicit approval and idle app required')
    root,parent=folders(root,state)
    fresh,_=review(root,state,plan['workspace'])
    if fresh!=plan:raise ValueError('Reviewed source changed')
    folder=parent/plan['id'];candidate=folder/'candidate';candidate.mkdir()
    for name,digest in plan['changes'].items():
        raw=read(Path(plan['workspace']),name)
        if sha(raw)!=digest:raise ValueError('Candidate changed')
        path=candidate/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
    receipt=folder/'receipt.json'
    def save(status):
        atomic_bytes(receipt,json.dumps({'plan':plan,'state':status,'restart_required':True,
                      'runtime_verified':False},indent=2).encode(),lambda:None)
    save('applying')
    applied=[]
    try:
        for name,digest in plan['changes'].items():
            raw=read(candidate,name)
            old=read(folder/'baseline',name)
            def recheck():
                if not idle() or read(root,name)!=old or sha(raw)!=digest:
                    raise ValueError('Application or reviewed source changed')
            atomic_bytes(root/name,raw,recheck)
            applied.append(name)
        save('installed')
    except BaseException:
        failures=[]
        for name in reversed(applied):
            try:
                if sha(read(root,name))!=plan['changes'][name]:raise ValueError('Live source changed')
                atomic_bytes(root/name,read(folder/'baseline',name),lambda:None)
            except Exception:failures.append(name)
        save('rollback_incomplete' if failures else 'rolled_back')
        raise
    return folder

def rollback_review(root,state):
    root,_=folders(root,state)
    found=current(root,state)
    if not found:raise ValueError('No interface update to roll back')
    folder,manifest=found
    receipt=json.loads(read(folder,'receipt.json'))
    plan=receipt['plan']
    if receipt['state']!='installed' or plan['id']!=manifest['id'] or plan['baseline']!=manifest['baseline']:
        raise ValueError('No completed interface update transaction')
    for name,digest in plan['changes'].items():
        if name not in FILES or sha(read(root,name))!=digest or sha(read(folder/'baseline',name))!=plan['baseline'][name]:
            raise ValueError('Live source or backup differs: '+name)
    return plan

def rollback(root,state,plan,*,approval=False,idle=lambda:False):
    if approval is not True or not idle():raise PermissionError('Explicit approval and idle app required')
    root,parent=folders(root,state)
    if rollback_review(root,state)!=plan:raise ValueError('Rollback review changed')
    folder=parent/plan['id'];restored=[]
    try:
        for name,digest in plan['changes'].items():
            def check():
                if not idle() or sha(read(root,name))!=digest:raise ValueError('Live source changed')
            atomic_bytes(root/name,read(folder/'baseline',name),check)
            restored.append(name)
    except BaseException:
        for name in reversed(restored):
            if sha(read(root,name))==plan['baseline'][name]:
                atomic_bytes(root/name,read(folder/'candidate',name),lambda:None)
        raise
    atomic_bytes(folder/'receipt.json',json.dumps({'plan':plan,'state':'rolled_back','restart_required':True,
                 'runtime_verified':False},indent=2).encode(),lambda:None)
