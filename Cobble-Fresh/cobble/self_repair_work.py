"""A chat job can repair a known visual deficiency in a separate candidate only."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
from pathlib import Path
from threading import Event, Lock, Thread
import re

from .theme_repair import VERSION, prepare
from .work_receipt import Submitted


REPAIR=re.compile(
    r"""(?ix)(?:please\ )?prepare\ (?:a\ )?(?:separate\ )?trial\ to\ fix\ cobble(?:'s|’s)
        \ dark\ lattice\ contrast\ as\ ["']?([a-z][a-z0-9_-]{0,39}\.zip)["']?
        \ (?:at\ )?version\ ([0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+)?)[.!]?""")
UPGRADE=re.compile(
    r"""(?:please )?prepare a separate cobble upgrade trial as ["']?([a-z][a-z0-9_-]{0,39}\.zip)["']? """
    r"""(?:at )?version ([0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+)?)[.!]?""",re.I)
RESERVED={'con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}


def checked_digest(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size>64*1024*1024:
        raise ValueError('The trial file must be a bounded ordinary file, not a link')
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


class SelfRepairWorker:
    def __init__(self,store,project,chat,root,model=None,admission=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.model,self.admission=model,admission if admission is not None else Lock()
        self.archive=Path(__file__).parents[1]
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-self-repair')

    def enqueue(self,request):
        match=REPAIR.fullmatch(request.strip())
        upgrade=UPGRADE.fullmatch(request.strip()) if match is None else None
        order=match or upgrade
        if not order:
            return None
        name,version=order.groups()
        if (name.split('.')[0].casefold() in RESERVED or not VERSION.fullmatch(version)):
            return 'Choose a non-reserved trial archive name and valid version. No release was prepared.'
        dest=self.root/name
        if dest.exists() or dest.is_symlink():
            return 'A candidate with that name already exists and will not be overwritten.'
        if not self.archive.is_file() or self.archive.suffix.casefold()!='.pyz':
            return 'Preparing a self-repair trial requires the versioned packaged Cobble app.'
        try:
            token=self.store.register_work(self.project,self.chat,request,1,
                self_repair=(name,version,checked_digest(self.archive),bool(upgrade)))
        except (ValueError,OSError) as error:
            return f'I did not start the Cobble trial: {error}.'
        self.pool.submit(self.build,token)
        if upgrade:
            return Submitted(f'Job #{token} will investigate the supported lattice issue, filter repair proposals and test a separate copy. It will not change your install.',token)
        return Submitted(f'Job #{token} will check Cobble’s dark lattice contrast and prepare a separate trial if needed. It will not install anything.',token)

    def can_continue(self,token):
        order=self.store.self_repair_order(self.project,self.chat,token)
        return order is not None and order['state']=='interrupted'

    def continue_job(self,token):
        if not self.can_continue(token) or not self.store.resolve_interruption(
                self.project,self.chat,token,proceed=True):
            return False
        self.pool.submit(self.build,token)
        return True

    def build(self,token):
        lease=self.store.claim_work(token)
        if not lease:
            return
        done=Event()
        def renew():
            while not done.wait(25):
                if not self.store.heartbeat(token,lease):
                    return
        pulse=Thread(target=renew,daemon=True)
        pulse.start()
        try:
            order=self.store.self_repair_order(self.project,self.chat,token)
            if order is None or checked_digest(self.archive)!=order['baseline_sha256']:
                raise ValueError('The original Cobble package changed; a fresh repair request is needed')
            dest=self.root/order['destination']
            upgrade=bool(order['qualify'])
            pinned=order['candidate_sha256']

            def reopen(exact):
                if checked_digest(dest)!=exact:
                    raise ValueError('The existing trial does not match this job; it was not overwritten')

            if dest.exists() or dest.is_symlink():
                if pinned is None:
                    raise ValueError('The existing trial was not produced by this job and was not overwritten')
                self.store.finish_self_repair(token,lease,pinned,lambda:reopen(pinned))
                return

            def record(digest,report):
                if upgrade:
                    detail=(f'Prepared and tested {dest.name}: {len(report["rejected_proposals"])} proposal(s) rejected; '
                            'separate report and restart checks passed. '
                            +('Native Windows window passed. ' if report['native_window_tested'] else 'Native Windows window untested. ')
                            +f'SHA-256 {digest}. Original install unchanged. Nothing activated.')
                else:
                    detail=(f'Prepared {dest.name}: startup and restored dark lattice contrast changed '
                            f'from {report["before_ratio"]:.2f}:1 to {report["after_ratio"]:.2f}:1. '
                            f'SHA-256 {digest}. Not installed or approved. '
                            'Native appearance still needs its separate trial check.')
                if not self.store.pin_self_repair_candidate(token,lease,digest,detail):
                    raise ValueError('The repair no longer owns release publication')
                nonlocal pinned
                pinned=digest

            def publish(write):
                def link_and_reopen():
                    write()
                    reopen(pinned)
                return self.store.finish_self_repair(token,lease,pinned,link_and_reopen)

            options={}
            if upgrade:
                from .self_upgrade import choose,qualify
                def propose(before,bg):
                    with self.admission:
                        return choose(self.model,before,bg)
                def check(launcher,stage):
                    if not self.store.heartbeat(token,lease):
                        raise ValueError('Owner stopped this candidate before its runtime check')
                    evidence=qualify(launcher,stage)
                    if not self.store.heartbeat(token,lease):
                        raise ValueError('Owner stopped this candidate while checking its runtime')
                    return evidence
                options.update(select_color=propose,verify_candidate=check)
            prepare(self.archive,dest,order['version'],publish=publish,before_publish=record,
                    expected_baseline=order['baseline_sha256'],**options)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:400],0,lease=lease)
            except RuntimeError:
                pass
        finally:
            done.set()
            pulse.join(1)

    def close(self):
        self.pool.shutdown(wait=True)
