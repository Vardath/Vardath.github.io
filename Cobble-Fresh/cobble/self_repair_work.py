"""A chat job can repair a known visual deficiency in a separate candidate only."""
from concurrent.futures import ThreadPoolExecutor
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
        token=self.store.register_work(self.project,self.chat,request,1)
        self.pool.submit(self.build,token,dest,version,upgrade=bool(upgrade))
        if upgrade:
            return Submitted(f'Job #{token} will investigate the supported lattice issue, filter repair proposals and test a separate copy. It will not change your install.',token)
        return Submitted(f'Job #{token} will check Cobble’s dark lattice contrast and prepare a separate trial if needed. It will not install anything.',token)

    def build(self,token,dest,version,*,upgrade=False):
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
            result=prepare(self.archive,dest,version,publish=lambda write:self.store.publish_work(token,lease,write),**options)
            description=(f'Prepared {dest.name}: startup and restored dark lattice contrast changed '
                         f'from {result["before_ratio"]:.2f}:1 to {result["after_ratio"]:.2f}:1. '
                         f'SHA-256 {result["archive_sha256"]}. Not installed or approved. '
                         'Native appearance still needs its separate trial check.')
            if upgrade:
                description=(f'Prepared and tested {dest.name}: {len(result["rejected_proposals"])} proposal(s) rejected; '
                             f'separate report and restart checks passed. '
                             +('Native Windows window passed. ' if result['native_window_tested'] else 'Native Windows window untested. ')
                             +f'SHA-256 {result["archive_sha256"]}. Original install unchanged. Nothing activated.')
            self.store.progress(token,'running','waiting_verification',description,1,lease=lease)
            # A reviewed, inert archive is the requested job output; trial installation is another action.
            self.store.progress(token,'waiting_verification','complete',description,1)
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
