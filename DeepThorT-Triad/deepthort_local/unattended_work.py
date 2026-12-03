"""Policies for long-lived local computation, not network discovery or cleanup."""
import time

# Finite call leases allow recovery from a hung native library even though
# productive projects may run indefinitely over many successive calls.
INFERENCE_SECONDS=24*3600
QUEUE_SECONDS=12*3600
CLIENT_SECONDS=72*3600
STARTUP_SECONDS=3600
STALL_SECONDS=1800

class ActivityWatch:
    """Watch cumulative native job CPU/I/O activity, not total wall duration.

    OS accounting is a liveness heuristic, not proof of semantic progress.
    Cancellation, process exit and real resource limits remain authoritative.
    """
    def __init__(self,alive,*,idle=STALL_SECONDS,clock=time.monotonic,interval=5):
        self.activity=getattr(alive,'activity',None)
        self.clock=clock;self.idle=idle;self.interval=interval
        self.last=clock();self.next=self.last;self.previous=None
    def check(self,label):
        now=self.clock()
        if now<self.next:return
        self.next=now+self.interval
        # Test adapters and older callers need not provide native accounting.
        if self.activity is None:return
        sample=self.activity()
        if sample is not None and sample!=self.previous:
            self.previous=sample;self.last=now
        if now-self.last>=self.idle:
            raise TimeoutError(label+' made no observed native CPU/I/O progress for '+str(self.idle)+' seconds')
