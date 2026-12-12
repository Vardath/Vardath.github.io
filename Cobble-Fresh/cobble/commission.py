"""Retain long build requests without reducing them to conversational prompts."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import re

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
MAX_BYTES=2*1024*1024
RUN_MARKED='Run the marked independent deliverables now.'
MARKED=re.compile(r'Deliverable: *(.+)')


def named_deliverables(original,index):
    # Running prose or quoted examples from a pasted specification is not an
    # implicit command. The owner's first line explicitly enables this format.
    if not original.lstrip().splitlines()[0].endswith(' '+RUN_MARKED):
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
    if (not INTENT.match(request) or len(request)<350 or request.count('\n')<8
            or not DELIVERY.search(request[:2400]) or EDIT_ONLY.search(lead)):
        return None
    return index_brief(request)


class CommissionWorker:
    def __init__(self,store,project,chat,bundles=None):
        self.store,self.project,self.chat=store,project,chat
        self.bundles=bundles
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-brief')

    def enqueue(self,request):
        matched=MILESTONE.fullmatch(request.strip())
        if matched is not None:
            return self._enqueue_milestone(request,matched)
        natural=NATURAL.fullmatch(request.strip())
        if natural is not None:
            return self._enqueue_milestone(request,natural,natural=True)
        try:
            result=candidate(request)
        except ValueError as error:
            return f'I could not read that build brief: {error}. No delivery was started.'
        if result is None:
            return None
        ident=self.store.register_work(self.project,self.chat,request,0,
                                       commission_index=json.dumps(result,ensure_ascii=False).encode())
        self.pool.submit(self._review,ident)
        return Submitted(f'Job #{ident} retained the exact build brief for a scope check. No executable has been built.',ident)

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
            marked=named_deliverables(record['original'],snapshot['index'])
            if marked:
                planned=self._prepare_marked(marked)
                jobs=[]
                for number,identity,request,raw,frozen in planned:
                    queued=self.bundles.enqueue_data(request,raw,brief=(ident,number,identity),
                                                     frozen=frozen,brief_lease=lease)
                    if not isinstance(queued,Submitted):
                        prefix=('Earlier deliverables are separately tracked as '+', '.join(jobs)+'. ' if jobs else '')
                        raise ValueError(f'{prefix}Section {number} did not start. {queued}')
                    jobs.append(f'#{queued.work_id}')
                description+=('Started only the expressly named deliverables as '+', '.join(jobs)+
                              '. The whole brief and its acceptance scenarios are not verified.')
                self.store.progress(ident,'running','waiting_verification',description,0,lease=lease)
                return
            description+=('Delivery is blocked: this build cannot turn the whole brief into executable work yet. '
                         'A checked local plan can run a specific section separately. '
                         'No source, installer or acceptance result was generated.')
            self.store.progress(ident,'running','failed',description,0,lease=lease)
        except (ValueError,RuntimeError,TypeError) as error:
            try:
                self.store.progress(ident,'running','failed',f'Brief scope verification stopped: {error}.',0,lease=lease)
            except RuntimeError:
                pass

    def _prepare_marked(self,marked):
        if self.bundles is None:
            raise ValueError('No checked project workers are available')
        from .natural_bundle import from_owner_text
        claims=set()
        planned=[]
        for number,identity,request in marked:
            try:
                raw,frozen,touched=from_owner_text(self.bundles,request,with_claims=True)
                name,tasks,_=self.bundles._plan_input(raw)
                if any(self.bundles.workers[kind] is None for kind,_,_ in tasks.values()):
                    raise ValueError('A required local worker is not configured')
                if (self.bundles.root/name).exists() or (self.bundles.root/name).is_symlink():
                    raise ValueError('A bundle with that name already exists')
                if overlap:=claims & touched:
                    raise ValueError(f'Independent deliverables may not share output {min(overlap)}')
            except (OSError,ValueError,TypeError) as error:
                raise ValueError(f'Section {number}: {error}. No marked deliverable started') from error
            claims.update(touched)
            planned.append((number,identity,request,raw,frozen))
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
