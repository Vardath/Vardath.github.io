"""Policies for long-lived local computation, not network discovery or cleanup."""
import time

# Production has no elapsed-time deadline. Explicit diagnostic callers
# may still supply a finite response limit.
INFERENCE_SECONDS=None
QUEUE_SECONDS=None
CLIENT_SECONDS=None
MAX_DIAGNOSTIC_TIMEOUT=72*3600
CONNECT_SECONDS=10

def local_opener():
    """Bound loopback connection establishment, not a healthy response."""
    import http.client
    from urllib.request import HTTPHandler,ProxyHandler,build_opener
    class LocalConnection(http.client.HTTPConnection):
        def connect(self):
            requested=self.timeout
            if requested is None:self.timeout=CONNECT_SECONDS
            try:super().connect()
            finally:self.timeout=requested
            if requested is None:self.sock.settimeout(None)
    class LocalHandler(HTTPHandler):
        def http_open(self,req):
            return self.do_open(LocalConnection,req)
    return build_opener(ProxyHandler({}),LocalHandler())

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


def supervised_response(call,alive,*,poll=1,watch_factory=ActivityWatch):
    """Native response without a wall-clock deadline; abort an inactive
    native job before its slot can be reused. Test adapters without native
    accounting retain the direct request path.
    """
    import threading
    from .triad_errors import WorkerFailure
    if not callable(getattr(alive,'activity',None)):
        return call()
    completed=threading.Event()
    outcome=[]
    def receive():
        try:outcome.append((True,call()))
        except BaseException as exc:outcome.append((False,exc))
        finally:completed.set()
    watch=watch_factory(alive)
    thread=threading.Thread(target=receive,name='native-response',daemon=True)
    thread.start()
    while not completed.wait(poll):
        if not alive():
            raise WorkerFailure('worker_exit','Native process exited while awaiting its reply')
        try:watch.check('Native inference')
        except TimeoutError:
            # Closing the HTTP request alone would leave an in-flight model
            # request running. Terminate its private job, then allow the
            # existing broker recovery supervisor to restore the role.
            alive.abort()
            raise WorkerFailure('worker_exit','Inactive native worker terminated for supervised recovery') from None
    ok,value=outcome[0]
    if not ok:raise value
    return value
