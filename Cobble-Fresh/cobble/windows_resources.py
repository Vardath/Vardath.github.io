"""Native Windows aggregate resource policy; never infer enforcement on Linux."""
from dataclasses import dataclass
import ctypes as c
import mmap
import ntpath
import sys

CPU_INFO=15
EXTENDED_INFO=9
CPU_ENABLE=0x1
CPU_HARD_CAP=0x4
JOB_COMMIT_LIMIT=0x200
DWORD=c.c_uint32
BOOL=c.c_int32
LARGE=c.c_int64
SIZE=c.c_size_t
UPTR=c.c_size_t
HANDLE=c.c_void_p


class CpuRate(c.Structure):
    _fields_=[('control_flags',DWORD),('cpu_rate',DWORD)]


class BasicLimits(c.Structure):
    _fields_=[('process_time',LARGE),('job_time',LARGE),('flags',DWORD),
              ('minimum_working_set',SIZE),('maximum_working_set',SIZE),('active_process_limit',DWORD),
              ('affinity',UPTR),('priority',DWORD),('scheduling_class',DWORD)]


class IoCounters(c.Structure):
    _fields_=[(name,c.c_uint64) for name in (
        'read_operations','write_operations','other_operations','read_bytes','write_bytes','other_bytes')]


class ExtendedLimits(c.Structure):
    _fields_=[('basic',BasicLimits),('io',IoCounters),('process_commit_limit',SIZE),
              ('job_commit_limit',SIZE),('peak_process_commit',SIZE),('peak_job_commit',SIZE)]


@dataclass(frozen=True)
class ResourcePolicy:
    cpu_percent:int=40
    commit_percent:int=90

    def limits(self, installed_bytes):
        if (type(self.cpu_percent) is not int or type(self.commit_percent) is not int or
                not 1<=self.cpu_percent<=100 or not 1<=self.commit_percent<=100
                or type(installed_bytes) is not int or installed_bytes<1):
            raise ValueError('The configured policy and installed RAM must be positive')
        total=installed_bytes*self.commit_percent//100
        if total<1 or total>(1<<(8*c.sizeof(SIZE)))-1:
            raise ValueError('Commit limit is not representable by this process')
        return self.cpu_percent*100,total


def bind(kernel,name,args,returns):
    fn=getattr(kernel,name)
    fn.argtypes=args
    fn.restype=returns
    return fn


class WindowsResourceJob:
    def __init__(self,kernel,handle,cpu,commit,physical):
        self._kernel,self._handle=kernel,handle
        self.cpu_rate,self.commit_bytes,self.installed_bytes=cpu,commit,physical
        self.active_cpu_rate=cpu

    def snapshot(self):
        if not self._handle:
            raise RuntimeError('Resource handle is closed')
        query=bind(self._kernel,'QueryInformationJobObject',
                   [HANDLE,DWORD,c.c_void_p,DWORD,c.POINTER(DWORD)],BOOL)
        cpu,limits=CpuRate(),ExtendedLimits()
        for index,item in ((CPU_INFO,cpu),(EXTENDED_INFO,limits)):
            if not query(self._handle,index,c.byref(item),c.sizeof(item),None):
                raise OSError(f'QueryInformationJobObject({index}) failed: {c.WinError(c.get_last_error())}')
        return {'cpu_percent':cpu.cpu_rate/100,'cpu_hard_cap':bool(cpu.control_flags&CPU_HARD_CAP),
                'job_commit_bytes':int(limits.job_commit_limit),'installed_physical_bytes':self.installed_bytes,
                'job_commit_cap':bool(limits.basic.flags&JOB_COMMIT_LIMIT),
                'peak_job_commit_bytes':int(limits.peak_job_commit)}

    def set_gaming_mode(self, enabled):
        if type(enabled) is not bool or not self._handle:
            raise ValueError('Gaming mode requires a live Windows job and a boolean choice')
        rate=min(1200,self.cpu_rate) if enabled else self.cpu_rate
        if rate==self.active_cpu_rate:
            return self.snapshot()
        before=self.active_cpu_rate
        apply_rate=bind(self._kernel,'SetInformationJobObject',
                        [HANDLE,DWORD,c.c_void_p,DWORD],BOOL)
        def apply(value):
            limit=CpuRate(CPU_ENABLE|CPU_HARD_CAP,value)
            if not apply_rate(self._handle,CPU_INFO,c.byref(limit),c.sizeof(limit)):
                raise OSError(f'Could not set the aggregate Windows CPU limit: {c.WinError(c.get_last_error())}')
        apply(rate)
        try:
            status=self.snapshot()
            if (status['cpu_percent']*100 != rate or not status['cpu_hard_cap'] or
                    not status['job_commit_cap'] or status['job_commit_bytes']!=self.commit_bytes):
                raise OSError('Windows did not confirm the selected gaming resource limits')
        except (OSError,RuntimeError):
            apply(before)
            raise
        self.active_cpu_rate=rate
        return status

    def close(self):
        if self._handle:
            bind(self._kernel,'CloseHandle',[HANDLE],BOOL)(self._handle)
            self._handle=None


def cap_current_windows_process(policy=ResourcePolicy()):
    if sys.platform!='win32':
        raise OSError('Native Windows Job Objects cannot be verified on this platform')
    kernel=c.WinDLL('kernel32',use_last_error=True)
    installed=bind(kernel,'GetPhysicallyInstalledSystemMemory',[c.POINTER(c.c_uint64)],BOOL)
    kib=c.c_uint64()
    if not installed(c.byref(kib)) or not kib.value:
        raise OSError(f'GetPhysicallyInstalledSystemMemory failed: {c.get_last_error()}')
    physical=kib.value*1024
    cpu,commit=policy.limits(physical)
    # Windows enforces committed memory in pages. Round down so the
    # kernel's page granularity never raises the configured ceiling.
    commit=(commit//mmap.PAGESIZE)*mmap.PAGESIZE
    if commit<1:
        raise ValueError('The Windows commit cap is smaller than one page')
    create=bind(kernel,'CreateJobObjectW',[c.c_void_p,c.c_wchar_p],HANDLE)
    handle=create(None,None)
    if not handle:
        raise OSError(f'CreateJobObjectW failed: {c.WinError(c.get_last_error())}')
    job=WindowsResourceJob(kernel,handle,cpu,commit,physical)
    try:
        set_info=bind(kernel,'SetInformationJobObject',[HANDLE,DWORD,c.c_void_p,DWORD],BOOL)
        cpu_limit=CpuRate(CPU_ENABLE|CPU_HARD_CAP,cpu)
        ext=ExtendedLimits()
        ext.basic.flags=JOB_COMMIT_LIMIT
        ext.job_commit_limit=commit
        for cls,info in ((CPU_INFO,cpu_limit),(EXTENDED_INFO,ext)):
            if not set_info(handle,cls,c.byref(info),c.sizeof(info)):
                raise OSError(f'SetInformationJobObject({cls}) failed: {c.WinError(c.get_last_error())}')
        settings=job.snapshot()
        if (not settings['cpu_hard_cap'] or not settings['job_commit_cap']
                or settings['cpu_percent']!=policy.cpu_percent or settings['job_commit_bytes']!=commit):
            raise OSError(f'Windows did not retain the aggregate cap: expected CPU {policy.cpu_percent}% and {commit} bytes; observed {settings!r}')
        current=bind(kernel,'GetCurrentProcess',[],HANDLE)()
        assign=bind(kernel,'AssignProcessToJobObject',[HANDLE,HANDLE],BOOL)
        if not assign(handle,current):
            raise OSError(f'AssignProcessToJobObject failed: {c.WinError(c.get_last_error())}')
        in_job=bind(kernel,'IsProcessInJob',[HANDLE,HANDLE,c.POINTER(BOOL)],BOOL)
        member=BOOL()
        if not in_job(current,handle,c.byref(member)) or not member.value:
            raise OSError('Windows did not confirm membership in the capped job')
        return job
    except BaseException:
        job.close()
        raise


def selected_game_window(executable_keys):
    """Match a visible or minimized top-level window in this desktop session.

    Window titles, process arguments and identities of nonmatches are not kept.
    Return None for unavailable observation rather than undoing an active cap.
    """
    if not executable_keys:
        return False
    if sys.platform!='win32':
        return None
    kernel=c.WinDLL('kernel32',use_last_error=True)
    user=c.WinDLL('user32',use_last_error=True)
    get_pid=bind(user,'GetWindowThreadProcessId',[HANDLE,c.POINTER(DWORD)],DWORD)
    visible=bind(user,'IsWindowVisible',[HANDLE],BOOL)
    minimized=bind(user,'IsIconic',[HANDLE],BOOL)
    open_process=bind(kernel,'OpenProcess',[DWORD,BOOL,DWORD],HANDLE)
    query=bind(kernel,'QueryFullProcessImageNameW',[HANDLE,DWORD,c.POINTER(c.c_wchar),c.POINTER(DWORD)],BOOL)
    close=bind(kernel,'CloseHandle',[HANDLE],BOOL)
    callback_type=c.WINFUNCTYPE(BOOL,HANDLE,c.c_ssize_t)
    enumerate_windows=bind(user,'EnumWindows',[callback_type,c.c_ssize_t],BOOL)
    visited=set()
    found=False
    names=c.create_unicode_buffer(32768)
    @callback_type
    def examine(handle,_):
        nonlocal found
        if not (visible(handle) or minimized(handle)):
            return 1
        pid=DWORD()
        if not get_pid(handle,c.byref(pid)) or not pid.value or pid.value in visited:
            return 1
        visited.add(pid.value)
        process=open_process(0x1000,False,pid.value)
        if not process:
            return 1
        try:
            count=DWORD(len(names))
            if query(process,0,names,c.byref(count)):
                value=ntpath.normcase(ntpath.normpath(names.value))
                if value in executable_keys:
                    found=True
                    return 0
        finally:
            close(process)
        return 1
    complete=enumerate_windows(examine,0)
    return True if found else False if complete else None
