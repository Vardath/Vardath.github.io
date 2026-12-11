"""Local project delivery across independent typed workers, with verified ZIP handoff."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event, Thread
from zipfile import ZIP_DEFLATED, ZipFile

from .artifact_pipeline import native_binary_name
from .formula_build import compile_spec, unique_mapping
from .media_work import audiovisual_plan
from .video import digest, local_file
from .work_receipt import Submitted

REQUEST=re.compile(r'(?i)(?:please )?(?:build|make|create|package) (?:a )?(?:local )?project bundle from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')
FILE_STEM=re.compile(r'[a-z][a-z0-9_-]{0,39}')
INPUT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,100}')
KINDS={'formula':'.json','video':'.json','report':'.csv'}
LIMIT=65536


def read_small(path):
    with path.open('rb') as f:
        data=f.read(LIMIT+1)
    if len(data)>LIMIT:
        raise ValueError('The project manifest exceeds 64 KiB')
    return data


def parse_manifest(raw):
    plan=json.loads(raw,object_pairs_hook=unique_mapping)
    if type(plan) is not dict or set(plan)!={'bundle','tasks'}:
        raise ValueError('A project manifest needs bundle and tasks')
    bundle=plan['bundle']
    if not isinstance(bundle,str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}\.zip',bundle):
        raise ValueError('Choose a simple lowercase ZIP filename')
    if bundle.split('.',1)[0] in {'con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}:
        raise ValueError('The bundle name is reserved on Windows')
    if type(plan['tasks']) is not list or not 1<=len(plan['tasks'])<=12:
        raise ValueError('Declare between one and twelve typed local tasks')
    tasks={}
    for task in plan['tasks']:
        if type(task) is not dict or set(task)!={'id','kind','input','after'}:
            raise ValueError('Each task needs id, kind, input and after')
        key,kind,source,after=(task[k] for k in ('id','kind','input','after'))
        if type(key) is not str or not FILE_STEM.fullmatch(key) or key in tasks:
            raise ValueError('Task IDs must be simple and unique')
        if type(kind) is not str or kind not in KINDS:
            raise ValueError('Supported bundle workers are formula, video, and report')
        if type(source) is not str or not INPUT.fullmatch(source) or not source.lower().endswith(KINDS[kind]):
            raise ValueError('Each checked input must be named inside the selected project')
        if type(after) is not list or any(type(x) is not str or not FILE_STEM.fullmatch(x) for x in after) or len(set(after))!=len(after):
            raise ValueError('Task dependencies must be distinct task IDs')
        tasks[key]=(kind,source,tuple(after))
    initial=set()
    while True:
        next_=initial|{key for key,(_,_,needs) in tasks.items() if set(needs)<=initial}
        if next_==initial:
            break
        initial=next_
    if set(tasks)!=initial:
        raise ValueError('Task dependencies contain a cycle or refer to an unknown job')
    return bundle,tasks


class ProjectBundle:
    def __init__(self,store,project,chat,root,*,formula=None,video=None,report=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.workers={'formula':formula,'video':video,'report':report}
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-project-bundle')

    def enqueue(self,request):
        chosen=REQUEST.fullmatch(request.strip())
        if chosen is None:
            return None
        try:
            path=local_file(self.root,chosen[1],{'.json'})
            raw=read_small(path)
            name,tasks=parse_manifest(raw)
            if (self.root/name).exists() or (self.root/name).is_symlink():
                raise ValueError('A bundle with that name already exists')
            if any(self.workers[kind] is None for kind,_,_ in tasks.values()):
                raise ValueError('A required local worker is not configured')
        except (OSError,ValueError,UnicodeError) as err:
            return f'I did not queue the project bundle: {err}.'
        ident=self.store.register_work(self.project,self.chat,request,1)
        self.pool.submit(self._build,ident,raw,name,tasks)
        return Submitted(f'Job #{ident} will verify a build plan, run its local workers, and package their checked outputs.',ident)

    def _prepare(self,tasks):
        destinations=set()
        specs={}
        for key,(kind,name,after) in tasks.items():
            source=local_file(self.root,name,{KINDS[kind]})
            input_hash=digest(source)
            if kind=='formula':
                file,_,_=compile_spec(read_small(source))
                outputs=(f'{file}/{native_binary_name(file)}',)
                request=f'Build an integer calculator from "{name}".'
            elif kind=='video':
                _,voice,clip,_,_=audiovisual_plan(self.root,name)
                outputs=(voice,clip)
                request=f'Produce a narrated video from "{name}".'
            else:
                outputs=(source.stem+'-report.html',)
                request=f'Build a local web report from "{name}".'
            for relative in outputs:
                dest=self.root/relative
                parts=Path(relative).parts
                if len(parts)>1:
                    # A grouped output's directory is reserved to the worker.
                    relative=parts[0]
                    dest=self.root/relative
                stable=relative.casefold()
                if stable in destinations or dest.exists() or dest.is_symlink():
                    raise ValueError(f'Two tasks would write the same path, or it already exists: {relative}')
                destinations.add(stable)
            specs[key]=kind,source,input_hash,after,outputs,request
        return specs

    def _build(self,parent,raw,bundle,tasks):
        lease=self.store.claim_work(parent)
        if not lease:
            return
        finish=Event()
        def beat():
            while not finish.wait(20):
                if not self.store.heartbeat(parent,lease):
                    return
        pulse=Thread(target=beat,daemon=True)
        pulse.start()
        pending={}
        done={}
        child_ids={}
        saved=0
        try:
            specs=self._prepare(tasks)
            self.store.progress(parent,'running','running',
                f'Checked {len(specs)} typed tasks and their independent outputs; starting ready workers.',0,lease=lease)
            while len(done)<len(specs):
                if not self.store.heartbeat(parent,lease):
                    return
                for key,(kind,source,input_hash,after,outputs,request) in specs.items():
                    if key in child_ids or not set(after)<=done.keys():
                        continue
                    if digest(local_file(self.root,source.name,{KINDS[kind]}))!=input_hash:
                        raise ValueError(f'{key}: input changed after plan review; no child was started')
                    dispatched=self.workers[kind].enqueue(request)
                    if not isinstance(dispatched,Submitted):
                        raise ValueError(f'{key}: {dispatched}')
                    pending[key]=child_ids[key]=dispatched.work_id
                for key,child in tuple(pending.items()):
                    record=self.store.latest_work(self.project,self.chat,child)
                    if record is None or record['state'] in ('failed','cancelled','interrupted'):
                        detail=record['detail'] if record else 'No job record'
                        raise ValueError(f'{key} (job #{child}) did not finish safely: {detail}')
                    if record['state']!='complete':
                        continue
                    files={}
                    for item in specs[key][4]:
                        candidate=(self.root/item).resolve(strict=True)
                        if not candidate.is_relative_to(self.root) or candidate!=(self.root/item) or not candidate.is_file():
                            raise ValueError(f'{key} did not produce the exact expected output: {item}')
                        files[item]=digest(candidate)
                    done[key]=files
                    del pending[key]
                    self.store.progress(parent,'running','running',
                        f'Checked {len(done)}/{len(specs)} worker results. Last: {key}, job #{child}.',0,lease=lease)
                finish.wait(.25)
            with TemporaryDirectory(prefix='.verified-bundle-',dir=self.root) as temporary:
                staged=Path(temporary)/bundle
                rows={'workflow_source_sha256':sha256(raw).hexdigest(),'jobs':child_ids,'files':done}
                with ZipFile(staged,'x',compression=ZIP_DEFLATED,compresslevel=3) as out:
                    out.writestr('verified-output.json',json.dumps(rows,indent=2))
                    for key, outputs in done.items():
                        for item in outputs:
                            out.write(self.root/item,arcname=f'{key}/{item}')
                with ZipFile(staged) as reopened:
                    for key,outputs in done.items():
                        for item,expected in outputs.items():
                            with reopened.open(f'{key}/{item}') as segment:
                                if sha256_stream(segment)!=expected:
                                    raise OSError(f'Packaged output changed after verification: {item}')
                if not self.store.heartbeat(parent,lease):
                    return
                destination=self.root/bundle
                os.link(staged,destination)
                if digest(staged)!=digest(destination):
                    raise OSError('Reopened final bundle does not match its verified archive')
                saved=1
            detail=f'Saved and reopened {bundle} from {len(done)} verified local worker results. Nothing was uploaded.'
            self.store.progress(parent,'running','waiting_verification',detail,saved,lease=lease)
            self.store.progress(parent,'waiting_verification','complete',detail,saved)
        except Exception as error:
            try:
                self.store.progress(parent,'running','failed',str(error)[:320],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            finish.set()
            pulse.join(1)

    def close(self):
        self.pool.shutdown(wait=True)

def sha256_stream(source):
    hash_=sha256()
    while block:=source.read(1024*1024):
        hash_.update(block)
    return hash_.hexdigest()
