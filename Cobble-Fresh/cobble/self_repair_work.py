"""A chat job can repair a known visual deficiency in a separate candidate only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import re

from .theme_repair import VERSION, prepare
from .work_receipt import Submitted


REPAIR=re.compile(
    r"""(?ix)(?:please\ )?prepare\ (?:a\ )?(?:separate\ )?trial\ to\ fix\ cobble(?:'s|’s)
        \ dark\ lattice\ contrast\ as\ ["']?([a-z][a-z0-9_-]{0,39}\.zip)["']?
        \ (?:at\ )?version\ ([0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+)?)[.!]?""")
RESERVED={'con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}


class SelfRepairWorker:
    def __init__(self,store,project,chat,root):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.archive=Path(__file__).parents[1]
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-self-repair')

    def enqueue(self,request):
        match=REPAIR.fullmatch(request.strip())
        if not match:
            return None
        name,version=match.groups()
        if (name.split('.')[0].casefold() in RESERVED or not VERSION.fullmatch(version)):
            return 'Choose a non-reserved trial archive name and valid version. No release was prepared.'
        dest=self.root/name
        if dest.exists() or dest.is_symlink():
            return 'A candidate with that name already exists and will not be overwritten.'
        if not self.archive.is_file() or self.archive.suffix.casefold()!='.pyz':
            return 'Preparing a self-repair trial requires the versioned packaged Cobble app.'
        token=self.store.register_work(self.project,self.chat,request,1)
        self.pool.submit(self.build,token,dest,version)
        return Submitted(f'Job #{token} will check Cobble’s dark lattice contrast and prepare a separate trial if needed. It will not install anything.',token)

    def build(self,token,dest,version):
        lease=self.store.claim_work(token)
        if not lease:
            return
        try:
            result=prepare(self.archive,dest,version,publish=lambda write:self.store.publish_work(token,lease,write))
            description=(f'Prepared {dest.name}: startup and restored dark lattice contrast changed '
                         f'from {result["before_ratio"]:.2f}:1 to {result["after_ratio"]:.2f}:1. '
                         f'SHA-256 {result["archive_sha256"]}. Not installed or approved. '
                         'Native appearance still needs its separate trial check.')
            self.store.progress(token,'running','waiting_verification',description,1,lease=lease)
            # A reviewed, inert archive is the requested job output; trial installation is another action.
            self.store.progress(token,'waiting_verification','complete',description,1)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:400],0,lease=lease)
            except RuntimeError:
                pass

    def close(self):
        self.pool.shutdown(wait=True)
