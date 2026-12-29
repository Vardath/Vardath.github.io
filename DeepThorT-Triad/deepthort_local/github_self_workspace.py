"""Owner-initiated full repository source workspace and reviewed update archive.

GitHub access is public, explicitly requested, and read-only. No model source
is executed, published or installed here. The live app, model data and state
are never copied into the development workspace.
"""
from concurrent.futures import ThreadPoolExecutor
import difflib
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import time
import uuid
from urllib.parse import quote
from urllib.request import Request, urlopen
import zipfile
from .workspace import safe_target, materialization_budget
from .self_installation import atomic_bytes

REPO='Vardath/Vardath.github.io'
SUBTREE='DeepThorT-Triad'
API='https://api.github.com/repos/'+REPO
DENIED={'state','models','runtime','backups','__pycache__','node_modules',
        'venv','.venv','.git','site-packages','dist','build','cache',
        'projects','_update_backups','_baseline_audit','verification-pycache'}
SECRETS={'credentials.py','secrets.py','local_settings.py','settings_local.py',
         'passwords.py','.env'}
MARKER='SELF_UPDATE_SCOPE.md'
SOURCE_ORIGIN='Cobble-source-origin.json'
ORIGIN_SCHEMA='cobble-installed-source-origin-v1'
SCHEMA='deepthortriad-reviewed-source-update-v1'

def sha(raw):return hashlib.sha256(raw).hexdigest()
def git_blob(raw):return hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def linked(path):
    try:
        s=Path(path).lstat()
        return Path(path).is_symlink() or bool(getattr(s,'st_file_attributes',0)&0x400)
    except FileNotFoundError:return False

def name_ok(name):
    if not isinstance(name,str) or '\\' in name or '\0' in name:raise ValueError('Invalid source path')
    path=PurePosixPath(name)
    if path.is_absolute() or not path.parts or '/'.join(path.parts)!=name:
        raise ValueError('Noncanonical source path')
    for part in path.parts:
        if (part in ('.','..') or part.casefold() in DENIED|SECRETS or
                part.endswith((' ','.')) or re.search(r'[<>:"|?*\x00-\x1f]',part) or
                part.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}):
            raise ValueError('Protected or invalid source path: '+name)
    return name

def _root(root,state):
    root=Path(root).resolve(strict=True);state=Path(state).resolve(strict=True)
    if state!=root/'state' or linked(state):raise ValueError('Expected application state')
    folder=state/'github-self-workspaces'
    if linked(folder):raise ValueError('Linked self-development folder')
    folder.mkdir(exist_ok=True)
    return root,folder

def _target(root,name):
    name_ok(name);path=safe_target(root,name)
    for item in (path,*path.parents):
        if linked(item):raise ValueError('Linked source path: '+name)
        if item==root:break
    return path

def _fetch(url):
    request=Request(url,headers={'User-Agent':'DeepThorTriad-owner-source-review','Accept':'application/vnd.github+json'})
    with urlopen(request,timeout=90) as response:return response.read()

def _api(suffix):return json.loads(_fetch(API+suffix))

def _tree_digest(entries):
    # Git tree order compares directory names as if they ended in a slash.
    rows=[]
    for name,mode,digest,typ in entries:
        key=name.encode('utf-8')+(b'/' if typ=='tree' else b'')
        rows.append((key,mode.lstrip('0').encode()+b' '+name.encode('utf-8')+b'\0'+bytes.fromhex(digest)))
    raw=b''.join(x[1] for x in sorted(rows))
    return hashlib.sha1(b'tree '+str(len(raw)).encode()+b'\0'+raw).hexdigest()

def source_tree(revision=None):
    commit=revision if revision is not None else _api('/git/ref/heads/main')['object']['sha']
    if not re.fullmatch(r'[0-9a-f]{40}',commit):raise ValueError('Invalid GitHub revision')
    pinned=_api('/git/commits/'+commit)
    if pinned.get('sha')!=commit:raise ValueError('GitHub commit identity changed')
    root=pinned['tree']['sha']
    entries=_api('/git/trees/'+root)
    if entries.get('truncated') or entries.get('sha')!=root:raise ValueError('Incomplete GitHub root tree')
    sub=[x['sha'] for x in entries['tree'] if x['path']==SUBTREE and x['type']=='tree']
    if len(sub)!=1:raise ValueError('Application source tree unavailable')
    result=_api('/git/trees/'+sub[0]+'?recursive=1')
    if result.get('truncated') or result.get('sha')!=sub[0]:raise ValueError('Incomplete application source tree')
    groups={'':[]};files={};seen=set()
    for row in result['tree']:
        path=name_ok(row['path']);typ=row['type'];mode=row['mode'];digest=row['sha']
        if path.casefold() in seen or not re.fullmatch(r'[0-9a-f]{40}',digest):
            raise ValueError('Duplicate or invalid GitHub source identity')
        seen.add(path.casefold())
        parent,_,leaf=path.rpartition('/')
        if typ=='tree' and mode=='040000':groups.setdefault(path,[])
        elif typ=='blob' and mode in ('100644','100755') and type(row.get('size')) is int and row['size']>=0:
            files[path]={'git_sha':digest,'size':row['size']}
        else:raise ValueError('Unexpected linked/submodule source: '+path)
        groups.setdefault(parent,[]).append((leaf,mode,digest,typ))
    for row in result['tree']:
        if row['type']=='tree' and _tree_digest(groups[row['path']])!=row['sha']:
            raise ValueError('GitHub directory verification failed: '+row['path'])
    if _tree_digest(groups[''])!=sub[0] or 'desktop_app.py' not in files:
        raise ValueError('GitHub application tree verification failed')
    return commit,sub[0],files

def source_origin_bytes(meta,seen):
    """Origin of the packaged source, not the launcher, secrets or runtime."""
    if set(seen)!=set(meta['files']) or any(not re.fullmatch(r'[0-9a-f]{64}',d) for d in seen.values()):
        raise ValueError('Incomplete packaged source identity')
    if not all(isinstance(meta.get(k),str) and re.fullmatch(r'[0-9a-f]{40}',meta[k]) for k in ('commit','tree')):
        raise ValueError('Missing verified checkout revision')
    body={'schema':ORIGIN_SCHEMA,'repository':REPO,'source_commit':meta['commit'],
          'source_tree':meta['tree'],'exact_public_source':seen==meta['files'],'files':dict(seen)}
    return json.dumps(body,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('utf-8')


def verify_installed_source_origin(root,*,expected_commit=None,expected_tree=None):
    """Read locally packaged provenance and rehash all original source files.

    A changed installation or modified-source package is never silently
    rebuilt from an older public branch. No model/runtime/state is read.
    """
    root=Path(root).resolve(strict=True);marker=_target(root,SOURCE_ORIGIN)
    if not marker.exists():
        if expected_commit is not None:raise ValueError('Installed source origin receipt missing')
        return None
    if not marker.is_file() or marker.stat().st_size>2*1024*1024:raise ValueError('Invalid installed source receipt')
    body=json.loads(marker.read_text('utf-8'))
    if (not isinstance(body,dict) or set(body)!={'schema','repository','source_commit','source_tree','exact_public_source','files'}
        or body['schema']!=ORIGIN_SCHEMA or body['repository']!=REPO or body['exact_public_source'] is not True
        or not all(isinstance(body[k],str) and re.fullmatch(r'[0-9a-f]{40}',body[k]) for k in ('source_commit','source_tree'))):
        raise ValueError('Installed source is not an exact public checkout. Use the original registered source workspace.')
    if (expected_commit is not None and body['source_commit']!=expected_commit) or (expected_tree is not None and body['source_tree']!=expected_tree):
        raise ValueError('Installed source revision does not match the expected build')
    files=body['files']
    if (not isinstance(files,dict) or not 1<=len(files)<=5000 or 'desktop_app.py' not in files or
        len({n.casefold() for n in files})!=len(files) or any(n.casefold()==SOURCE_ORIGIN.casefold() for n in files)):
        raise ValueError('Invalid installed source inventory')
    for name,digest in files.items():
        name_ok(name)
        if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest):raise ValueError('Invalid installed source digest')
        path=_target(root,name)
        if not path.is_file() or path.stat().st_size>64*1024*1024 or sha(path.read_bytes())!=digest:
            raise ValueError('Installed source changed since packaging: '+name+'. Use the original registered source workspace.')
    return body


def prepare(root,state,workspace,*,stage=lambda text:None,cancelled=lambda:False,replace_existing=False):
    from .separate_rebuild import replacement_staging_path
    root,parent=_root(root,state)
    workspace=Path(workspace)
    if linked(workspace):raise ValueError('Choose an unlinked dedicated source workspace')
    workspace=workspace.resolve(strict=True)
    if not workspace.is_dir() or linked(workspace):
        raise ValueError('Choose an empty dedicated source workspace')
    if workspace==root or root in workspace.parents or workspace in root.parents:
        raise ValueError('Use a separate folder outside the running application')
    occupied=any(workspace.iterdir())
    if occupied and (replace_existing is not True or workspace.parent!=root.parent):
        raise ValueError('Choose an empty dedicated source workspace')
    original=workspace.lstat()
    origin=verify_installed_source_origin(root)
    if origin:
        stage('Resolving the exact installed Cobble source revision')
        commit,tree,files=source_tree(origin['source_commit'])
        if commit!=origin['source_commit'] or tree!=origin['source_tree'] or set(files)!=set(origin['files']):
            raise ValueError('Installed source receipt differs from its public GitHub revision')
    else:
        stage('No installed source receipt; resolving the current public GitHub main revision')
        commit,tree,files=source_tree()
    total=sum(x['size'] for x in files.values())
    if shutil.disk_usage(workspace).free<total:raise OSError('Insufficient free space for complete source checkout')
    ident=uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix='.triad-source-',dir=workspace.parent) as temporary:
        scratch=Path(temporary)/'source';scratch.mkdir()
        def fetch_one(item):
            name,meta=item
            name_ok(name)
            if cancelled():raise ValueError('Source download cancelled')
            raw=None
            # The installed copy is only a cache. Never read a path that
            # fails containment; use the verified revision's blob instead.
            # Windows aliases or an existing reparse point in the installed
            # tree must not prevent building a clean, separate checkout.
            try:
                local=_target(root,name)
                if local.is_file() and local.stat().st_size==meta['size']:
                    content=local.read_bytes()
                    if git_blob(content)==meta['git_sha']:raw=content
            except (OSError,ValueError):
                pass
            if raw is None:
                url='https://raw.githubusercontent.com/'+REPO+'/'+commit+'/'+SUBTREE+'/'+quote(name,safe='/')
                raw=_fetch(url)
            if len(raw)!=meta['size'] or git_blob(raw)!=meta['git_sha']:
                raise ValueError('Source blob verification failed: '+name)
            if origin and sha(raw)!=origin['files'][name]:
                raise ValueError('Installed source does not match the verified public revision: '+name)
            return name,raw
        baseline={}
        entries=list(files.items())
        with ThreadPoolExecutor(max_workers=8) as pool:
            # Keep downloads parallel but serialize filesystem changes. A
            # resolver must not inspect a directory while another worker is
            # creating that same parent. Bound buffered blobs to one batch.
            for start in range(0,len(entries),16):
                for name,raw in pool.map(fetch_one,entries[start:start+16]):
                    if cancelled():raise ValueError('Source download cancelled')
                    try:
                        dest=_target(scratch,name)
                        dest.parent.mkdir(parents=True,exist_ok=True)
                        dest=_target(scratch,name)
                        with dest.open('xb') as stream:stream.write(raw)
                    except (OSError,ValueError) as error:
                        raise ValueError(f'Cannot stage verified source {name}: {error}') from error
                    baseline[name]=sha(raw)
                    i=len(baseline)
                    if i%50==0 or i==len(files):stage(f'GitHub source verified: {i}/{len(files)} files')
        if cancelled():raise ValueError('Source download cancelled')
        if origin and verify_installed_source_origin(root)!=origin:raise ValueError('Installed source changed during checkout')
        (scratch/MARKER).write_text(
            '# DeepThorTriad source development workspace\n\n'
            'Pinned GitHub revision: '+commit+'\n'
            'Checkout identity: '+ident+'\n\n'
            'Use the normal project chat, planning, approved jobs and file review to develop this source. '
            'The entire application source is available. Preserve existing behavior unless the owner explicitly requests a change. '
            'Prefer explicit function/method names in large-file edit goals. Do not write into the running installation. '
            'Export the reviewed source update through Updates > Export source update ZIP. '
            'This marker is not shipped. Source changes are not automatically executed or published.\n',encoding='utf-8')
        if (linked(workspace) or workspace.resolve(strict=True)!=workspace or
                not os.path.samestat(original,workspace.lstat()) or
                (not occupied and any(workspace.iterdir()))):
            raise ValueError('Selected directory changed during download')
        folder=parent/ident;folder.mkdir()
        manifest={'id':ident,'workspace':str(workspace),'commit':commit,'tree':tree,'files':baseline,'created':time.time()}
        record=folder/'manifest.json'
        removed_empty=False
        backup=None
        moved=False
        try:
            if occupied:
                # Keep the entire previous directory intact without traversing it.
                holding=replacement_staging_path(workspace)
                holding.mkdir() # Never reuse or clean up somebody else's directory.
                backup=holding
                manifest['replacement_cleanup_pending']=str(backup/'previous')
            record.write_text(json.dumps(manifest,sort_keys=True),encoding='utf-8')
            if cancelled():raise ValueError('Source download cancelled')
            if occupied:
                previous=backup/'previous'
                os.rename(workspace,previous)
                moved=True
                if linked(previous) or not os.path.samestat(original,previous.lstat()):
                    raise ValueError('Selected directory changed before replacement')
            else:
                workspace.rmdir()
                removed_empty=True
            if workspace.exists() or linked(workspace):
                raise ValueError('Destination was recreated during checkout')
            os.replace(scratch,workspace)
        except BaseException:
            record.unlink(missing_ok=True)
            folder.rmdir()
            if moved:
                if workspace.exists() or linked(workspace):
                    raise OSError(f'Could not restore the old destination without overwriting newer files. Previous copy: {previous}')
                try:os.rename(previous,workspace)
                except OSError as error:raise OSError(f'Could not restore the old destination. Previous copy: {previous}') from error
            if backup is not None:backup.rmdir()
            if removed_empty:workspace.mkdir(exist_ok=True)
            raise
        if moved:
            # Explicit owner permission covers this exact moved directory, not
            # the new worktree or any files reached by following links. Python's
            # rmtree does not descend into Windows directory junctions.
            try:
                if linked(backup) or linked(previous) or not os.path.samestat(original,previous.lstat()):
                    raise OSError('Old copy changed before cleanup')
                shutil.rmtree(previous)
                backup.rmdir()
            except OSError as error:
                # Checkout succeeded. Report incomplete cleanup separately,
                # including the reserved path, rather than losing the job.
                stage('Could not finish deleting the old copy at '+str(backup)+': '+str(error))
            else:
                manifest.pop('replacement_cleanup_pending')
                try:atomic_bytes(record,json.dumps(manifest,sort_keys=True).encode(),lambda:None)
                except OSError:
                    # The durable record can still reconstruct the correct
                    # state by checking whether the staging directory exists.
                    pass
    return manifest

def prepare_direct(root,state,source,destination_path,*,stage=lambda text:None,cancelled=lambda:False,replace_existing=False):
    """Use the exact chat destination; never choose a different project path."""
    from .separate_rebuild import destination,replacement_staging_path
    chosen=destination(root,source,destination_path,linked=linked,allow_occupied=True)
    chosen=chosen.resolve()
    if cancelled():raise ValueError('Source download cancelled')
    holding=replacement_staging_path(chosen)
    if holding.exists() or linked(holding):
        meta=lookup(root,state,chosen,optional=True) if chosen.is_dir() else None
        if meta and meta.get('replacement_cleanup_pending')==str(holding/'previous'):
            try:
                marker=_target(chosen,MARKER)
                with marker.open(encoding='utf-8') as stream:header=stream.read(512)
                if '\nCheckout identity: '+meta['id']+'\n' in header:return meta
            except (OSError,ValueError):pass
        raise ValueError(f'A prior replacement did not finish. Check {holding} before retrying. Nothing was deleted.')
    created=False
    try:
        chosen.mkdir()
        created=True
    except FileExistsError:
        pass
    chosen=destination(root,source,chosen,linked=linked,allow_occupied=True).resolve(strict=True)
    if any(chosen.iterdir()):
        meta=lookup(root,state,chosen,optional=True)
        if meta is not None:return meta
        if replace_existing is not True:
            raise ValueError(f'{chosen} already contains an unregistered copy. '
                             'Tell Cobble explicitly whether it may replace that copy. No subfolder was created.')
    try:
        stage('Preparing verified source in '+str(chosen))
        return prepare(root,state,chosen,stage=stage,cancelled=cancelled,replace_existing=replace_existing)
    except BaseException:
        if created and not linked(chosen):
            try:chosen.rmdir() # Only our new reservation; never remove existing files.
            except OSError:pass
        raise


def lookup(root,state,workspace,*,optional=False):
    _,parent=_root(root,state)
    wanted=str(Path(workspace).resolve(strict=True))
    for folder in sorted(parent.iterdir(),reverse=True):
        path=folder/'manifest.json'
        if linked(folder) or linked(path) or not path.is_file():continue
        try:
            row=json.loads(path.read_text('utf-8'))
            if row['id']==folder.name and row['workspace']==wanted:
                if not re.fullmatch(r'[0-9a-f]{40}',row['commit']):raise ValueError('Invalid pinned revision')
                pending=row.get('replacement_cleanup_pending')
                if pending and not Path(pending).parent.exists():
                    row.pop('replacement_cleanup_pending')
                for name,digest in row['files'].items():
                    name_ok(name)
                    if not re.fullmatch(r'[0-9a-f]{64}',digest):raise ValueError('Invalid baseline hash')
                return row
        except (OSError,TypeError,KeyError,ValueError):continue
    if optional:return None
    raise ValueError('Select a source workspace created by Run self-update')

def _hash_file(path):
    h=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def inventory(workspace,baseline):
    workspace=Path(workspace).resolve(strict=True);found={}
    for directory,dirs,names in os.walk(workspace,followlinks=False):
        base=Path(directory)
        dirs[:]=sorted(d for d in dirs if d.casefold() not in DENIED and not d.startswith('.') and not linked(base/d))
        for leaf in sorted(names):
            path=base/leaf;name=path.relative_to(workspace).as_posix()
            if name==MARKER or linked(path) or not path.is_file():continue
            if name not in baseline and (leaf.startswith('.') or leaf.casefold() in SECRETS or leaf.lower().endswith(('.pem','.key','.pfx','.sqlite','.sqlite3','.db','.log','.tmp','.pyc'))):continue
            try:name_ok(name)
            except ValueError:
                if name in baseline:raise
                continue
            found[name]=_hash_file(path)
    return found

def review(root,state,workspace):
    meta=lookup(root,state,workspace);current=inventory(workspace,meta['files'])
    all_names=set(current)|set(meta['files'])
    changes={name:{'before':meta['files'].get(name),'after':current.get(name)}
             for name in sorted(all_names) if current.get(name)!=meta['files'].get(name)}
    if not changes:raise ValueError('No source changes to export yet')
    return {'schema':SCHEMA,'repository':REPO,'commit':meta['commit'],'tree':meta['tree'],
            'changes':changes,'workspace':meta['workspace'],'id':meta['id']}

def export(root,state,plan,destination):
    fresh=review(root,state,plan['workspace'])
    if fresh!=plan:raise ValueError('Workspace changed after export review')
    workspace=Path(plan['workspace']);destination=Path(destination).resolve()
    if workspace==destination or workspace in destination.parents:
        raise ValueError('Save the update outside the development workspace')
    if destination.suffix.lower()!='.zip':raise ValueError('Choose a ZIP destination')
    if destination.exists():raise ValueError('Choose a new filename for this reviewed update')
    if not destination.parent.is_dir():raise ValueError('Update destination does not exist')
    manifest={k:v for k,v in plan.items() if k not in ('workspace','id')}
    fd,tmp=tempfile.mkstemp(prefix='.triad-export-',suffix='.zip',dir=destination.parent);os.close(fd)
    try:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,allowZip64=True) as archive:
            archive.writestr('UPDATE_MANIFEST.json',json.dumps(manifest,sort_keys=True,indent=2))
            archive.writestr('README.txt','DeepThorTriad source update candidate. Not runtime-verified. Use Updates > Install source update ZIP in DeepThorTriad. Exact baseline hashes must match. The app retains backups and requires owner approval. Do not install untrusted generated code.\n')
            for name,row in plan['changes'].items():
                if row['after'] is None:continue
                path=_target(workspace,name);h=hashlib.sha256()
                with path.open('rb') as stream,archive.open('source/'+name,'w',force_zip64=True) as out:
                    for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk);out.write(chunk)
                if h.hexdigest()!=row['after']:raise ValueError('Source changed while exporting: '+name)
        if review(root,state,workspace)!=plan:raise ValueError('Workspace changed during export')
        if os.name=='nt':os.rename(tmp,destination) # Windows refuses overwrite
        else:os.link(tmp,destination)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return destination

def package_plan(root,archive_path):
    root=Path(root).resolve(strict=True);archive_path=Path(archive_path).resolve(strict=True)
    if linked(archive_path) or not archive_path.is_file():raise ValueError('Invalid update archive')
    with zipfile.ZipFile(archive_path) as archive:
        members=archive.namelist()
        if len(set(x.casefold() for x in members))!=len(members):raise ValueError('Duplicate archive entries')
        manifest=json.loads(archive.read('UPDATE_MANIFEST.json'))
        if (set(manifest)!={'schema','repository','commit','tree','changes'} or manifest['schema']!=SCHEMA or
                manifest['repository']!=REPO or not re.fullmatch(r'[0-9a-f]{40}',manifest['commit']) or
                not re.fullmatch(r'[0-9a-f]{40}',manifest['tree']) or not isinstance(manifest['changes'],dict) or not manifest['changes']):
            raise ValueError('Invalid source-update manifest')
        expected={'UPDATE_MANIFEST.json','README.txt'}
        diffs=[]
        for name,row in manifest['changes'].items():
            name_ok(name)
            if not isinstance(row,dict) or set(row)!={'before','after'} or row['before']==row['after']:
                raise ValueError('Invalid change identity')
            if any(x is not None and not re.fullmatch(r'[0-9a-f]{64}',x) for x in row.values()):
                raise ValueError('Invalid change hash')
            target=_target(root,name)
            actual=_hash_file(target) if target.is_file() else None
            if actual!=row['before'] or (target.exists() and not target.is_file()):
                raise ValueError('Installed source does not match this update baseline: '+name)
            diffs.append('\n'+name+'\nBefore SHA-256: '+str(row['before'])+'\nAfter SHA-256: '+str(row['after'])+'\n')
            if row['after'] is not None:
                member='source/'+name;expected.add(member)
                info=archive.getinfo(member)
                if info.file_size>materialization_budget():
                    raise ValueError('Source file requires streamed installation: '+name)
                new=archive.read(member)
                if sha(new)!=row['after']:raise ValueError('Package content mismatch: '+name)
                if name.endswith('.py'):compile(new,name,'exec')
            else:new=b''
            if target.is_file() and target.stat().st_size>materialization_budget():
                raise ValueError('Source file requires streamed review: '+name)
            old=target.read_bytes() if target.is_file() else b''
            try:
                before=old.decode('utf-8');after=new.decode('utf-8')
                if '\0' in before or '\0' in after:raise UnicodeError()
                diffs.extend(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                    fromfile='installed/'+name,tofile='candidate/'+name))
            except UnicodeError:diffs.append('Binary change: '+name+' '+str(row)+'\n')
        if set(members)!=expected:raise ValueError('Unexpected update archive member')
    return {'package':str(archive_path),'package_sha256':_hash_file(archive_path),'manifest':manifest},''.join(diffs)

def install(root,state,plan,*,approval=False,idle=lambda:False):
    if approval is not True or not idle():raise PermissionError('Owner approval and idle application required')
    root,parent=_root(root,state)
    fresh,_=package_plan(root,plan['package'])
    if fresh!=plan:raise ValueError('Reviewed package changed')
    folder=parent/('install-'+uuid.uuid4().hex);folder.mkdir()
    backup=folder/'baseline';backup.mkdir()
    candidate=folder/'candidate';candidate.mkdir()
    changes=plan['manifest']['changes'];applied=[]
    with zipfile.ZipFile(plan['package']) as archive:
        for name,row in changes.items():
            dest=_target(root,name)
            if row['before'] is not None:
                path=backup/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(dest,path)
                if _hash_file(path)!=row['before']:raise ValueError('Baseline backup changed')
            if row['after'] is not None:
                path=candidate/name;path.parent.mkdir(parents=True,exist_ok=True)
                with archive.open('source/'+name) as src,path.open('xb') as out:shutil.copyfileobj(src,out)
                if _hash_file(path)!=row['after']:raise ValueError('Candidate changed')
    receipt=folder/'receipt.json'
    def save(status):
        atomic_bytes(receipt,json.dumps({'plan':plan,'state':status,'restart_required':True,'runtime_verified':False},sort_keys=True).encode(),lambda:None)
    save('applying')
    try:
        for name,row in changes.items():
            dest=_target(root,name)
            def check():
                if not idle() or (_hash_file(dest) if dest.is_file() else None)!=row['before']:
                    raise ValueError('Installed source changed: '+name)
            check()
            if row['after'] is None:dest.unlink()
            else:
                dest.parent.mkdir(parents=True,exist_ok=True)
                atomic_bytes(dest,(candidate/name).read_bytes(),check)
            applied.append(name)
        save('installed')
    except BaseException:
        failures=[]
        for name in reversed(applied):
            row=changes[name];dest=_target(root,name)
            try:
                actual=_hash_file(dest) if dest.is_file() else None
                if actual!=row['after']:raise ValueError('Installed source changed')
                if row['before'] is None:dest.unlink()
                else:atomic_bytes(dest,(backup/name).read_bytes(),lambda:None)
            except Exception:failures.append(name)
        save('rollback_incomplete' if failures else 'rolled_back')
        raise
    return folder
