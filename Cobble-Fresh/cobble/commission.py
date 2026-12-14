"""Retain long build requests without reducing them to conversational prompts."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat

from .work_receipt import Submitted

INTENT=re.compile(r'^\s*(?:(?:please|can you|could you)\s+)?(?:build|make|create|develop|implement)\b',re.I)
HEADING=re.compile(r'^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$')
FENCE=re.compile(r'^ {0,3}(`{3,}|~{3,})([^\r\n]*)$')
SCENARIO=re.compile(r'^scenario\s+([a-z0-9]+)\b',re.I)
DELIVERY=re.compile(r'\b(?:windows (?:desktop )?(?:app(?:lication)?|program)|software build|installer|executable)\b',re.I)
EDIT_ONLY=re.compile(r'\b(?:shorter|rewrite|proofread|summary|summari[sz]e|without building)\b',re.I)
MILESTONE=re.compile(r"(?i)(?:please )?run section ([1-9][0-9]{0,4}) of brief job #?([1-9][0-9]{0,14}) "
                     r"using [\"']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)[\"']?[.!]?")
NATURAL=re.compile(r'(?is)(?:please )?run section ([1-9][0-9]{0,4}) of brief job #?([1-9][0-9]{0,14}) *: *(.+)')
SELECTED=re.compile(
    r'(?i)(?:please )?(?:build|run) sections? ([1-9][0-9]{0,4}'
    r'(?:(?:, *(?:and +)?| +and +)[1-9][0-9]{0,4}){0,11}) of brief job #?([1-9][0-9]{0,14})[.!]?')
READY=re.compile(r'(?i)(?:please )?(?:build|run) (?:the )?(?:supported|ready) (?:local )?deliverables '
                 r'(?:in|from|of) (?:saved )?brief job #?([1-9][0-9]{0,14})[.!]?')
MAX_BYTES=2*1024*1024
WINDOWS=os.name=='nt'
FILE_BUILD=re.compile(
    r'(?i)(?:please )?(?:build (?:the )?(?:(?:windows (?:desktop )?)?(?:app(?:lication)?|project) '
    r'(?:described|specified) in (?:the )?(?:local )?(?:brief )?|(?:local )?brief )(?P<build>[^\r\n]+?)'
    r'|read (?:the )?(?:local )?(?:brief )?(?P<read>[^\r\n]+?) and build it)[.!]?')
FILE_NAME=re.compile(r'(?i)[A-Za-z0-9][A-Za-z0-9_. -]{0,124}\.(?:md|txt)')
RUN_MARKED='Run the marked independent deliverables now.'
MARKED=re.compile(r'Deliverable: *(.+)')


# Discover only independent local work, never example/reference sections.
NON_BINDING_HEADING=re.compile(
    r'\b(?:examples?|samples?|references?|illustrations?|appendix|glossary|scenarios?|'
    r'acceptance(?: tests?| criteria)?)\b',re.I)
# Treat quoted literal names as indivisible and preserve their exact spelling.
PROSE_TOKEN=re.compile(
    r"""(?P<literal>"[^"\r\n]*"|'[^'\r\n]*')|"""
    r'(?P<sentence>\. +(?=(?:build|make|create|generate|prepare|render|package|zip|bundle|save)\b))',re.I)


def ready_instruction(heading,text):
    """Normalize direct prose for the strict typed-bundle grammar, not a command extractor."""
    if NON_BINDING_HEADING.search(heading):
        return None
    content=[line for line in text.splitlines()[1:] if line.strip()]
    if not content or any(
            line.startswith(("\t","    ")) or FENCE.fullmatch(line) or
            line.lstrip().startswith((">","#"))
            for line in content):
        return None
    if len(content)>1 and any(
            line.count('"')%2 or line.count("'")%2 for line in content):
        return None  # Do not synthesize a quoted filename across line boundaries.
    prose=' '.join(line.strip() for line in content)
    if len(prose)>4500 or not INTENT.match(prose):
        return None
    # A sentence separator can coordinate explicitly stated bundle steps.
    # No clause may be discarded, and later parsing rejects unsupported prose.
    # Preserve the literal original separately for its section digest and audit.
    directive=PROSE_TOKEN.sub(lambda m: ', ' if m['sentence'] else m[0],prose)
    return directive,directive==prose and len(content)==1


def brief_lead(original):
    return original.removeprefix('\ufeff').lstrip().partition('\n')[0].strip()


def local_brief(root,reference):
    """Return the exact UTF-8 snapshot of one explicitly named project file."""
    reference=reference.strip()
    if len(reference)>=2 and reference[0] in ('"',"'","`") and reference[-1]==reference[0]:
        reference=reference[1:-1]
    if not FILE_NAME.fullmatch(reference):
        raise ValueError('Name one UTF-8 .md or .txt file directly inside this project')
    from .go_build import RESERVED
    if reference.partition('.')[0].rstrip(' ').casefold() in RESERVED:
        raise ValueError('A reserved device name is not a local build brief')
    directory=Path(root)
    path=directory/reference
    if directory.resolve(strict=True)!=directory:
        raise ValueError('The project folder changed before the brief could be read')

    def checked_entry(entry):
        if (not stat.S_ISREG(entry.st_mode) or
                getattr(entry,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)):
            raise ValueError('The brief must be an ordinary file, not a link')
        if not 0<entry.st_size<=MAX_BYTES:
            raise ValueError('The brief must be nonempty and no larger than 2 MiB')
        return (entry.st_dev,entry.st_ino,entry.st_size,entry.st_mtime_ns,entry.st_ctime_ns)

    before=checked_entry(path.lstat())
    descriptor=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
                       |getattr(os,'O_BINARY',0))
    with os.fdopen(descriptor,'rb') as stream:
        opened=checked_entry(os.fstat(stream.fileno()))
        # On Windows keep the creation/change timestamp pinned separately
        # for the path and handle APIs. Both still agree on identity,
        # length and modification time before reading.
        width=4 if WINDOWS else len(before)
        if opened[:width]!=before[:width]:
            fields=('volume','file identity','size','modification time','creation/change time')
            changes=', '.join(name for name,a,b in zip(fields,before[:width],opened[:width]) if a!=b)
            raise ValueError(f'The brief changed before it could be read ({changes}); submit it again')
        data=stream.read(MAX_BYTES+1)
        if checked_entry(os.fstat(stream.fileno()))!=opened or len(data)!=before[2]:
            raise ValueError('The brief changed while it was being read; submit it again')
    if checked_entry(path.lstat())!=before or directory.resolve(strict=True)!=directory:
        raise ValueError('The project or brief changed during the read; submit it again')
    return reference,data.decode('utf-8','strict')


def named_deliverables(original,index):
    # Running prose or quoted examples from a pasted specification is not an
    # implicit command. The owner's first line explicitly enables this format.
    if not brief_lead(original).endswith(' '+RUN_MARKED):
        return []
    source=original.encode('utf-8')
    selected=[]
    sections=[item for item in index if item['kind']=='section']
    for number,item in enumerate(sections,1):
        content=source[item['start_byte']:item['end_byte']].decode('utf-8')
        paragraph=[line for line in content.splitlines()[1:] if line.strip()]
        if not paragraph or not paragraph[0].startswith('Deliverable:'):
            continue
        match=MARKED.fullmatch(paragraph[0])
        if len(paragraph)!=1 or match is None:
            raise ValueError(f'Section {number} must contain only the independent deliverable line to start automatically')
        selected.append((number,item['sha256'],match[1]))
    if len(selected)>12:
        raise ValueError('Start no more than twelve independent brief deliverables at once')
    return selected



DIRECT_EXECUTION_LEAD=re.compile(
    r'(?i)(?:please )?(?:build|create) the following independent local deliverables(?: for Windows)?[.!]?')


def direct_deliverables(original,index):
    """A whole plain brief made only of directly requested, independent outputs.

    Never treat a mixed specification or an acceptance example as a partial
    authorization. Reject unsupported sections and preflight all outputs before
    any starts. Legacy marked sections are handled by their separate opt-in.
    """
    prefix=brief_lead(original)
    if not DIRECT_EXECUTION_LEAD.fullmatch(prefix):
        return []
    if any(item['kind']!='section' for item in index):
        raise ValueError('The independent delivery request includes nested acceptance scenarios')
    if len(index)>12:
        raise ValueError('Start no more than twelve independent brief deliverables at once')
    raw=original.encode('utf-8')
    prelude=raw[:index[0]['start_byte']].decode('utf-8').lstrip().splitlines()
    if len([line for line in prelude if line.strip()])!=1 or (
            index[-1]['end_byte']!=len(raw) or
            any(left['end_byte']!=right['start_byte'] for left,right in zip(index,index[1:]))):
        raise ValueError('Some brief text falls outside the checked delivery sections')
    chosen=[]
    for number,item in enumerate(index,1):
        text=raw[item['start_byte']:item['end_byte']].decode('utf-8')
        instruction=ready_instruction(item['heading'],text)
        if instruction is None:
            raise ValueError(f'Section {number} is not a fully specified independent local deliverable')
        chosen.append((number,item['sha256'],instruction[0],instruction[1]))
    return chosen


RECORDS_LEAD=re.compile(
    r'(?i)(?:please )?(?:build|make|create) a Windows (?:records? app|record tracker) '
    r'(?:called|named) "([a-z0-9][a-z0-9 _-]{0,39})"[.!]?')
RECORD_FIELD=re.compile(r'(?i)- +([a-z][a-z0-9 _-]{0,25}): +(text|integer|choice)(?: +\(([^()]*)\))?')
RECORD_ACTIONS=('save records locally','let me search saved records','let me edit and remove saved records')


def structured_records_brief(original,metadata):
    """Account for the entire short records spec before using the checked builder."""
    lead=brief_lead(original)
    match=RECORDS_LEAD.fullmatch(lead)
    if match is None:
        return None
    entries=metadata['index']
    if len(entries)!=3 or any(row['kind']!='section' for row in entries):
        raise ValueError('This records build needs Fields, Records and Installer sections; no additional section was started')
    source=original.encode('utf-8')
    if (len([line for line in source[:entries[0]['start_byte']].decode().splitlines() if line.strip()])!=1 or
            entries[-1]['end_byte']!=len(source) or
            any(a['end_byte']!=b['start_byte'] for a,b in zip(entries,entries[1:]))):
        raise ValueError('Part of the records request was outside the checked sections')
    seen={}
    for number,row in enumerate(entries,1):
        heading=row['heading'].strip().casefold()
        if heading not in ('fields','records','installer') or heading in seen:
            raise ValueError('Use one Fields, Records and Installer section each; no extra action was run')
        body=source[row['start_byte']:row['end_byte']].decode().splitlines()[1:]
        seen[heading]=(number,row['sha256'],[line.strip() for line in body if line.strip()])
    number,digest,lines=seen['fields']
    fields=[]
    for line in lines:
        field=RECORD_FIELD.fullmatch(line)
        if not field:
            raise ValueError('Name each field and give its text, integer or choice type')
        label,kind,parameter=field.groups()
        fields.append(f'{kind} {label}'+(f' ({parameter})' if parameter is not None else ''))
    actions=[line.removeprefix('- ').casefold().rstrip('.') for line in seen['records'][2]]
    if not actions or len(set(actions))!=len(actions) or not set(actions)<=set(RECORD_ACTIONS):
        raise ValueError('The Records section includes an unsupported action; no app was built')
    shipping=[line.removeprefix('- ').casefold().rstrip('.') for line in seen['installer'][2]]
    if shipping not in (['create a fresh windows installer'],['make a fresh windows installer']):
        raise ValueError('The Installer section must explicitly request a fresh local Windows installer')
    authored=f'Build a Windows records app called "{match[1]}" with '+', '.join(fields)+'.'
    authored+=''.join(' '+verb.capitalize()+'.' for verb in RECORD_ACTIONS if verb in actions)
    from .record_app import record_request
    if record_request(authored) is None:
        raise ValueError('No checked records app matched the supplied fields')
    return number,digest,authored+' And make an installer.'



def index_brief(text):
    """Return navigable ranges and byte identities, never inferred requirements."""
    raw=text.encode('utf-8')
    if len(raw)>MAX_BYTES or '\x00' in text:
        raise ValueError('The build brief must be valid local text no larger than 2 MiB')
    lines=raw.splitlines(keepends=True)
    headings=[]
    cursor=0
    fence=None
    for line_number,rawline in enumerate(lines,1):
        line=rawline.decode('utf-8').rstrip('\r\n')
        if line_number==1:
            line=line.removeprefix('\ufeff')
        delimiter=FENCE.fullmatch(line)
        if delimiter:
            marker,tail=delimiter.groups()
            if fence is None:
                fence=(marker[0],len(marker))
            elif marker[0]==fence[0] and len(marker)>=fence[1] and not tail.strip():
                fence=None
        elif fence is None:
            match=HEADING.fullmatch(line)
            if match:
                level,label=len(match[1]),match[2].strip()
                if label:
                    headings.append((level,label,cursor,line_number))
        cursor+=len(rawline)
    if len(headings)<3:
        return None
    counts={level:sum(item[0]==level for item in headings) for level in range(1,7)}
    section_level=next((level for level in range(1,7) if counts[level]>=3),None)
    if section_level is None:
        return None
    selected=[list(row)+['section'] for row in headings if row[0]==section_level]
    scenarios=[list(row)+['scenario'] for row in headings if row[0]>section_level and SCENARIO.match(row[1])]
    ends={}
    following=[]
    for level,_,start,_ in headings:
        while following and following[-1][0]>=level:
            _, previous=following.pop()
            ends[previous]=start
        following.append((level,start))
    index=[]
    for level,label,start,line_number,kind in sorted(selected+scenarios,key=lambda row:row[2]):
        end=ends.get(start,len(raw))
        index.append({'kind':kind,'heading':label,'line':line_number,'start_byte':start,
                      'end_byte':end,'sha256':sha256(raw[start:end]).hexdigest()})
    return {'version':1,'brief_sha256':sha256(raw).hexdigest(),'bytes':len(raw),'index':index}


def candidate(request):
    lead=request.lstrip().partition('\n')[0]
    explicit=DIRECT_EXECUTION_LEAD.fullmatch(lead.strip()) or RECORDS_LEAD.fullmatch(lead.strip())
    if (not INTENT.match(request) or request.count('\n')<8 or EDIT_ONLY.search(lead)
            or not (explicit or len(request)>=350 and DELIVERY.search(request[:2400]))):
        return None
    return index_brief(request)


class CommissionWorker:
    def __init__(self,store,project,chat,bundles=None,app_builder=None,*,workspace=None):
        self.store,self.project,self.chat=store,project,chat
        self.bundles=bundles
        self.app_builder=app_builder
        self.workspace=Path(workspace).resolve(strict=True) if workspace is not None else None
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-brief')

    def enqueue(self,request):
        ready=READY.fullmatch(request.strip())
        if ready is not None:
            return self._run_ready(request,int(ready[1]))
        selected=SELECTED.fullmatch(request.strip())
        if selected is not None:
            return self._run_selected(request,selected)
        matched=MILESTONE.fullmatch(request.strip())
        if matched is not None:
            return self._enqueue_milestone(request,matched)
        natural=NATURAL.fullmatch(request.strip())
        if natural is not None:
            return self._enqueue_milestone(request,natural,natural=True)
        from_file=FILE_BUILD.fullmatch(request.strip())
        try:
            if from_file is None:
                result=candidate(request)
                original=request
            else:
                if self.workspace is None:
                    raise ValueError('Choose a project workspace before using a local brief')
                reference=from_file['build'] or from_file['read']
                name,original=local_brief(self.workspace,reference)
                if EDIT_ONLY.search(brief_lead(original)):
                    raise ValueError('That document describes editing rather than building')
                result=index_brief(original)
                if result is None:
                    raise ValueError('That brief does not have at least three labelled requirement sections')
        except (OSError,ValueError) as error:
            detail=(str(error) if not isinstance(error,OSError) else
                    'The named brief could not be opened inside this project')
            return f'I could not read that build brief: {detail}. No delivery was started.'
        if result is None:
            return None
        ident=self.store.register_work(self.project,self.chat,original,0,
                                       commission_index=json.dumps(result,ensure_ascii=False).encode())
        self.pool.submit(self._review,ident)
        origin=f' from "{name}"' if from_file is not None else ''
        return Submitted(f'Job #{ident} retained the exact build brief{origin} for a scope check. No executable has been built.',ident)

    def _run_selected(self,request,selected):
        numbers=tuple(map(int,re.findall(r'[0-9]+',selected[1])))
        brief=int(selected[2])
        record=self.store.commission_order(self.project,self.chat,brief)
        if record is None:
            return f'I found no brief job #{brief} in this conversation. No selected section started.'
        try:
            index=json.loads(record['brief_index'])
            if index!=index_brief(record['original']):
                raise ValueError('The brief no longer matches its original index')
            sections=[item for item in index['index'] if item['kind']=='section']
            if len(set(numbers))!=len(numbers) or any(n>len(sections) for n in numbers):
                raise ValueError(f'Choose distinct sections between 1 and {len(sections)}')
            existing=dict((n,row) for n,(_,row) in
                          enumerate(self.store.commission_status(self.project,self.chat,brief)[0],1) if row is not None)
            raw=record['original'].encode()
            chosen=[]
            for number in numbers:
                if number in existing and existing[number]['state'] not in ('failed','cancelled'):
                    raise ValueError(f"Section {number} already has job #{existing[number]['id']}")
                section=sections[number-1]
                text=raw[section['start_byte']:section['end_byte']].decode()
                lines=[part.strip() for part in text.splitlines()[1:] if part.strip()]
                if len(lines)!=1:
                    raise ValueError(f'Section {number} is not a single local deliverable instruction; examples and other prose were not dispatched')
                chosen.append((number,section['sha256'],lines[0]))
            proposed=self._prepare_selected(chosen)
        except (OSError,ValueError,TypeError) as error:
            return f'I did not queue the selected sections: {error}. No selected section started.'
        return self._queue_prepared(request,brief,proposed)

    def _run_ready(self,request,brief):
        record=self.store.commission_order(self.project,self.chat,brief)
        if record is None or record['state']=='cancelled':
            return f'I found no available brief job #{brief} in this conversation. Nothing was queued.'
        try:
            index=json.loads(record['brief_index'])
            if index!=index_brief(record['original']):
                raise ValueError('The brief no longer matches its original index')
            sections=[entry for entry in index['index'] if entry['kind']=='section']
            linked=self.store.commission_status(self.project,self.chat,brief)[0]
            raw=record['original'].encode('utf-8')
            proposed=[]
            occupied=set()
            skipped=[]
            for number,section in enumerate(sections,1):
                _,prior=linked[number-1]
                if prior is not None and prior['state'] not in ('failed','cancelled'):
                    skipped.append((number,'already linked'))
                    continue
                text=raw[section['start_byte']:section['end_byte']].decode('utf-8')
                instruction=ready_instruction(section['heading'],text)
                if instruction is None:
                    skipped.append((number,'not a single direct local instruction'))
                    continue
                line,as_written=instruction
                try:
                    # Prose normalization is for the fully anchored bundle parser only.
                    install=self.app_builder.prepare_brief_installer(line) if as_written and self.app_builder is not None else None
                    result=self.bundles.prepare_named_commands(line,minimum=1) if install is None and self.bundles is not None else None
                    if result is not None:
                        bundle,tasks,check=self.bundles._plan_input(result[0])
                        self.bundles._check_workers(tasks,check)
                        output=self.bundles.root/bundle
                        if output.exists() or output.is_symlink():
                            raise ValueError('A bundle with that name already exists')
                except (OSError,ValueError,TypeError,UnicodeError):
                    skipped.append((number,'needs inputs or a supported plan'))
                    continue
                if install is not None:
                    kind,plan,touched='installer',install,{install[0].casefold()}
                elif result is not None:
                    body,frozen,touched=result
                    kind,plan='bundle',(body,frozen)
                else:
                    skipped.append((number,'no checked local worker matched'))
                    continue
                if overlap:=occupied & touched:
                    raise ValueError(f'More than one ready section would write {min(overlap)}')
                occupied.update(touched)
                proposed.append((number,section['sha256'],line,kind,plan))
                if len(proposed)>12:
                    raise ValueError('More than twelve independent ready sections were found')
        except (ValueError,TypeError,OSError) as error:
            return f'I did not queue ready deliverables: {error}. No ready section started.'
        def summary():
            shown=', '.join(f'{number} ({reason})' for number,reason in skipped[:10])
            if len(skipped)>10:
                shown+=f', and {len(skipped)-10} more'
            return f' Not queued by this request: {shown}.' if shown else ''
        if not proposed:
            return f'No new ready deliverables in brief job #{brief}.'+summary()+' No work was queued.'
        return self._queue_prepared(request,brief,proposed)+summary()

    def _queue_prepared(self,request,brief,proposed):
        queued=[]
        for number,identity,line,kind,plan in proposed:
            link=(brief,number,identity)
            if kind=='installer':
                result=self.app_builder.enqueue_brief_installer(request,line,plan,link)
            else:
                raw,frozen=plan
                result=self.bundles.enqueue_data(request,raw,brief=link,frozen=frozen)
            if not isinstance(result,Submitted):
                previous=', '.join(queued)
                return ((f'Already queued {previous}. ' if previous else 'Nothing was queued. ')+
                        f'Section {number} could not be queued: {result}')
            queued.append(f'section {number} as job #{result.work_id}')
        return ('Queued '+', '.join(queued)+f' from the saved brief job #{brief}. '
                'Other sections were not started, and acceptance has not been verified.')

    def _enqueue_milestone(self,request,matched,*,natural=False):
        section,brief,filename=matched.groups()
        section,brief=int(section),int(brief)
        record=self.store.commission_order(self.project,self.chat,brief)
        if record is None:
            return f'I found no brief job #{brief} in this conversation. No milestone was started.'
        if self.bundles is None:
            return 'No checked project workers are available for this milestone.'
        snapshot=json.loads(record['brief_index'])
        if snapshot!=index_brief(record['original']):
            return 'The brief no longer matches the original index. Nothing was started.'
        sections=[item for item in snapshot['index'] if item['kind']=='section']
        if section>len(sections):
            return f'Brief job #{brief} has only {len(sections)} requirement sections. Nothing was started.'
        link=brief,section,sections[section-1]['sha256']
        if not natural:
            return self.bundles.enqueue_plan(request,filename,brief=link)
        from .natural_bundle import from_owner_text
        try:
            raw,frozen=from_owner_text(self.bundles,filename)
        except (OSError,ValueError,UnicodeError,TypeError) as error:
            return f'I did not queue that milestone: {error}.'
        return self.bundles.enqueue_data(request,raw,brief=link,frozen=frozen)

    def _review(self,ident):
        lease=self.store.claim_work(ident)
        if lease is None:
            return
        record=self.store.commission_order(self.project,self.chat,ident)
        try:
            snapshot=json.loads(record['brief_index'])
            rebuilt=index_brief(record['original'])
            if snapshot!=rebuilt:
                raise ValueError('the stored brief did not match its indexed ranges')
            sections=sum(item['kind']=='section' for item in snapshot['index'])
            scenarios=sum(item['kind']=='scenario' for item in snapshot['index'])
            description=f'Retained {sections} original requirement sections and {scenarios} explicit acceptance scenarios. '
            structured=structured_records_brief(record['original'],snapshot)
            marked=named_deliverables(record['original'],snapshot['index'])
            direct=direct_deliverables(record['original'],snapshot['index']) if not marked and not structured else []
            if marked or direct or structured:
                jobs=self._dispatch(ident,lease,record['original'],structured,marked,direct)
                description+=('Started only the expressly requested deliverables as '+', '.join(jobs)+
                              '. The whole brief and its acceptance scenarios are not verified.')
                self.store.progress(ident,'running','waiting_verification',description,0,lease=lease)
                return
            description+=('Delivery is blocked: this build cannot turn the whole brief into executable work yet. '
                         'A checked local plan can run a specific section separately. '
                         'No source, installer or acceptance result was generated.')
            self.store.progress(ident,'running','failed',description,0,lease=lease)
        except (OSError,ValueError,RuntimeError,TypeError) as error:
            try:
                self.store.progress(ident,'running','failed',f'Brief scope verification stopped: {error}.',0,lease=lease)
            except RuntimeError:
                pass

    def _dispatch(self,ident,lease,original,structured,marked,direct):
        chosen=[structured] if structured else marked or [row[:3] for row in direct]
        expected={number:(identity,line) for number,identity,line in chosen}
        saved=self.store.commission_dispatch(self.project,self.chat,ident,lease)
        if not saved:
            if structured:
                number,digest,line=structured
                prepared=self.app_builder.prepare_brief_installer(line) if self.app_builder is not None else None
                if prepared is None:
                    raise ValueError('The checked Windows installer toolchain is unavailable')
                planned=[(number,digest,line,'installer',prepared)]
            else:
                planned=self._prepare_selected(chosen,strict=bool(direct),
                    literal={row[0] for row in direct if row[3]} if direct else None)
            checkpoint=[]
            for number,identity,_,kind,plan in planned:
                raw,frozen=plan if kind=='bundle' else (plan[3],None)
                packet=json.dumps({'kind':kind,'raw':raw.decode('utf-8'),'frozen':frozen},
                                  ensure_ascii=False,sort_keys=True).encode('utf-8')
                checkpoint.append((number,identity,sha256(raw).hexdigest(),packet))
            self.store.commission_dispatch(self.project,self.chat,ident,lease,checkpoint)
            saved=self.store.commission_dispatch(self.project,self.chat,ident,lease)
        if {row['section']:row['section_sha256'] for row in saved}!={n:v[0] for n,v in expected.items()}:
            raise ValueError('The saved dispatch does not match the original sections')
        jobs=[]
        stopped=False
        for entry in saved:
            number=entry['section']
            identity,line=expected[number]
            link=(ident,number,identity)
            payload=json.loads(entry['plan'])
            if (type(payload) is not dict or set(payload)!= {'kind','raw','frozen'} or
                    type(payload['raw']) is not str or
                    payload['kind'] not in ('installer','bundle') or
                    (payload['kind']=='installer' and payload['frozen'] is not None) or
                    (payload['kind']=='bundle' and type(payload['frozen']) is not dict)):
                raise ValueError(f'Section {number} has an invalid saved dispatch')
            raw=payload['raw'].encode('utf-8')
            if sha256(raw).hexdigest()!=entry['plan_sha256']:
                raise ValueError(f'Section {number} no longer matches its saved plan')
            if entry['child_id'] is not None:
                child=entry['child_id']
                if entry['state']=='queued':
                    if payload['kind']=='bundle' and self.bundles is not None:
                        self.bundles.resume_queued_brief_bundle(child,raw)
                    elif payload['kind']=='installer' and self.app_builder is not None:
                        self.app_builder.continue_job(child)
                jobs.append(f'#{child}')
                stopped |= entry['state'] in ('failed','cancelled')
                continue
            if payload['kind']=='installer':
                plan=self.app_builder.prepare_brief_installer(line) if self.app_builder is not None else None
                if plan is None or plan[3]!=raw:
                    raise ValueError(f'Section {number}: the saved installer plan is no longer available')
                queued=self.app_builder.enqueue_brief_installer(original if structured else line,line,plan,link,brief_lease=lease)
            elif payload['kind']=='bundle' and self.bundles is not None:
                queued=self.bundles.enqueue_data(line,raw,brief=link,frozen=payload['frozen'],brief_lease=lease)
            else:
                raise ValueError(f'Section {number}: the saved worker is no longer available')
            if not isinstance(queued,Submitted):
                prefix=('Earlier deliverables are separately tracked as '+', '.join(jobs)+'. ' if jobs else '')
                raise ValueError(f'{prefix}Section {number} did not start. {queued}')
            jobs.append(f'#{queued.work_id}')
        if stopped:
            raise ValueError('A previously started section stopped; check its original job. No replacement was started')
        return jobs

    def _prepare_selected(self,chosen,*,strict=True,literal=None):
        claimed=set()
        proposed=[]
        for number,identity,line in chosen:
            try:
                install=(self.app_builder.prepare_brief_installer(line)
                         if self.app_builder is not None and (literal is None or number in literal) else None)
                if install is None:
                    _,_,_,raw,frozen,touched=self._prepare_marked([(number,identity,line)],strict=strict)[0]
                    kind,plan='bundle',(raw,frozen)
                else:
                    kind,plan,touched='installer',install,{install[0].casefold()}
                if overlap:=claimed & touched:
                    raise ValueError(f'Independent deliverables may not share output {min(overlap)}')
            except (OSError,ValueError,TypeError) as error:
                raise ValueError(f'Section {number}: {error}') from error
            claimed.update(touched)
            proposed.append((number,identity,line,kind,plan))
        return proposed

    def _prepare_marked(self,marked,*,strict=False):
        if self.bundles is None:
            raise ValueError('No checked project workers are available')
        from .natural_bundle import from_owner_text
        claims=set()
        planned=[]
        for number,identity,request in marked:
            try:
                if strict:
                    plan=self.bundles.prepare_named_commands(request,minimum=1)
                    if plan is None:
                        raise ValueError('Name an explicit supported local deliverable, input and ZIP in this section')
                    raw,frozen,touched=plan
                else:
                    raw,frozen,touched=from_owner_text(self.bundles,request,with_claims=True)
                name,tasks,_=self.bundles._plan_input(raw)
                if any(self.bundles.workers[kind] is None for kind,_,_ in tasks.values()):
                    raise ValueError('A required local worker is not configured')
                if (self.bundles.root/name).exists() or (self.bundles.root/name).is_symlink():
                    raise ValueError('A bundle with that name already exists')
                if overlap:=claims & touched:
                    raise ValueError(f'Independent deliverables may not share output {min(overlap)}')
            except (OSError,ValueError,TypeError) as error:
                raise ValueError(f'Section {number}: {error}. No requested deliverable started') from error
            claims.update(touched)
            planned.append((number,identity,request,raw,frozen,touched))
        return planned

    def can_continue(self,ident):
        record=self.store.commission_order(self.project,self.chat,ident)
        return bool(record and record['state']=='interrupted')

    def continue_job(self,ident):
        if not self.can_continue(ident) or not self.store.resolve_interruption(self.project,self.chat,ident,proceed=True):
            return False
        self.pool.submit(self._review,ident)
        return True

    def close(self):
        self.pool.shutdown(wait=True)
