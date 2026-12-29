"""Two automatic profiles. The root commit limit is never shrunk under live workers."""
from dataclasses import dataclass

GIB=1024**3
MEDIUM_CPU=50
MEDIUM_RAM=65
MEDIUM_RESERVE=15
HIGH_CPU=85
# The installed desktop uses a fixed owner ceiling; legacy explicit diagnostics
# retain their original profiles without controlling the desktop.
DESKTOP_CPU_PERCENT=40
HIGH_RAM=90
HIGH_RESERVE=10

@dataclass
class AutomaticResources:
    """Immediate protection, two clear samples before returning to High."""
    medium: bool=False
    clear_samples: int=0
    def choose(self,gaming,available,total):
        if (type(gaming) is not bool or type(available) is not int or type(total) is not int
                or total<=0 or not 0<=available<=total):
            gaming=True;available=0;total=1
        if gaming or available*100<total*MEDIUM_RESERVE:
            self.medium=True
            self.clear_samples=0
        elif self.medium:
            if available*100>=total*20:
                self.clear_samples+=1
                if self.clear_samples>=2:
                    self.medium=False
                    self.clear_samples=0
            else:self.clear_samples=0
        return MEDIUM_CPU if self.medium else HIGH_CPU

def admission_budget(cap,available,total,cpu_rate):
    """Translate observed hard limits into the effective cooperative budget.
    The returned available figure accounts for Medium's additional 5% reserve;
    existing consumers already retain 10%. The owner-selected 90% ceiling is
    identical in both profiles; only physical reserve and concurrency differ.
    Never advertise more than the OS cap.
    """
    if any(type(v) is not int for v in (cap,available,total,cpu_rate)) or not (
            0<cap<=total and 0<=available<=total and 0<cpu_rate<=HIGH_CPU*100):
        raise ValueError('Invalid supervised resource sample')
    if cpu_rate!=DESKTOP_CPU_PERCENT*100 and cpu_rate<=MEDIUM_CPU*100:
        return min(cap,total*HIGH_RAM//100),max(0,available-total*(MEDIUM_RESERVE-HIGH_RESERVE)//100),total
    return cap,available,total

def managed_slots(sample):
    from .adaptive_admission import capacity
    cap,available,total,cpu_rate=sample
    budget=admission_budget(cap,available,total,cpu_rate)
    # Reserve heuristics govern extra concurrency, not permission to work.
    # The inherited Job Object still enforces the actual aggregate commit cap.
    # A valid positive physical-memory sample permits a serial attempt even
    # when the cooperative reserve is crossed. Actual allocation failure is
    # handled by the existing native memory-pressure path.
    slots=capacity(budget)
    if available>0:slots=max(1,slots)
    return min(1,slots) if cpu_rate!=DESKTOP_CPU_PERCENT*100 and cpu_rate<=MEDIUM_CPU*100 else slots

def game_library_path(path):
    """Conservative known game-library paths; not a universal game classifier."""
    if not isinstance(path,str):return False
    p=path.replace('/','\\').casefold()
    name=p.rsplit('\\',1)[-1]
    if not name.endswith('.exe') or name in {
        'steam.exe','steamwebhelper.exe','epicgameslauncher.exe','epicwebhelper.exe',
        'galaxyclient.exe','galaxyclient helper.exe','gog galaxy.exe','unins000.exe'}:
        return False
    return any(part in p for part in ('\\steamapps\\common\\','\\epic games\\','\\gog games\\','\\xboxgames\\'))


def native_thread_budget(logical_processors, workers=4):
    """Select compile-time OpenVINO threads for concurrently resident models.
    Round up to avoid starving small machines. Actual aggregate CPU usage is
    enforced by the inherited Windows Job Object, including profile changes.
    """
    if type(logical_processors) is not int or logical_processors<1:
        logical_processors=1
    if type(workers) is not int or workers<1:raise ValueError('Invalid worker count')
    return max(1,min(logical_processors,(logical_processors*HIGH_CPU+100*workers-1)//(100*workers)))


def native_role_threads(role,logical_processors):
    """Compile-time per-role capacity, not a change to the shared CPU ceiling.

    Idle resident workers do not need a permanent share of CPU execution.
    Raise the three interactive/production language roles to a two-thread
    minimum on capable CPUs, retaining any higher existing allocation and
    the asynchronous Memory pool's previous thread profile. Windows still enforces the aggregate Medium/High CPU ceiling;
    measured admission still controls concurrency. Native speed and game
    coexistence must be checked on the installed machine.
    """
    if role not in ('janus','sentinel','implementation','memory','receptionist'):
        raise ValueError('Unknown native text role')
    previous=native_thread_budget(logical_processors)
    if role in ('memory','receptionist'):return previous
    return max(previous,2) if type(logical_processors) is int and logical_processors>=2 else previous
