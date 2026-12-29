"""Explicit isolated native Memory feasibility probe; not a production worker."""
import json
import os
from pathlib import Path
import sys
from deepthort_local.triad_profiles import ROOT

def main():
    from deepthort_local.memory_instance_probe import exercise,exercise_full_team
    from deepthort_local.win_cpu_cap import run_capped,MAX_CPU_PERCENT,MAX_RAM_PERCENT
    from deepthort_local.resource_policy import AutomaticResources,HIGH_RESERVE
    from deepthort_local.disk_gate import DiskGate
    args=sys.argv[1:]
    scale='--scale-memory' in args
    full='--full-team' in args
    count_args=[a for a in args if a.startswith('--memory-count=')]
    if len(count_args)>1 or (count_args and '--capped-child' not in args):return 2
    count=2
    if count_args:
        if count_args[0] not in ('--memory-count=2','--memory-count=3','--memory-count=4'):return 2
        count=int(count_args[0][-1])
    if scale and full:return 2
    if count_args and not scale:return 2
    args=[a for a in args if a not in ('--full-team','--scale-memory',*count_args)]
    target=ROOT/'state'/(f'memory-scale-{count}.json' if scale else 'memory-full-team-feasibility.json' if full else 'memory-feasibility.json')
    if args==['--capped-child']:
        # The probe itself verifies the inherited root before starting workers.
        if scale:
            result=exercise_full_team(target.parent/f'memory-scale-{count}-logs',memory_count=count,scaling=True)
        else:
            result=(exercise_full_team if full else exercise)(target.parent/('memory-full-team-logs' if full else 'memory-feasibility-logs'))
        target.parent.mkdir(parents=True,exist_ok=True)
        temp=target.with_suffix('.tmp')
        temp.write_text(json.dumps(result,indent=2),encoding='utf-8')
        temp.replace(target)
        return 0 if result['status']=='passed' else 1
    if args!=['--desktop-stopped'] or os.name!='nt':
        print('Windows only. Close DeepThorTriad first; run with --desktop-stopped.')
        return 2
    # Refuse an already listening production broker; never create a second
    # independent root competing with the running desktop's worker group.
    import socket
    for port in (8765,8766):
        with socket.socket() as s:
            s.settimeout(.5)
            if s.connect_ex(('127.0.0.1',port))==0:
                print('Existing broker detected; close DeepThorTriad first.')
                return 2
    policy=AutomaticResources()
    games=DiskGate(game_names_path=ROOT/'game_executables.txt',game_flag=ROOT/'state'/'game-active.flag')
    def run(extra,destination):
        destination.unlink(missing_ok=True)
        result=run_capped([sys.executable,str(Path(__file__).resolve()),'--capped-child']+extra,cwd=str(ROOT),
            percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
            cpu_policy=lambda available,total:policy.choose(games.gaming(),available,total))
        print('Feasibility receipt:',destination if destination.is_file() else 'not produced')
        return result
    if scale:
        # Clear stale later stages; each fresh capped root has its own
        # historical peak and cleans up before the next count is admitted.
        for n in (2,3,4):(ROOT/'state'/f'memory-scale-{n}.json').unlink(missing_ok=True)
        for n in (2,3,4):
            result=run(['--scale-memory',f'--memory-count={n}'],ROOT/'state'/f'memory-scale-{n}.json')
            if result!=0:return result
        return 0
    return run(['--full-team'] if full else [],target)
if __name__=='__main__':sys.exit(main())
