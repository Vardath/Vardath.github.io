"""Bounded per-role inference inboxes and priority ordering for protected serial mode.

Role inboxes schedule actual in-flight inference calls, not project authority.
Durable projects remain in the existing JobStore and TaskGraphStore.
"""
from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar
import select
import socket
from threading import Condition
from time import monotonic
from .triad_errors import WorkerFailure
from .unattended_work import QUEUE_SECONDS

MAX_WAITING=4
WAIT_SECONDS=QUEUE_SECONDS
SERIAL_PRIORITY={'sentinel':0,'janus':1,'implementation':2,'memory':3,'receptionist':0}
AGING_SECONDS=30

def serial_rank(ticket,now):
    stamp,sequence,role=ticket
    priority=SERIAL_PRIORITY[role]
    # Older work eventually ties highest priority, then FIFO wins.
    return (max(0,priority-int(max(0,now-stamp)//AGING_SECONDS)),sequence)

# Only the authenticated loopback handler binds a connection probe. Direct
# internal/test callers keep the ordinary no-cancellation queue semantics.
_waiter_probe=ContextVar('triad_waiter_probe',default=None)

def peer_disconnected(connection):
    """Non-consuming check after the complete HTTP request body was read.
    The local client keeps its write side open while awaiting the reply.
    An EOF/reset means this request no longer has a waiting client.
    """
    try:
        readable,_,_=select.select([connection],[],[],0)
        return bool(readable) and connection.recv(1,socket.MSG_PEEK)==b''
    except (ConnectionError,OSError,ValueError):
        return True

@contextmanager
def request_waiter(probe):
    token=_waiter_probe.set(probe)
    try:yield
    finally:_waiter_probe.reset(token)

def check_waiter():
    probe=_waiter_probe.get()
    if probe is not None and probe():
        raise WorkerFailure('transport_error','Request client disconnected before native dispatch')

class RoleInbox:
    def __init__(self,role,*,max_waiting=MAX_WAITING,wait_seconds=WAIT_SECONDS,clock=monotonic,allow_memory_queue=False):
        if role not in {*SERIAL_PRIORITY,'memory'}:raise ValueError('Unknown role inbox')
        self.role=role
        self.allow_memory_queue=allow_memory_queue
        self.max_waiting=max_waiting
        self.wait_seconds=wait_seconds
        self.clock=clock
        self.cv=Condition()
        self.queue=deque()
        self.active=False

    def locked(self):
        with self.cv:return self.active

    def waiting(self):
        with self.cv:return len(self.queue)

    def __enter__(self):
        with self.cv:
            check_waiter()
            # A single-worker broker opts in to the bounded FIFO for both scopes.
            if self.role=='memory' and not self.allow_memory_queue and (self.active or self.queue):
                raise WorkerFailure('worker_busy','Memory observer already has an active recall')
            if not self.active and not self.queue:
                self.active=True
                return self
            if len(self.queue)>=self.max_waiting:
                raise WorkerFailure('worker_busy','Role inference inbox full; reschedule the task')
            ticket=object()
            self.queue.append(ticket)
            deadline=None if self.wait_seconds is None else self.clock()+self.wait_seconds
            try:
                while self.active or self.queue[0] is not ticket:
                    check_waiter()
                    if deadline is None:self.cv.wait(.5)
                    else:
                        remaining=deadline-self.clock()
                        if remaining<=0:
                            raise WorkerFailure('worker_busy','Role inbox wait expired; reschedule the task')
                        self.cv.wait(min(remaining,.5))
                check_waiter()
                self.queue.popleft()
                self.active=True
                return self
            except BaseException:
                if ticket in self.queue:self.queue.remove(ticket)
                self.cv.notify_all()
                raise

    def __exit__(self,*_):
        with self.cv:
            self.active=False
            self.cv.notify_all()
