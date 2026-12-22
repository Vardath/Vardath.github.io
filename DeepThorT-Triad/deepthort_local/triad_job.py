"""Verify inherited Windows cap and enclose all three resident model children."""
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import os
import subprocess
from pathlib import Path
from .win_cpu_cap import (MAX_CPU_PERCENT,MAX_RAM_PERCENT,MemoryStatus,CpuRate,ExtendedLimitInfo,StartupInfo,ProcessInfo,
    CPU_RATE_CONTROL_ENABLE,CPU_RATE_CONTROL_HARD_CAP,JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    JOB_OBJECT_LIMIT_JOB_MEMORY,JobObjectExtendedLimitInformation,JobObjectCpuRateControlInformation,
    CREATE_SUSPENDED,CREATE_NO_WINDOW,IDLE_PRIORITY_CLASS)

def kernel():
    if os.name!='nt':raise RuntimeError('Windows hard cap required')
    return ctypes.WinDLL('kernel32',use_last_error=True)
def fn(k,name,args,result):
    f=getattr(k,name);f.argtypes=args;f.restype=result;return f
def check(ok,label):
    if not ok:raise OSError(ctypes.get_last_error(),label+' failed; no uncapped launch')
def in_job(k,process,job):
    member=wintypes.BOOL()
    check(fn(k,'IsProcessInJob',[wintypes.HANDLE,wintypes.HANDLE,ctypes.POINTER(wintypes.BOOL)],wintypes.BOOL)(
        process,job,ctypes.byref(member)),'Process job membership')
    return bool(member.value)

def verify_root_cap(*,include_cpu=False):
    k=kernel()
    import re
    name=os.environ.get('DEEPTHORT_TRIAD_ROOT_JOB','')
    if not re.fullmatch(r'Local\\DeepThorT-Triad-[0-9a-f]{48}',name):
        raise RuntimeError('Named shared Triad Job Object missing; restart with START TRIAD.cmd')
    H=wintypes.HANDLE
    open_job=fn(k,'OpenJobObjectW',[wintypes.DWORD,wintypes.BOOL,wintypes.LPCWSTR],H)
    close=fn(k,'CloseHandle',[H],wintypes.BOOL)
    job=open_job(0x0004,False,name)  # JOB_OBJECT_QUERY only
    check(job,'Open shared root Job Object')
    try:
        current=fn(k,'GetCurrentProcess',[],H)()
        if not in_job(k,current,job):raise RuntimeError('Process is outside the shared Triad job')
        query=fn(k,'QueryInformationJobObject',[H,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD,ctypes.c_void_p],wintypes.BOOL)
        limits=ExtendedLimitInfo();cpu=CpuRate();mem=MemoryStatus();mem.dwLength=ctypes.sizeof(mem)
        check(fn(k,'GlobalMemoryStatusEx',[ctypes.POINTER(MemoryStatus)],wintypes.BOOL)(ctypes.byref(mem)),'Memory inspection')
        check(query(job,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits),None),'Inherited job limits')
        check(query(job,JobObjectCpuRateControlInformation,ctypes.byref(cpu),ctypes.sizeof(cpu),None),'Inherited CPU cap')
        required=CPU_RATE_CONTROL_ENABLE|CPU_RATE_CONTROL_HARD_CAP
        if ((cpu.ControlFlags&required)!=required or not 1<=cpu.CpuRate<=MAX_CPU_PERCENT*100
                or not limits.BasicLimitInformation.LimitFlags&JOB_OBJECT_LIMIT_JOB_MEMORY
                or not 0<limits.JobMemoryLimit<=mem.ullTotalPhys*MAX_RAM_PERCENT//100
                or not limits.BasicLimitInformation.LimitFlags&JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE):
            raise RuntimeError('Inherited job is not the required CPU/commit cap')
        sample=(int(limits.JobMemoryLimit),int(mem.ullAvailPhys),int(mem.ullTotalPhys))
        return (*sample,int(cpu.CpuRate)) if include_cpu else sample
    finally:close(job)
def effective_admission_sample():
    from .resource_policy import admission_budget
    return admission_budget(*verify_root_cap(include_cpu=True))

# Windows JobObjectMemoryUsageInformation (28), as used by Microsoft's
# hcsshim Windows job accounting. Older/unavailable implementations retain
# the conservative historical-peak admission fallback.
class JobMemoryUsage(ctypes.Structure):
    _fields_=[('JobMemory',ctypes.c_uint64),('PeakJobMemoryUsed',ctypes.c_uint64)]

def admission_commit(query,job,peak):
    """Current job commit if the kernel supplies a consistent measurement."""
    usage=JobMemoryUsage()
    try:
        ok=query(job,28,ctypes.byref(usage),ctypes.sizeof(usage),None)
        current=int(usage.JobMemory)
        observed_peak=int(usage.PeakJobMemoryUsed)
        if ok and 0<current<=observed_peak:
            return current,'current'
    except (OSError,ValueError,TypeError):
        pass
    return int(peak),'peak_fallback'

def observe_held_job_commit(query,job):
    """Read numeric limits from an already-held Windows job; never expose handles."""
    info=ExtendedLimitInfo()
    if not job or not query(job,JobObjectExtendedLimitInformation,ctypes.byref(info),ctypes.sizeof(info),None):
        return None
    cap,peak=int(info.JobMemoryLimit),int(info.PeakJobMemoryUsed)
    if not 0<cap or not 0<peak:
        return None
    current,basis=admission_commit(query,job,peak)
    if current>peak:
        # An allocation advanced the peak during the second call; don't
        # present inconsistent samples as one atomic measurement.
        return None
    sample={'cap_bytes':cap,'peak_bytes':peak,'commit_bytes':current,'commit_basis':basis}
    # Numeric kernel diagnostic only. A peak above the configured cap may
    # reflect an allocation attempt charged before rejection. Do not hide
    # this evidence or use it to permit another allocation.
    if peak>cap:sample['peak_over_cap']=True
    if current>cap:sample['commit_over_cap']=True
    return sample


CONTROL_RESERVE_BYTES=1024**3

def worker_budget(root_limit):
    if type(root_limit) is not int or root_limit<=CONTROL_RESERVE_BYTES:
        raise RuntimeError('Insufficient shared commit allowance for protected model workers')
    return root_limit-CONTROL_RESERVE_BYTES

@contextmanager
def model_group():
    """Nested aggregate worker commit cap, leaving room for desktop/broker.

    The group is not a separate CPU budget. Every member remains in the
    shared fixed desktop CPU / up to 90% RAM-sized commit root job, and individual cleanup jobs remain nested below it.
    """
    root_limit,_,_=verify_root_cap()
    budget=worker_budget(root_limit)
    k=kernel();H=wintypes.HANDLE;D=wintypes.DWORD;P=ctypes.c_void_p
    create=fn(k,'CreateJobObjectW',[P,wintypes.LPCWSTR],H)
    setinfo=fn(k,'SetInformationJobObject',[H,ctypes.c_int,P,D],wintypes.BOOL)
    query=fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)
    close=fn(k,'CloseHandle',[H],wintypes.BOOL)
    group=create(None,None);check(group,'Create shared model-memory group')
    try:
        limits=ExtendedLimitInfo()
        limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE|JOB_OBJECT_LIMIT_JOB_MEMORY
        limits.JobMemoryLimit=budget
        check(setinfo(group,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits)),'Set aggregate model-memory cap')
        readback=ExtendedLimitInfo()
        check(query(group,JobObjectExtendedLimitInformation,ctypes.byref(readback),ctypes.sizeof(readback),None),'Read model-memory cap')
        if readback.JobMemoryLimit!=budget or (readback.BasicLimitInformation.LimitFlags&limits.BasicLimitInformation.LimitFlags)!=limits.BasicLimitInformation.LimitFlags:
            raise RuntimeError('Model-memory cap readback failed')
        print(f'Protected worker group: {budget/2**30:.2f} GiB; control reserve {CONTROL_RESERVE_BYTES/2**30:.2f} GiB',flush=True)
        yield group,budget
    finally:close(group)

MEMORY_SPECIALIST_LIMIT=3*1024**3
RECEPTIONIST_LIMIT=5*1024**3

def dedicated_worker_limit(role):
    if role=='memory':return MEMORY_SPECIALIST_LIMIT
    if role=='receptionist':return RECEPTIONIST_LIMIT
    raise ValueError('No dedicated allocation for this worker')


def validate_child_memory_limit(limit,*,specialist_role=None):
    ceiling=dedicated_worker_limit(specialist_role) if specialist_role is not None else 512*1024**2
    if type(limit) is not int or not 1<=limit<=ceiling:
        raise ValueError('Invalid auxiliary child memory limit')


def memory_specialist_fits(cap,available,total,peak):
    # A worker's maximum allocation is not its required allocation.
    # Attempt native allocation with remaining job commit, regardless of free RAM.
    return 0<peak<cap

def observe_root_commit():
    """Read-only bounded accounting; current and historical peak are distinct."""
    k=kernel();H=wintypes.HANDLE;D=wintypes.DWORD;P=ctypes.c_void_p
    close=fn(k,'CloseHandle',[H],wintypes.BOOL)
    name=os.environ['DEEPTHORT_TRIAD_ROOT_JOB']
    root=fn(k,'OpenJobObjectW',[D,wintypes.BOOL,wintypes.LPCWSTR],H)(0x0004,False,name)
    check(root,'Open root for commit observation')
    try:
        limits=ExtendedLimitInfo()
        query=fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)
        check(query(root,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits),None),
              'Read root commit limits')
        commit,source=admission_commit(query,root,int(limits.PeakJobMemoryUsed))
        return {'cap_bytes':int(limits.JobMemoryLimit),'commit_bytes':commit,
                'commit_basis':source,'peak_bytes':int(limits.PeakJobMemoryUsed)}
    finally:close(root)


def memory_specialist_admission():
    cap,available,total=effective_admission_sample()
    k=kernel();H=wintypes.HANDLE;D=wintypes.DWORD;P=ctypes.c_void_p
    close=fn(k,'CloseHandle',[H],wintypes.BOOL)
    root=fn(k,'OpenJobObjectW',[D,wintypes.BOOL,wintypes.LPCWSTR],H)(
        0x0004,False,os.environ['DEEPTHORT_TRIAD_ROOT_JOB'])
    check(root,'Open root for memory specialist admission')
    try:
        limits=ExtendedLimitInfo()
        query=fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)
        check(query(root,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits),None),
            'Read root commit peak')
        commit,source=admission_commit(query,root,int(limits.PeakJobMemoryUsed))
        # Historical peak is not current usage and cannot justify blocking a retry.
        if source=='current' and not memory_specialist_fits(cap,available,total,commit):
            raise RuntimeError(f'Insufficient measured headroom for independent memory model: cap {cap/2**30:.2f} GiB; {source} commit {commit/2**30:.2f} GiB; physical free {available/2**30:.2f} GiB; no remaining job commit')
    finally:close(root)

def isolated_env(cwd,environ=None):
    """Explicit allowlist for fixed auxiliary workers; not an access sandbox."""
    environ=os.environ if environ is None else environ
    root=environ.get('SystemRoot') or environ.get('SYSTEMROOT')
    if not isinstance(root,str) or not root or '\0' in root:
        raise ValueError('Windows SystemRoot unavailable')
    cwd=str(Path(cwd).resolve(strict=True))
    return {'SystemRoot':root,'WINDIR':root,'TEMP':cwd,'TMP':cwd,
            'USERPROFILE':cwd,'PATH':str(Path(root)/'System32')}

@contextmanager
def child_server(command,cwd,log_path,*,group=None,memory_limit=None,memory_specialist=False,process_limit=None,clean_environment=False):
    verify_root_cap()
    if process_limit is not None and (type(process_limit) is not int or process_limit!=1 or group is not None or memory_specialist):
        raise ValueError('Only single-process auxiliary isolation is supported')
    if type(clean_environment) is not bool or (clean_environment and (process_limit!=1 or memory_limit is None or group is not None or memory_specialist)):
        raise ValueError('Clean environment requires a bounded single-process auxiliary job')
    if memory_specialist:
        from .triad_profiles import ROOT,runtime_path
        # Only these fixed native roles receive the existing specialist cap.
        # Keep the interpreter/script identity, parent group and cap checks.
        if (memory_limit is not None or group is None or len(command) not in (6,7)
                or command[:3]!=[str(runtime_path()),'-I',str(ROOT/'triad_openvino_worker.py')]
                or command[3] not in ('memory','receptionist')):
            raise ValueError('Dedicated memory cap is restricted to the fixed supervised worker')
        if len(command)==7:
            from .kv_cache_policy import valid_context
            if not command[6].isdigit() or not valid_context(command[3],int(command[6])):
                raise ValueError('Invalid dedicated memory cache profile')
        # The heavier pinned front model needs its own allowance inside
        # the unchanged shared CPU/commit limits. Do not raise memory's cap.
        memory_limit=dedicated_worker_limit(command[3])
    import msvcrt
    log_path=Path(log_path)
    log_path.parent.mkdir(parents=True,exist_ok=True)
    if log_path.is_file():
        # Preserve one previous bounded native log across automatic restart.
        try:os.replace(log_path,log_path.with_suffix('.previous.log'))
        except OSError:pass
    k=kernel();H=wintypes.HANDLE;D=wintypes.DWORD;P=ctypes.c_void_p
    create_job=fn(k,'CreateJobObjectW',[P,wintypes.LPCWSTR],H)
    set_job=fn(k,'SetInformationJobObject',[H,ctypes.c_int,P,D],wintypes.BOOL)
    create=fn(k,'CreateProcessW',[wintypes.LPCWSTR,wintypes.LPWSTR,P,P,wintypes.BOOL,D,P,wintypes.LPCWSTR,ctypes.POINTER(StartupInfo),ctypes.POINTER(ProcessInfo)],wintypes.BOOL)
    resume=fn(k,'ResumeThread',[H],D)
    wait=fn(k,'WaitForSingleObject',[H,D],D)
    kill=fn(k,'TerminateProcess',[H,wintypes.UINT],wintypes.BOOL)
    exit_code=fn(k,'GetExitCodeProcess',[H,ctypes.POINTER(D)],wintypes.BOOL)
    close=fn(k,'CloseHandle',[H],wintypes.BOOL)
    job=create_job(None,None);check(job,'Create nested cleanup job')
    proc=ProcessInfo();launched=False;assigned=False
    def terminate_and_wait():
        """Retain process handles until Windows signals exit, including descendants."""
        import time
        deadline = time.monotonic() + 15
        query = fn(k, 'QueryInformationJobObject', [H, ctypes.c_int, P, D, P], wintypes.BOOL)
        open_process = fn(k, 'OpenProcess', [D, wintypes.BOOL, D], H)
        terminate = fn(k, 'TerminateJobObject', [H, wintypes.UINT], wintypes.BOOL)

        def members():
            capacity = 16
            while True:
                if time.monotonic() >= deadline:
                    raise RuntimeError('Timed out enumerating the nested worker job')
                class ProcessIds(ctypes.Structure):
                    _fields_ = [('assigned', D), ('listed', D), ('ids', ctypes.c_size_t * capacity)]
                result = ProcessIds()
                if query(job, 3, ctypes.byref(result), ctypes.sizeof(result), None):
                    return list(result.ids[:result.listed])
                if ctypes.get_last_error() != 234:  # ERROR_MORE_DATA
                    check(False, 'Read nested worker process list')
                capacity = max(capacity * 2, result.assigned)

        handles = []
        try:
            for child_pid in members():
                handle = open_process(0x00100400, False, child_pid)  # SYNCHRONIZE | PROCESS_QUERY_INFORMATION
                if not handle:
                    if ctypes.get_last_error() == 87:  # PID already exited
                        continue
                    check(False, 'Open nested worker for exit confirmation')
                handles.append(handle)
                if not in_job(k, handle, job):
                    # A PID may have been recycled since the job snapshot.
                    handles.pop()
                    close(handle)
            # Terminate the entire job, including children created during enumeration.
            check(terminate(job, 1), 'Terminate nested cleanup job')
            for handle in handles:
                remaining = max(0, int((deadline - time.monotonic()) * 1000))
                if wait(handle, remaining) != 0:
                    raise RuntimeError('Nested worker process exit not confirmed')
            while members():
                if time.monotonic() >= deadline:
                    raise RuntimeError('Nested cleanup job still has active processes')
                time.sleep(.02)
        finally:
            for handle in handles:
                close(handle)

    try:
        limits=ExtendedLimitInfo()
        limits.BasicLimitInformation.LimitFlags=JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if memory_limit is not None:
            validate_child_memory_limit(memory_limit,specialist_role=command[3] if memory_specialist else None)
            limits.BasicLimitInformation.LimitFlags|=JOB_OBJECT_LIMIT_JOB_MEMORY
            limits.JobMemoryLimit=memory_limit
        if process_limit is not None:
            limits.BasicLimitInformation.LimitFlags|=0x00000008  # JOB_OBJECT_LIMIT_ACTIVE_PROCESS
            limits.BasicLimitInformation.ActiveProcessLimit=process_limit
        check(set_job(job,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits)),'Set cleanup policy')
        if memory_limit is not None or process_limit is not None:
            observed=ExtendedLimitInfo()
            check(fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)(
                job,JobObjectExtendedLimitInformation,ctypes.byref(observed),ctypes.sizeof(observed),None),'Read auxiliary memory limit')
            if ((memory_limit is not None and observed.JobMemoryLimit!=memory_limit) or
                (process_limit is not None and observed.BasicLimitInformation.ActiveProcessLimit!=process_limit) or
                observed.BasicLimitInformation.LimitFlags&limits.BasicLimitInformation.LimitFlags!=limits.BasicLimitInformation.LimitFlags):
                raise RuntimeError('Auxiliary job limits did not match')
        class StartupInfoEx(ctypes.Structure):
            _fields_=[('StartupInfo',StartupInfo),('lpAttributeList',P)]
        extended=StartupInfoEx();si=extended.StartupInfo;si.cb=ctypes.sizeof(extended)
        cmd=ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
        env_buffer=None
        flags=CREATE_SUSPENDED|CREATE_NO_WINDOW|IDLE_PRIORITY_CLASS|0x00080000  # EXTENDED_STARTUPINFO_PRESENT
        if clean_environment:
            env=isolated_env(cwd)
            env_buffer=ctypes.create_unicode_buffer('\0'.join(k+'='+v for k,v in sorted(env.items(),key=lambda x:x[0].upper()))+'\0\0')
            flags|=0x00000400  # CREATE_UNICODE_ENVIRONMENT
        # CREATE_NO_WINDOW must not leave C/C++ stdout and stderr invalid.
        # Inherit only the explicitly prepared file handles (Python sockets
        # and the cleanup job are non-inheritable). Reset inheritability
        # before resuming the process.
        with log_path.open('wb',buffering=0) as output,open(os.devnull,'rb',buffering=0) as input_file:
            out=msvcrt.get_osfhandle(output.fileno())
            inp=msvcrt.get_osfhandle(input_file.fileno())
            si.dwFlags=0x100  # STARTF_USESTDHANDLES
            si.hStdInput=inp;si.hStdOutput=out;si.hStdError=out
            # Windows 10+ creation-time job assignment eliminates the
            # separate CreateProcess/AssignProcessToJobObject gap. The
            # inherited root remains in place; group precedes cleanup job.
            initialize=fn(k,'InitializeProcThreadAttributeList',[P,D,D,ctypes.POINTER(ctypes.c_size_t)],wintypes.BOOL)
            update=fn(k,'UpdateProcThreadAttribute',[P,D,ctypes.c_size_t,P,ctypes.c_size_t,P,P],wintypes.BOOL)
            delete=fn(k,'DeleteProcThreadAttributeList',[P],None)
            size=ctypes.c_size_t()
            initialize(None,2,0,ctypes.byref(size))
            if not size.value:raise OSError(ctypes.get_last_error(),'Size startup attributes')
            storage=ctypes.create_string_buffer(size.value)
            attributes=ctypes.cast(storage,P)
            check(initialize(attributes,2,0,ctypes.byref(size)),'Initialize startup attributes')
            extended.lpAttributeList=attributes
            jobs=(H*(2 if group is not None else 1))(*([group,job] if group is not None else [job]))
            handles=(H*2)(out,inp)
            try:
                os.set_handle_inheritable(out,True)
                os.set_handle_inheritable(inp,True)
                check(update(attributes,0,0x0002000D,ctypes.cast(jobs,P),ctypes.sizeof(jobs),None,None),'Set creation-time job list')
                check(update(attributes,0,0x00020002,ctypes.cast(handles,P),ctypes.sizeof(handles),None,None),'Set inherited standard handle list')
                check(create(command[0],cmd,None,None,True,flags,
                             ctypes.cast(env_buffer,P) if env_buffer is not None else None,str(cwd),ctypes.cast(ctypes.byref(extended),ctypes.POINTER(StartupInfo)),ctypes.byref(proc)),'Create suspended model in cleanup jobs')
                launched=True;assigned=True
            finally:
                try:
                    os.set_handle_inheritable(out,False)
                    os.set_handle_inheritable(inp,False)
                finally:delete(attributes)
        if group is not None:
            if not in_job(k,proc.hProcess,group):raise RuntimeError('Model-memory group membership missing')
        if not in_job(k,proc.hProcess,job):raise RuntimeError('Nested cleanup membership missing')
        # Auxiliary and model children must actually inherit the original
        # root job, not simply have a valid cap in the launching process.
        root=fn(k,'OpenJobObjectW',[D,wintypes.BOOL,wintypes.LPCWSTR],H)(
            0x0004,False,os.environ['DEEPTHORT_TRIAD_ROOT_JOB'])
        check(root,'Open inherited shared root')
        try:
            if not in_job(k,proc.hProcess,root):raise RuntimeError('Child is outside shared Triad root job')
        finally:close(root)
        if resume(proc.hThread)==0xFFFFFFFF:raise OSError('Model resume failed')
        def alive():
            result=wait(proc.hProcess,0)
            if result not in (0,258):raise OSError(ctypes.get_last_error(),'Native wait failed')
            return result==258
        def code():
            result=D()
            check(exit_code(proc.hProcess,ctypes.byref(result)),'Native exit-code query')
            return int(result.value)
        def failure():
            value=code()
            hints={0xc0000135:'missing DLL or Visual C++ runtime',
                   0xc0000139:'DLL entry point missing',
                   0xc000007b:'invalid executable or DLL architecture',
                   0xc000001d:'unsupported CPU instruction',
                   0xc0000005:'native access violation',
                   0xc00000fd:'native stack overflow',
                   0xc0000017:'Windows could not allocate memory',
                   0xc000012d:'Windows commit limit reached'}
            # Only a bounded startup tail, with authentication key redacted.
            with log_path.open('rb') as stream:
                stream.seek(max(0,log_path.stat().st_size-4096))
                tail=stream.read().decode('utf-8',errors='replace').strip()
            if '--api-key' in command:tail=tail.replace(command[command.index('--api-key')+1],'[redacted]')
            if len(command[-1])==64 and all(c in '0123456789abcdef' for c in command[-1]):tail=tail.replace(command[-1],'[redacted]')
            return f'exit 0x{value:08X} ({hints.get(value,"see native log")}); {log_path.name}\n{tail or "(no native output)"}'
        def member(pid):
            if type(pid) is not int or pid<=0:return False
            # Windows venv python.exe may be a redirector. Verify the real
            # serving interpreter is inside this exact child cleanup job.
            handle=fn(k,'OpenProcess',[D,wintypes.BOOL,D],H)(0x0400,False,pid)
            if not handle:return False
            try:return in_job(k,handle,job) and (group is None or in_job(k,handle,group))
            finally:close(handle)
        def activity():
            # Entire cleanup job, including the real interpreter behind a
            # Windows venv redirector; counters are cumulative, not wall time.
            class Accounting(ctypes.Structure):
                _fields_=[('TotalUserTime',ctypes.c_int64),('TotalKernelTime',ctypes.c_int64),
                          ('ThisPeriodTotalUserTime',ctypes.c_int64),('ThisPeriodTotalKernelTime',ctypes.c_int64),
                          ('TotalPageFaultCount',D),('TotalProcesses',D),
                          ('ActiveProcesses',D),('TotalTerminatedProcesses',D)]
            class IO(ctypes.Structure):
                _fields_=[(n,ctypes.c_uint64) for n in ('ReadOperationCount','WriteOperationCount','OtherOperationCount',
                     'ReadTransferCount','WriteTransferCount','OtherTransferCount')]
            class Combined(ctypes.Structure):
                _fields_=[('BasicInfo',Accounting),('IoInfo',IO)]
            info=Combined()
            query=fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)
            if not query(job,8,ctypes.byref(info),ctypes.sizeof(info),None):return None
            return (info.BasicInfo.TotalUserTime+info.BasicInfo.TotalKernelTime,
                    info.IoInfo.ReadTransferCount,info.IoInfo.WriteTransferCount)
        alive.abort=terminate_and_wait
        alive.activity=activity
        alive.code=code
        alive.failure=failure
        alive.member=member
        if memory_specialist and command[3] in ('memory','receptionist'):
            def job_commit():
                query=fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)
                return {'worker':observe_held_job_commit(query,job),
                        'model_group':observe_held_job_commit(query,group)}
            alive.job_commit=job_commit
        yield int(proc.dwProcessId),alive
    finally:
        # Retain the supervising caller's runtime lease until every process
        # in the nested job has exited, not just a venv redirector.
        try:
            if launched:
                if assigned:
                    terminate_and_wait()
                elif wait(proc.hProcess,0)!=0:
                    # Launch failed before nested assignment; suspended child
                    # still needs explicit termination.
                    check(kill(proc.hProcess,1),'Terminate unassigned suspended child')
                if wait(proc.hProcess,15000)!=0:
                    raise RuntimeError('Child process exit not confirmed')
        finally:
            if launched:
                close(proc.hThread);close(proc.hProcess)
            close(job)
