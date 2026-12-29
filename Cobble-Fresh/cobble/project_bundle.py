"""Local project delivery across independent typed workers, with verified ZIP handoff."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from threading import Event, RLock, Thread
from time import monotonic
from zipfile import ZIP_DEFLATED, ZipFile

from .artifact_pipeline import native_binary_name
from .formula_build import compile_spec, unique_mapping
from .media_work import audiovisual_plan
from .graphic_card import prepare_card
from .vision_work import visual_spec
from .plan_review import read_commission, required_order, verify_or_revise
from .video import digest, local_file
from .work_receipt import Submitted

REQUEST=re.compile(r'(?i)(?:please )?(?:build|make|create|package) (?:a )?(?:local )?project bundle from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')
NATURAL_START=re.compile(r'(?i)^(?:(?:please|can you|could you) +)?(?:build|make|create|generate|prepare)\b')
# An ordinary cross-worker request must account for each clause. Never silently
# drop another requested action or extract directives from examples in a brief.
NATURAL_INPUT=(r"""(?:[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\.(?:json|csv)|"[A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.(?:json|csv)"|"""
               r"""'[A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.(?:json|csv)')""")
NATURAL_VERB=r"(?:(?:build|make|create|generate|prepare|render) +)?(?:(?:an?|the) +)?(?:local +)?"
NATURAL_KIND=(r"integer calculator|calculator|formula executable|web report|html report|report|html table|"
              r"title card|cover card|landscape|narrated video|video with narration|excel workbook|workbook|spreadsheet")
NATURAL_STEP=NATURAL_VERB+r"(?:"+NATURAL_KIND+r") +from +"+NATURAL_INPUT
NATURAL_BINDING=re.compile(NATURAL_VERB+r"("+NATURAL_KIND+r") +from +("+NATURAL_INPUT+r")",re.I)
NATURAL_BODY=re.compile(r'(?i)'+NATURAL_STEP+r'(?: *(?:, *(?:and +)?| +and +)'+NATURAL_STEP+r'){0,11}'
                        r' *(?:, *(?:then +|and +)?| +(?:and then|then|and) +)')
NATURAL_END=re.compile(r"""(?i)(?:package|zip|bundle|save)(?:\x20(?:it|them|everything|both|the\x20outputs))?
                             \x20as\x20(?:[a-z][a-z0-9_-]{0,39}\.zip|"[a-z][a-z0-9_-]{0,39}\.zip"|'[a-z][a-z0-9_-]{0,39}\.zip')[.!]?""",re.X)
AMEND=re.compile(r"""(?i)(?:use|switch to) (?:the )?(?:revised )?(?:project plan|manifest) ["']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["']?( and replace unpublished work)?[.!]?""")
FILE_STEM=re.compile(r'[a-z][a-z0-9_-]{0,39}')
INPUT=re.compile(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,100}')
KINDS={'formula':'.json','video':'.json','report':'.csv','card':'.json','vision':'.json','workbook':'.json'}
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
            raise ValueError('Supported bundle workers are formula, card, vision, video, report, and workbook')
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
    def __init__(self,store,project,chat,root,*,formula=None,video=None,report=None,card=None,vision=None,planner=None,admission=None,workbook=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.workers={'formula':formula,'video':video,'report':report,'card':card,'vision':vision,'workbook':workbook}
        self.planner,self.admission=planner,admission
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-project-bundle')
        self.queue_lock=RLock()
        self.queue_generation=0

    @staticmethod
    def _plan_input(raw):
        candidate=json.loads(raw,object_pairs_hook=unique_mapping)
        if type(candidate) is dict and 'approved_tasks' in candidate:
            name,tasks,required,draft=read_commission(raw,parse_manifest)
            return name,tasks,(required,draft)
        name,tasks=parse_manifest(raw)
        return name,tasks,None

    def _check_workers(self,tasks,commission):
        needed=required_order(tasks,commission[0]) if commission is not None else tasks
        if any(self.workers[tasks[label][0]] is None for label in needed):
            raise ValueError('A required local worker is not configured')

    def enqueue(self,request):
        chosen=REQUEST.fullmatch(request.strip())
        if chosen is not None:
            return self.enqueue_plan(request,chosen[1])
        try:
            plan=self.prepare_named_commands(request,minimum=2)
        except (OSError,ValueError,UnicodeError,TypeError) as error:
            return f'I did not queue the requested project bundle: {error}.'
        if plan is None:
            return None
        raw,frozen,_=plan
        return self.enqueue_data(request,raw,frozen=frozen)

    def prepare_named_commands(self,request,*,minimum):
        """Validate every operation, without dispatching or writing output files."""
        directive=request.strip()
        if not NATURAL_START.match(directive) or '\n' in directive or len(directive)>4500:
            return None
        from .natural_bundle import FILES, INTENTS, OUTPUT, from_owner_text
        output=OUTPUT.search(directive)
        if output is None:
            return None
        before=directive[:output.start()]
        sources={one or two for one,two in FILES.findall(before)}
        if len(sources)<minimum:
            return None
        body=re.sub(r'(?i)^(?:please |can you |could you )','',before,count=1)
        if NATURAL_BODY.fullmatch(body) is None or NATURAL_END.fullmatch(directive[output.start():]) is None:
            raise ValueError('Name each local deliverable and its input file, then specify the ZIP output. No other actions were started')
        raw,frozen,touched=from_owner_text(self,directive,with_claims=True)
        _,tasks,_=self._plan_input(raw)
        by_file={filename:kind for kind,filename,_ in tasks.values()}
        bindings=NATURAL_BINDING.findall(body)
        if len(bindings)!=len(by_file):
            raise ValueError('Each local input must be assigned to one deliverable')
        for human,name in bindings:
            filename=name.strip("\"'")
            observed=by_file.get(filename)
            if observed is None or not re.search(INTENTS[observed],human,re.I):
                raise ValueError(f'{filename} does not match its requested deliverable')
        return raw,frozen,touched

    def enqueue_plan(self,request,filename,*,brief=None):
        try:
            path=local_file(self.root,filename,{'.json'})
            raw=read_small(path)
        except (OSError,ValueError,UnicodeError) as err:
            return f'I did not queue the project bundle: {err}.'
        return self.enqueue_data(request,raw,brief=brief)

    def enqueue_data(self,request,raw,*,brief=None,frozen=None,brief_lease=None):
        try:
            name,tasks,commission=self._plan_input(raw)
            if (self.root/name).exists() or (self.root/name).is_symlink():
                raise ValueError('A bundle with that name already exists')
            self._check_workers(tasks,commission)
            with self.queue_lock:
                ident=self.store.register_work(self.project,self.chat,request,1,bundle_manifest=raw,commission_link=brief,
                                               frozen_bundle_inputs=frozen,commission_lease=brief_lease)
                held=self.store.bundles_held(self.project,self.chat)
                if not held:
                    self._schedule(ident,raw,name,tasks,commission=commission)
        except (OSError,ValueError,UnicodeError) as err:
            return f'I did not queue the project bundle: {err}.'
        note=f' for brief job #{brief[0]}, section {brief[1]}' if brief else ''
        if held:
            return Submitted(f'Job #{ident} is queued{note}. New bundles are on hold here; no worker was started.',ident)
        return Submitted(f'Job #{ident} will verify a build plan{note}, run its local workers, and package their checked outputs.',ident)

    def move_bundle_first(self,ident):
        with self.queue_lock:
            result=self.store.prioritize_held_bundle(self.project,self.chat,ident)
        if result=='not_held':
            return 'Hold new project bundles before changing their order. Nothing changed.'
        if result=='not_queued':
            return f'Job #{ident} is not a queued bundle in this conversation. Nothing changed.'
        if result=='already_first':
            return f'Job #{ident} is already first. Bundles are still on hold.'
        return f'Job #{ident} is first in the bundle queue. Bundles are still on hold.'

    def hold_admission(self,held):
        with self.queue_lock:
            return self._hold_admission(held)

    def _hold_admission(self,held):
        queued=self.store.set_bundle_hold(self.project,self.chat,held)
        if held:
            # Already-submitted futures must not bypass a later hold and reorder.
            self.queue_generation+=1
            return (f'New project bundles are on hold here. {len(queued)} currently queued. '
                    'Bundles already running will continue.')
        requested=[]
        blocked=[]
        for ident in queued:
            order=self.store.bundle_order(self.project,self.chat,ident)
            if order is None or order['state']!='queued':
                continue
            try:
                name,tasks,commission=self._plan_input(order['manifest'])
                self._check_workers(tasks,commission)
            except (TypeError,ValueError,UnicodeError):
                blocked.append(f'#{ident}')
                continue
            self._schedule(ident,order['manifest'],name,tasks,commission=commission)
            requested.append(f'#{ident}')
        summary='New project bundles can start again.'
        if requested:
            summary+=' Scheduled queued jobs '+', '.join(requested)+'.'
        if blocked:
            summary+=' Could not schedule '+', '.join(blocked)+' with the current local tools.'
        return summary

    def _prepare(self,tasks,completed,registered):
        destinations=set()
        specs={}
        card_orders={key:prepare_card(self.store,self.project,self.chat,self.root,name)
                     for key,(kind,name,_) in tasks.items() if kind=='card' and key not in completed}
        planned_cards={key:tuple(completed[key]) if key in completed else (card_orders[key][0]['file'],)
                       for key,(kind,_,_) in tasks.items() if kind=='card'}
        def prerequisites(after):
            frontier=list(after)
            seen=set()
            while frontier:
                stage=frontier.pop()
                if stage not in seen:
                    seen.add(stage)
                    frontier.extend(tasks[stage][2])
            return seen
        for key,(kind,name,after) in tasks.items():
            source=(self.root/name) if key in completed else local_file(self.root,name,{KINDS[kind]})
            input_hash=None if key in completed else digest(source)
            if key in completed:
                outputs=tuple(completed[key])
                for item,wanted in completed[key].items():
                    candidate=self._exact_output(item)
                    if digest(candidate)!=wanted:
                        raise ValueError(f'{key}: a previously verified output changed')
                request=None
            elif kind=='formula':
                file,_,_=compile_spec(read_small(source))
                outputs=(f'{file}/{native_binary_name(file)}',)
                request=f'Build an integer calculator from "{name}".'
            elif kind=='video':
                media_inputs={filename for k in prerequisites(after) for filename in planned_cards.get(k,())}
                _,voice,clip,_,_=audiovisual_plan(self.root,name,allowed_missing_images=media_inputs,
                                                   enforce_new_outputs=key not in registered)
                outputs=(voice,clip)
                request=f'Produce a narrated video from "{name}".'
            elif kind=='vision':
                media_inputs={filename for k in prerequisites(after) for filename in planned_cards.get(k,())}
                _,_,report=visual_spec(self.root,name,allowed_missing=media_inputs)
                outputs=(report,)
                request=f'Inspect the local image from "{name}".'
            elif kind=='workbook':
                worker=self.workers['workbook']
                if worker is None:
                    raise ValueError('The local workbook worker is not configured')
                request,target,_,input_hash=worker.prepare_bundle(read_small(source))
                outputs=(target,)
            elif kind=='card':
                outputs=planned_cards[key]
                input_hash=card_orders[key][2]
                request=f'Render a title card from "{name}".'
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
                if stable in destinations or (key not in registered and (dest.exists() or dest.is_symlink())):
                    raise ValueError(f'Two tasks would write the same path, or it already exists: {relative}')
                destinations.add(stable)
            specs[key]=kind,source,input_hash,after,outputs,request
        return specs

    def _exact_output(self,item):
        candidate=(self.root/item).resolve(strict=True)
        if not candidate.is_relative_to(self.root) or candidate!=(self.root/item) or not candidate.is_file():
            raise ValueError(f'No exact, scoped output was found: {item}')
        return candidate

    def resume_queued_brief_bundle(self,token,raw):
        """Schedule the original queued child, not another attempt at its section."""
        with self.queue_lock:
            order=self.store.bundle_order(self.project,self.chat,token)
            if order is None or order['state']!='queued' or order['manifest']!=raw:
                return False
            if self.store.bundles_held(self.project,self.chat):
                return True  # Explicit admission hold still controls when work can start.
            name,tasks,commission=self._plan_input(raw)
            self._check_workers(tasks,commission)
            self._schedule(token,raw,name,tasks,commission=commission)
            return True

    def can_continue(self,token):
        row=self.store.bundle_order(self.project,self.chat,token)
        return bool(row and row['state']=='interrupted' and row['saved']==0)

    def continue_job(self,token):
        if not self.can_continue(token):
            return False
        row=self.store.bundle_order(self.project,self.chat,token)
        try:
            name,tasks,commission=self._plan_input(row['manifest'])
            self._check_workers(tasks,commission)
        except (ValueError,TypeError):
            return False
        if not self.store.resolve_interruption(self.project,self.chat,token,proceed=True):
            return False
        self._schedule(token,row['manifest'],name,tasks,commission=commission)
        return True

    def parent_for_child(self,token):
        return self.store.bundle_parent_for_child(self.project,self.chat,token)

    def owns(self,token):
        return self.store.bundle_order(self.project,self.chat,token) is not None

    def amend(self,token,directive):
        match=AMEND.fullmatch(directive.strip())
        if match is None:
            return 'No plan change was made. Name a revised local project plan JSON to compare with the current one.'
        try:
            raw=read_small(local_file(self.root,match[1],{'.json'}))
            name,new_tasks=parse_manifest(raw)
            if any(self.workers[kind] is None for kind,_,_ in new_tasks.values()):
                raise ValueError('A newly requested worker is not configured')
            allow_replace=bool(match[2])
            def review(previous,assigned,repairing):
                old_name,old_tasks=parse_manifest(previous)
                if old_name!=name:
                    raise ValueError('The output bundle cannot change while this project is in progress')
                if (self.root/name).exists() or (self.root/name).is_symlink():
                    raise ValueError('The package already exists and was not changed')
                unchanged={job for job,item in old_tasks.items() if new_tasks.get(job)==item}
                replaced=assigned-unchanged
                if repairing:
                    if new_tasks.keys()!=old_tasks.keys() or set(old_tasks)-unchanged!=replaced:
                        raise ValueError('A failed-job repair may not add, remove, or change other stages')
                    for job in replaced:
                        kind,source,deps=old_tasks[job]
                        new_kind,new_source,new_deps=new_tasks[job]
                        if kind!='report' or new_kind!='report' or new_deps!=deps or new_source.casefold()==source.casefold():
                            raise ValueError(f'Task {job} can only be repaired using a different local CSV')
                        candidate=local_file(self.root,new_source,{'.csv'})
                        output=self.root/(candidate.stem+'-report.html')
                        if output.exists() or output.is_symlink():
                            raise ValueError(f'Task {job} would overwrite an existing report')
                for job in sorted(replaced):
                    if not allow_replace:
                        raise ValueError(f'Task {job} already started and cannot be rewritten')
                    old=old_tasks[job]
                    if old[0]!='report' or (job in new_tasks and new_tasks[job][0]!='report'):
                        raise ValueError(f'Task {job} already started; only unpublished local report jobs can be replaced')
                    target=self.root/(Path(old[1]).stem+'-report.html')
                    if target.exists() or target.is_symlink():
                        raise ValueError(f'Task {job} already published a report, which was kept')
                return unchanged,replaced
            with self.queue_lock:
                changed=self.store.amend_bundle(self.project,self.chat,token,raw,directive,review,allow_failed_repair=allow_replace)
                if changed:
                    self._schedule(token,raw,name,new_tasks,amended=True)
        except (OSError,ValueError,UnicodeError) as error:
            return f'I did not amend job #{token}: {error}.'
        if not changed:
            return f'Job #{token} cannot be amended at its current stage. Nothing changed.'
        if changed=='repaired':
            return (f'Reopened job #{token} with the revised input for its failed report work. '
                    'Existing verified outputs and the original failure were kept.')
        if match[2]:
            return (f'Amended job #{token}. Any changed, unpublished report stage was stopped. '
                    'The original plan and existing verified work were kept.')
        return f'Amended the unstarted stages of job #{token}. Its original plan and existing work were kept.'

    def _schedule(self,parent,raw,bundle,tasks,*,amended=False,commission=None):
        with self.queue_lock:
            self.pool.submit(self._start,self.queue_generation,parent,raw,bundle,tasks,amended,commission)

    def _start(self,generation,parent,raw,bundle,tasks,amended,commission):
        with self.queue_lock:
            if generation!=self.queue_generation:
                return
            order=self.store.bundle_order(self.project,self.chat,parent)
            # A queued plan may have been amended after this future was submitted.
            if order is None or order['manifest']!=raw:
                return
            lease=self.store.claim_work(parent)
        if lease:
            self._build(parent,lease,raw,bundle,tasks,amended,commission)

    def _build(self,parent,lease,raw,bundle,tasks,amended,commission):
        finish=Event()
        def beat():
            while not finish.wait(20):
                if not self.store.heartbeat(parent,lease):
                    return
        pulse=Thread(target=beat,daemon=True)
        pulse.start()
        saved=0
        try:
            if commission is not None:
                required,draft=commission
                def evidence(message):
                    self.store.progress(parent,'running','running',message,0,lease=lease)
                tasks=verify_or_revise(tasks,required,draft,self.planner,progress=evidence,inference_lock=self.admission)
                raw=json.dumps({'bundle':bundle,'tasks':[{'id':key,'kind':item[0],'input':item[1],'after':list(item[2])}
                                                         for key,item in tasks.items()]},sort_keys=True).encode()
                self.store.record_verified_bundle_plan(parent,lease,raw)
            done=self.store.bundle_verified_outputs(self.project,self.chat,parent)
            child_ids=self.store.bundle_children(self.project,self.chat,parent)
            pending={key:value for key,value in child_ids.items() if key not in done}
            self.store.detect_expired(self.project,self.chat)
            specs=self._prepare(tasks,done,child_ids)
            proposed={key:fields[2] for key,fields in specs.items()}
            pinned=self.store.pin_bundle_sources(parent,lease,proposed)
            changed=next((key for key,identity in proposed.items()
                          if key not in done and identity!=pinned.get(key)),None)
            if changed:
                raise ValueError(f'{changed}: input changed after its original review; no new work was started')
            for key,child in pending.items():
                state=self.store.latest_work(self.project,self.chat,child)
                if not amended and state['state'] in ('interrupted','queued'):
                    worker=self.workers[tasks[key][0]]
                    restart=getattr(worker,'start_existing_queued' if state['state']=='queued' else 'continue_job',None)
                    if restart is None or not restart(child):
                        raise ValueError(f'{key} stopped before verification and cannot safely resume yet; no replacement created')
            self.store.progress(parent,'running','running',
                f'Checked {len(specs)} typed tasks and their independent outputs; starting ready workers.',0,lease=lease)
            next_lease_check=monotonic()+1
            failed={}
            blocked={}
            while len(done)+len(failed)+len(blocked)<len(specs):
                if not self.store.heartbeat(parent,lease):
                    return
                if pending and monotonic()>=next_lease_check:
                    self.store.detect_expired(self.project,self.chat)
                    next_lease_check=monotonic()+1
                for key,(kind,source,input_hash,after,outputs,request) in specs.items():
                    if key in child_ids or key in failed or key in blocked:
                        continue
                    unavailable=next((dep for dep in after if dep in failed or dep in blocked),None)
                    if unavailable is not None:
                        blocked[key]=unavailable
                        continue
                    if not set(after)<=done.keys():
                        continue
                    if kind not in ('card','workbook') and digest(local_file(self.root,source.name,{KINDS[kind]}))!=input_hash:
                        raise ValueError(f'{key}: input changed after plan review; no child was started')
                    lineage=set(after)
                    stack=list(after)
                    while stack:
                        dependency=stack.pop()
                        for ancestor in specs[dependency][3]:
                            if ancestor not in lineage:
                                lineage.add(ancestor)
                                stack.append(ancestor)
                    for dependency in lineage:
                        for item,identity in done[dependency].items():
                            if digest(self._exact_output(item))!=identity:
                                raise ValueError(f'{key}: verified dependency changed; no child was started')
                    options={}
                    if kind in ('card','formula','report'):
                        options['expected_source']=input_hash
                    elif kind=='workbook':
                        fresh=local_file(self.root,source.name,{KINDS[kind]})
                        checked,target,expected_csv,identity=self.workers[kind].prepare_bundle(read_small(fresh))
                        if identity!=input_hash or checked!=request or (target,)!=outputs:
                            raise ValueError(f'{key}: workbook inputs changed; no child was started')
                        options['expected_csv']=expected_csv
                    elif kind in ('video','vision'):
                        options['verified_inputs']={item:identity for dependency in lineage
                                                    for item,identity in done[dependency].items()
                                                    if specs[dependency][0]=='card'}
                    dispatched=self.workers[kind].enqueue(request,bundle_parent=(parent,key,lease),**options)
                    if not isinstance(dispatched,Submitted):
                        failed[key]=f'{key}: {dispatched}'
                        continue
                    pending[key]=child_ids[key]=dispatched.work_id
                for key,child in tuple(pending.items()):
                    record=self.store.latest_work(self.project,self.chat,child)
                    if record is not None and record['state']=='interrupted':
                        detail=f'{key} (job #{child}) stopped responding. Checked output was kept. Choose Continue or Cancel.'
                        if self.store.pause_bundle_for_interrupted_child(parent,lease,child,detail):
                            return
                        # A competing owner action may have moved the job after the read.
                        continue
                    if record is None or record['state'] in ('failed','cancelled'):
                        detail=record['detail'] if record else 'No job record'
                        failed[key]=f'{key} (job #{child}) did not finish safely: {detail}'
                        del pending[key]
                        self.store.progress(parent,'running','running',
                            f'{failed[key][:220]}. Continuing independent work.',0,lease=lease)
                        continue
                    if record['state']!='complete':
                        continue
                    files={}
                    for item in specs[key][4]:
                        files[item]=digest(self._exact_output(item))
                    self.store.verify_bundle_child(parent,lease,key,files)
                    done[key]=files
                    del pending[key]
                    self.store.progress(parent,'running','running',
                        f'Checked {len(done)}/{len(specs)} worker results. Last: {key}, job #{child}.',0,lease=lease)
                if len(done)+len(failed)+len(blocked)<len(specs):
                    finish.wait(.25)
            if failed:
                facts=(f'{len(done)} independent result(s) verified; {len(failed)} task(s) failed; '
                       f'{len(blocked)} dependent task(s) not started. No bundle published. ')
                raise ValueError(facts+'First failure: '+next(iter(failed.values())))
            with TemporaryDirectory(prefix='.verified-bundle-',dir=self.root) as temporary:
                staged=Path(temporary)/bundle
                original=self.store.bundle_order(self.project,self.chat,parent)['original_manifest']
                rows={'workflow_source_sha256':sha256(raw).hexdigest(),
                      'original_manifest_sha256':sha256(original).hexdigest(),'jobs':child_ids,'files':done}
                brief=self.store.commission_milestone(self.project,self.chat,parent)
                if brief is not None:
                    rows['brief_milestone']=brief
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
                def publish():
                    destination=self.root/bundle
                    os.link(staged,destination)
                    if digest(staged)!=digest(destination):
                        raise OSError('Reopened final bundle does not match its verified archive')
                detail=f'Saved and reopened {bundle} from {len(done)} verified local worker results. Nothing was uploaded.'
                if not self.store.commit_bundle(parent,lease,detail,publish):
                    return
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
