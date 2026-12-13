"""Kill real self-repair processes on both sides of safe candidate publication."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys
import time

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.state import State

baseline=sha256(archive.read_bytes()).hexdigest()
boot=r"""
from pathlib import Path
import sys,time
archive,workspace,state,point=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
def park():
    Path(workspace,'reached').touch()
    time.sleep(120)
if point=='pre':
    pin=State.pin_self_repair_candidate
    def interrupted_pin(self,*args,**kwargs):
        result=pin(self,*args,**kwargs)
        assert result
        park()
        return result
    State.pin_self_repair_candidate=interrupted_pin
else:
    finish=State.finish_self_repair
    def interrupted_finish(self,token,lease,digest,write,**kwargs):
        def stall_after_link():
            write()
            park()
        return finish(self,token,lease,digest,stall_after_link,**kwargs)
    State.finish_self_repair=interrupted_finish
raise SystemExit(main(['--state',state,'--workspace',workspace,'--ask',
                       'Prepare a separate Cobble upgrade trial as candidate.zip version 2.6.4.']))
"""

with TemporaryDirectory(prefix='cobble-interrupted-self-repair-') as folder:
    for case in ('pre','post','tamper'):
        root=Path(folder)/case
        root.mkdir()
        # The installed app stores the resolved workspace as its project ID.
        # Windows TEMP can use an alias for exactly the same directory.
        root=root.resolve(strict=True)
        state_path=root/'state.sqlite'
        state=State(state_path)
        dest=root/'candidate.zip'
        process=subprocess.Popen([sys.executable,'-I','-c',boot,str(archive),str(root),
                                  str(state_path), 'pre' if case=='pre' else 'post'],
                                 stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
        try:
            deadline=time.monotonic()+95
            while process.poll() is None and not (root/'reached').is_file() and time.monotonic()<deadline:
                time.sleep(.05)
            if not (root/'reached').is_file():
                raise RuntimeError('The prepared candidate never reached the intended publication boundary')
            assert dest.is_file()==(case!='pre')
        finally:
            if process.poll() is None:
                process.kill()
            out,err=process.communicate(timeout=12)
            assert 'Job #1' in out,(out,err)
        expired=state.detect_expired(str(root),'main',clock=lambda:time.time()+7200)
        assert expired==(1,), (case,expired,[dict(row) for row in state.list_work(str(root),'main')])
        saved=state.self_repair_order(str(root),'main',1)
        assert saved['candidate_sha256'] and saved['state']=='interrupted'
        assert state.self_repair_order(str(root),'other',1) is None
        before_file=(dest.read_bytes(),dest.stat().st_mtime_ns) if dest.exists() else None
        if case=='tamper':
            dest.write_bytes(before_file[0]+b' changed after interruption')
            before_file=(dest.read_bytes(),dest.stat().st_mtime_ns)
        def ask(question,chat='main'):
            res=subprocess.run([sys.executable,'-I',archive,'--state',state_path,'--workspace',root,
                                '--chat',chat,'--ask',question],capture_output=True,encoding='utf-8',
                               timeout=120,check=True)
            return json.loads(res.stdout)['response']
        assert 'cannot be continued' in ask('Continue job #1.', 'other')
        if case=='pre':
            contender=ask('Prepare a separate Cobble upgrade trial as candidate.zip version 2.6.5.', 'other')
            assert 'already reserves that filename' in contender,contender
            assert not state.list_work(str(root),'other')
        assert 'Continued the same job #1.' in ask('Continue job #1.')
        final=state.latest_work(str(root),'main',1)
        assert len(state.list_work(str(root),'main'))==1
        if case=='tamper':
            assert final['state']=='failed' and 'not overwritten' in final['detail'],dict(final)
        else:
            assert final['state']=='complete' and 'Nothing activated' in final['detail'],dict(final)
            exact=state.self_repair_order(str(root),'main',1)['candidate_sha256']
            assert sha256(dest.read_bytes()).hexdigest()==exact
        assert not any((root/name).exists() for name in ('cobble-install.json','current.json','releases'))
        if before_file is not None:
            assert (dest.read_bytes(),dest.stat().st_mtime_ns)==before_file
    assert sha256(archive.read_bytes()).hexdigest()==baseline
proof=dict(platform=sys.platform,real_process_kill_before_and_after_publish=True,
           exact_existing_candidate_reopened_without_overwrite=True,same_tracked_job_resumed=True,
           altered_candidate_refused=True,cross_chat_continuation_refused=True,
           active_install_unchanged=True,automatic_activation=False,app_archive_sha256=baseline)
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
