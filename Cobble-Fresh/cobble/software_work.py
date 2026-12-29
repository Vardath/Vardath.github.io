"""First software recipe wired to the actual chat/background worker entry point."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import random
import re
import tempfile
import sys
from threading import Event, Lock, Thread

from .artifact_pipeline import (CommandCase, build_reviewed_c, cross_compile_reviewed_windows,
                                native_binary_name)
from .scalar_c import DRIVER, inspect


def batch_estimator_request(request):
    """Explicit supported recipe, not a claim of general software generation."""
    text=' '.join(request.casefold().split())
    return (bool(re.match(r'^(?:please )?(?:build|make|create|write)\b',text))
            and 'batch estimator' in text and 'minutes per job' in text
            and ('executable' in text or 'cli' in text) and ('h:mm' in text or 'hours and minutes' in text)
            and not re.search(r"\b(?:draft a plan|don.t build|do not build|discuss)\b",text))


class ScalarCoder:
    def __init__(self,engine):
        self.engine=engine

    def implementation(self,original,feedback=""):
        question=(
            'Owner request (display format and input/output are implemented by the reviewed driver):\n'+original+
            '\nImplement only long long estimate_minutes(long long jobs, long long minutes). '
            'Inputs outside 0 to 1000000 inclusive return -1, otherwise return the product. '
            'Return only that pure C function. No includes, external calls, variables other than parameters, '
            'casts, loops, or comments.'
            +('\nThe previous source failed this actual check: '+feedback+
               '\nCorrect the cause; do not repeat the previous source.' if feedback else '')
        )
        raw=self.engine.answer((),question,system='Write one small pure C function and nothing else.',max_tokens=220)
        fenced=re.fullmatch(r'```(?:c)?\s*(.*?)\s*```',raw,re.S)
        return fenced[1] if fenced else raw


def cases():
    rng=random.Random(41523)
    inputs=[(0,0),(1,59),(1,60),(1,61),(1000000,1000000)]
    inputs.extend((rng.randrange(1000001),rng.randrange(1000001)) for _ in range(32))
    good=tuple(CommandCase((str(a),str(b)),f'{a*b//60}:{a*b%60:02}\n') for a,b in inputs)
    bad=tuple(CommandCase(args,'',2,'Expected two integers') for args in
              (('-1','4'),('3','1000001'),('xyz','5'),('5',),('1000000000000000000000000000000','1')))
    return good+bad


class SoftwareWorker:
    def __init__(self,store,project,chat,folder,model,compiler='/usr/bin/gcc',inference_lock=None,cross_compiler=None):
        self.store,self.project,self.chat,self.folder=store,project,chat,Path(folder).resolve(strict=True)
        self.model,self.compiler=model,compiler
        self.cross_compiler=cross_compiler
        self.admission=inference_lock if inference_lock is not None else Lock()
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-software')

    def enqueue(self,request):
        if not batch_estimator_request(request):
            return None
        if not Path(self.compiler).is_file():
            return 'No compiler is configured for this software task. No job was created.'
        windows=bool(re.search(r'\bwindows\b|\.exe\b',request,re.I))
        if windows and sys.platform!='win32' and not self.cross_compiler:
            return 'No Windows target compiler is configured for this job. I did not queue a different target.'
        destination=self.folder/'batch-estimator-project'
        if destination.exists() or destination.is_symlink():
            return 'The batch-estimator project already exists. I did not overwrite it.'
        token=self.store.register_work(self.project,self.chat,request,3)
        self.pool.submit(self._run,token,request,destination,windows)
        return f'Job #{token} is in the Work Queue for the batch estimator. The executable is not yet verified.'

    def _run(self,token,request,destination,windows):
        lease=self.store.claim_work(token)
        if not lease:
            return
        end=Event()
        def heartbeat():
            while not end.wait(30):
                if not self.store.heartbeat(token,lease):
                    return
        renewal=Thread(target=heartbeat,daemon=True)
        renewal.start()
        saved=0
        try:
            with tempfile.TemporaryDirectory(prefix='.software-build-',dir=self.folder) as path:
                staging=Path(path)
                seen=set()
                feedback=''
                first_failure=''
                sources=('estimate.c','main.c')
                result=None
                for attempt in range(1,6):
                    if not self.store.heartbeat(token,lease):
                        return
                    event=f'Build attempt {attempt}: asking for scoped source.' if not feedback else (
                        f'Build attempt {attempt}: correcting the observed failure: {feedback}')
                    self.store.progress(token,'running','running',event,0,lease=lease)
                    stage=staging/f'attempt-{attempt}'
                    stage.mkdir()
                    try:
                        with self.admission:
                            proposed=(self.model.implementation(request,feedback) if feedback
                                      else self.model.implementation(request))
                        identity=sha256(proposed.encode()).hexdigest()
                        if identity in seen:
                            self.store.progress(token,'running','running',
                                'The model repeated a previously rejected source. The compiler was not run again.',
                                0,lease=lease)
                            if attempt==5:
                                break
                            continue
                        seen.add(identity)
                        inspect(proposed)
                        (stage/sources[0]).write_text(proposed.rstrip()+'\n')
                        (stage/sources[1]).write_text(DRIVER)
                        verified={name:sha256((stage/name).read_bytes()).hexdigest() for name in sources}
                        self.store.progress(token,'running','running',
                            'Source checks passed; compiling and running the executable tests.',0,lease=lease)
                        result=build_reviewed_c(stage,sources,native_binary_name('batch-estimator'),cases(),provenance=verified,cc=self.compiler)
                    except (ValueError,RuntimeError,TypeError) as error:
                        feedback=str(error)[:180]
                        if not first_failure:
                            first_failure=feedback
                        continue
                    break
                if result is None:
                    raise RuntimeError(f'No verified executable after five attempts. First failure: {first_failure}. '
                                       f'Last distinct failure: {feedback}')
                delivery=result.binary
                detail=f'Native Linux compiler and all {result.checked_cases} executable tests passed. Windows execution is not verified.'
                if sys.platform=='win32':
                    detail=f'Native Windows compiler and all {result.checked_cases} executable tests passed.'
                if windows and sys.platform!='win32':
                    target=cross_compile_reviewed_windows(stage,sources,'batch-estimator.exe',
                                                         provenance=verified,zig=self.cross_compiler)
                    delivery=target.binary
                    detail=(f'Windows x86-64 .exe compiled and its PE header passed. '
                            f'The same source passed {result.checked_cases} Linux executable tests. '
                            'Windows execution is not verified.')
                if not self.store.heartbeat(token,lease):
                    return
                def publish():
                    nonlocal saved
                    destination.mkdir(exist_ok=False)
                    for binding in (*sources,delivery.name):
                        data=(stage/binding).read_bytes()
                        final=destination/binding
                        with final.open('xb') as handle:
                            handle.write(data)
                        if final.read_bytes()!=data:
                            raise OSError('Reopened artifact does not match the tested bytes')
                        if binding==delivery.name:
                            final.chmod(0o700)
                        saved+=1
                if not self.store.publish_work(token,lease,publish):
                    return
                self.store.progress(token,'running','waiting_verification',detail,saved,lease=lease)
                if not (windows and sys.platform!='win32'):
                    self.store.progress(token,'waiting_verification','complete',detail,saved)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',
                    f'Software build failed: {type(error).__name__}: {str(error)[:240]}',saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            end.set()
            renewal.join(1)

    def close(self):
        self.pool.shutdown(wait=False)


class WorkHub:
    def __init__(self,docs=None,software=None,formula=None,web=None,media=None,projects=None,cards=None,go=None,python_package=None,csharp=None,vision=None,source_dispatch=None,commission=None,self_repair=None,book=None,spreadsheet=None):
        self.docs,self.software,self.formula,self.web,self.media=docs,software,formula,web,media
        self.projects,self.cards,self.go,self.python_package,self.csharp,self.vision=projects,cards,go,python_package,csharp,vision
        self.source_dispatch,self.commission,self.self_repair=source_dispatch,commission,self_repair
        self.book,self.spreadsheet=book,spreadsheet

    def enqueue(self,request):
        for worker in (self.self_repair,self.book,self.spreadsheet,self.commission,self.projects,self.formula,self.source_dispatch,self.software,self.web,self.media,self.cards,self.go,self.python_package,self.csharp,self.vision,self.docs):
            if worker:
                outcome=worker.enqueue(request)
                if outcome is not None:
                    return outcome
        return None

    def amend(self,token,body):
        if self.projects is not None and self.projects.owns(token):
            return self.projects.amend(token,body)
        return (self.docs.amend(token,body) if self.docs
                else 'No document worker is configured. No job was amended.')

    def parent_for_child(self,token):
        if self.projects is None:
            return None
        return self.projects.parent_for_child(token)

    def can_continue(self,token):
        if self.parent_for_child(token) is not None:
            return False
        return any(worker is not None and worker.can_continue(token) for worker in (self.self_repair,self.book,self.spreadsheet,self.projects,self.formula,self.media,self.docs,self.web,self.commission,self.python_package))

    def continue_job(self,token):
        if self.parent_for_child(token) is not None:
            return False
        return any(worker is not None and worker.continue_job(token) for worker in (self.self_repair,self.book,self.spreadsheet,self.projects,self.formula,self.media,self.docs,self.web,self.commission,self.python_package))

    def close(self):
        # The bundle coordinator drains before closing any of its children.
        for worker in (self.self_repair,self.book,self.commission,self.projects,self.spreadsheet,self.docs,self.software,self.formula,self.web,self.media,self.cards,self.go,self.python_package,self.csharp,self.vision,self.source_dispatch):
            if worker:
                worker.close()
