"""Independent scoped document work, using durable state and verified file bytes.

The first worker supports new Markdown and plain-text documents only. A model
never selects the destination or receives a shell or a browser.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import re
from threading import Event, Thread, Lock
from tempfile import NamedTemporaryFile
from .reception import OpenVINOChat
from .chat_process import ChatProcessStopped


_NAME=re.compile(r'(?<![\w/\\.:])[A-Za-z0-9][A-Za-z0-9_-]{0,95}\.(?:md|txt)(?![\w/\\:]|\.[\w.])',re.I)
_START=re.compile(r'^(?:please\s+|could you\s+|can you\s+)?(?:create|make|write|build|draft)\b',re.I)
_RESERVED=re.compile(r'^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])\.',re.I)


def explicit_software_delivery(text):
    return bool(_START.match(text.strip()) and re.search(
        r'\b(?:windows app(?:lication)?|installer|executable|windows program|software build|desktop app(?:lication)?)\b',
        text,re.I
    ))


def document_name(prompt):
    if not _START.match(prompt.strip()):
        return None
    if any(x in prompt for x in ('../','..\\','://')) or re.search(r'\b(?:do not|don\x27t) (?:make|write|create|build)\b',prompt,re.I):
        return None
    matches=tuple(dict.fromkeys(_NAME.findall(prompt)))
    if len(matches)!=1 or _RESERVED.match(matches[0]):
        return None
    return matches[0]


def exact_title(request, draft):
    """Preserve an explicit title verbatim when the proposed document used it."""
    pattern=r'(?i)\btitle it +(?:"([^"\n]{1,120})"|([^.!?;\n]{1,120}))'
    named=re.search(pattern,request)
    if not named:
        return draft
    title=(named[1] or named[2]).strip()
    head, separator, remainder=draft.partition('\n')
    styles=('# ', '')
    for prefix in styles:
        if head.startswith(prefix) and head[len(prefix):].strip().casefold()==title.casefold():
            return prefix+title+separator+remainder
    raise ValueError('The proposal did not include the explicitly requested title')


class PlainTextModel(OpenVINOChat):
    def __init__(self,model_dir,*,platform=None,process=None):
        super().__init__(model_dir)
        if process is None and model_dir is not None and platform=='win32':
            from .chat_process import ChatProcess
            process=ChatProcess(model_dir)
        self._process=process

    def answer(self,frames,question,**options):
        if self._process is not None:
            return self._process.answer(frames,question,**options)
        return super().answer(frames,question,**options)

    def close(self):
        if self._process is not None:
            self._process.close()

    def draft(self, request, name):
        if self.model_dir is None:
            raise ValueError('Document model has not been configured')
        instruction=(
            'Write the document requested below. Return only the document contents, not a preamble or an outer code fence. '
            'Do not claim that you saved anything; the local application verifies and saves the actual document. '
            'Use only provided facts and clearly label any example values.\n'
            f'Filename already chosen by the owner: {name}\n'
            f'Owner request: {request}'
        )
        return self.answer((),instruction,system='You are Cobble’s local document worker. Return the requested text only.',max_tokens=350)


class DocumentWorker:
    def __init__(self, store, project, chat, folder: Path, model, inference_lock=None):
        self.store,self.project,self.chat,self.model=store,project,chat,model
        self.folder=folder.resolve(strict=True)
        if not self.folder.is_dir():
            raise ValueError('The explicitly selected project must be a directory')
        self.admission=inference_lock if inference_lock is not None else Lock()
        self._pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-work')

    def enqueue(self, request):
        name=document_name(request)
        if name is None:
            return None
        if (self.folder/name).exists() or (self.folder/name).is_symlink():
            return f'{name} already exists. I did not overwrite it or start a new job.'
        token=self.store.register_work(self.project,self.chat,request,1,document_name=name)
        self._pool.submit(self._run,token,name,request)
        return f'Job #{token} is in the Work Queue for {name}. Ask me for its status to check whether it was saved.'

    def can_continue(self, token):
        order=self.store.document_order(self.project,self.chat,token)
        return bool(order and order['state']=='interrupted'
                    and order['filename']==document_name(order['original']))

    def continue_job(self, token):
        if not self.can_continue(token):
            return False
        order=self.store.document_order(self.project,self.chat,token)
        if not order or order['filename']!=document_name(order['original']):
            return False
        if not self.store.resolve_interruption(self.project,self.chat,token,proceed=True):
            return False
        self._pool.submit(self._run,token,order['filename'],order['original'])
        return True

    def amend(self, token, body):
        if document_name('Create '+body) is not None:
            return 'I did not amend that job. This version cannot change the output filename mid-job.'
        order=self.store.document_order(self.project,self.chat,token)
        if not order or order['filename']!=document_name(order['original']):
            return 'No editable document job with that number is recorded in this conversation.'
        # Content-only edits do not expand the target path.
        result=self.store.amend_unwritten_document(self.project,self.chat,token,body)
        if result is None:
            return 'That job is no longer waiting to save a new document. I did not overwrite the recorded file.'
        self._pool.submit(self._run,token,result['filename'],result['original'])
        return f'Recorded the amendment for job #{token}. Its earlier draft cannot be saved.'

    def _run(self, token, name, request):
        lease=self.store.claim_work(token)
        if lease is None:
            return
        halt=Event()
        def renew():
            while not halt.wait(30):
                if not self.store.heartbeat(token,lease):
                    return
        keeper=Thread(target=renew,daemon=True)
        keeper.start()
        saved=0
        target=self.folder/name
        try:
            amendments=self.store.document_amendments(token)
            effective=request
            if amendments:
                effective += '\nOwner amendments, newest takes precedence:\n'+'\n'.join(amendments)
            with self.admission:
                draft=self.model.draft(effective,name).strip()
            if len(draft)<10 or len(draft)>100000 or '\x00' in draft or draft.startswith('```'):
                raise ValueError('Model did not return a usable plain document')
            for title_scope in reversed((request,*amendments)):
                if re.search(r'(?i)\btitle it\b',title_scope):
                    draft=exact_title(title_scope,draft)
                    break
            data=(draft+'\n').encode('utf-8')
            if not self.store.heartbeat(token,lease):
                return
            def write_and_verify():
                temporary=None
                try:
                    with NamedTemporaryFile(dir=self.folder,prefix='.cobble-doc-',suffix='.pending',
                                            delete=False) as output:
                        temporary=Path(output.name)
                        output.write(data)
                        output.flush()
                        os.fsync(output.fileno())
                    if temporary.read_bytes()!=data:
                        raise OSError('Staged document did not match the verified bytes')
                    os.link(temporary,target)
                    if target.read_bytes()!=data:
                        raise OSError('Saved document did not match the verified bytes')
                finally:
                    if temporary is not None:
                        temporary.unlink(missing_ok=True)
            digest=sha256(data).hexdigest()
            self.store.commit_document(token,lease,
                f'New document {name} saved and reopened (SHA-256 {digest[:12]}). '
                'Content has not been independently fact-checked.',write_and_verify)
        except Exception as problem:
            status=self.store.latest_work(self.project,self.chat,token)
            if status and status['state']=='running':
                try:
                    detail=(str(problem) if isinstance(problem,ChatProcessStopped) else
                            f'Document creation failed: {type(problem).__name__}.')
                    self.store.progress(token,'running','failed',detail,saved,lease=lease)
                except RuntimeError:
                    pass
        finally:
            halt.set()
            keeper.join(1)

    def close(self):
        self._pool.shutdown(wait=False)
