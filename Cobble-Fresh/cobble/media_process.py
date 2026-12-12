"""Run a known local media tool only while its job still owns the lease."""
from subprocess import PIPE, CalledProcessError, CompletedProcess, Popen, TimeoutExpired, run
from time import monotonic


def run_media(args, *, cwd, keep_running=None, timeout=None, check=False):
    if keep_running is None:
        return run(args,cwd=cwd,capture_output=True,text=True,errors='replace',timeout=timeout,check=check)
    def verify():
        if not keep_running():
            raise RuntimeError('This media job no longer owns the worker lease')
    verify()
    deadline=None if timeout is None else monotonic()+timeout
    with Popen(args,cwd=cwd,stdout=PIPE,stderr=PIPE,text=True,errors='replace') as child:
        try:
            while True:
                verify()
                remaining=None if deadline is None else deadline-monotonic()
                if remaining is not None and remaining<=0:
                    raise TimeoutExpired(args,timeout)
                try:
                    out,err=child.communicate(timeout=.35 if remaining is None else min(.35,remaining))
                    break
                except TimeoutExpired:
                    pass
            verify()
        except BaseException:
            if child.poll() is None:
                child.kill()
            child.communicate()
            raise
        if check and child.returncode:
            raise CalledProcessError(child.returncode,args,output=out,stderr=err)
        return CompletedProcess(args,child.returncode,out,err)
