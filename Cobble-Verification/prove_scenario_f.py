"""Recover a real four-stage project without repeating three verified outputs."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.state import State

bootstrap=r"""
from pathlib import Path
import sys,time
archive,project,state=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.__main__ import main
from cobble.state import State
publish=State.publish_work
def controlled(self,key,lease,write,**options):
    current=self.report_order(project,'main',key)
    if current and current['source_name']=='four.csv':
        (Path(project)/'pause-ready').touch()
        time.sleep(90)
    return publish(self,key,lease,write,**options)
State.publish_work=controlled
raise SystemExit(main(['--state',state,'--workspace',project,
                       '--ask','Build a local project bundle from recovery.json.']))
"""
first_three=('one','two','three')
stages=first_three+('four',)

with TemporaryDirectory(prefix='cobble-scenario-f-') as parent:
    for altered in (False,True):
        root=(Path(parent)/('altered' if altered else 'resume')).resolve()
        root.mkdir()
        state_path=root/'state.sqlite'
        state=State(state_path)
        for name,i in zip(stages,range(21,25)):
            (root/f'{name}.csv').write_text(f'item,total\n{name},{i}\n',encoding='utf-8')
        raw=json.dumps(dict(bundle='recovered.zip',tasks=[
            dict(id=k,kind='report',input=f'{k}.csv',after=list(stages[:i])) for i,k in enumerate(stages)
        ])).encode()
        (root/'recovery.json').write_bytes(raw)

        setup=[sys.executable,'-I','-c',bootstrap,str(archive),str(root),str(state_path)]
        running=subprocess.Popen(setup,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
        try:
            deadline=time.monotonic()+18
            marker=root/'pause-ready'
            while running.poll() is None and not marker.is_file() and time.monotonic()<deadline:
                time.sleep(.04)
            assert running.poll() is None and marker.is_file()
            old_children=state.bundle_children(str(root),'main',1)
            original_files=state.bundle_verified_outputs(str(root),'main',1)
            assert set(old_children)==set(stages) and set(original_files)==set(first_three)
            assert not (root/'four-report.html').exists() and not (root/'recovered.zip').exists()
            prior={}
            for name in first_three:
                f=root/f'{name}-report.html'
                actual=sha256(f.read_bytes()).hexdigest()
                assert original_files[name]=={f.name:actual}
                prior[f.name]=(actual,f.stat().st_mtime_ns)
        finally:
            if running.poll() is None:
                running.kill()
            running.communicate(timeout=8)

        assert set(state.detect_expired(str(root),'main',clock=lambda:time.time()+7200))=={1,old_children['four']}
        if altered:
            (root/'two-report.html').write_text('<p>This copy changed after the crash.</p>',encoding='utf-8')
        base=[sys.executable,'-I',archive,'--state',state_path,'--workspace',root,'--ask']
        def ask(text):
            result=subprocess.run([*base,text],capture_output=True,encoding='utf-8',check=True,timeout=40)
            return json.loads(result.stdout)['response']
        protected=ask(f"Continue job #{old_children['four']}.")
        assert 'cannot be continued on its own' in protected and 'project job #1' in protected,protected
        assert not (root/'four-report.html').exists()
        retried=ask('Continue job #1.')
        assert 'Continued the same job #1' in retried,retried
        row=state.latest_work(str(root),'main',1)
        children=state.bundle_children(str(root),'main',1)
        if altered:
            assert row['state']=='failed' and 'changed' in row['detail'],dict(row)
            assert children==old_children and not (root/'four-report.html').exists()
            assert not (root/'recovered.zip').exists()
            final_guard=ask(f"Continue job #{old_children['four']}.")
            assert 'Project job #1 is failed' in final_guard,final_guard
            assert not (root/'four-report.html').exists() and len(state.list_work(str(root),'main'))==5
            continue
        assert row['state']=='complete' and children.keys()==set(stages),dict(row)
        assert children==old_children
        assert len(state.list_work(str(root),'main'))==5
        with ZipFile(root/'recovered.zip') as saved:
            manifest=json.loads(saved.read('verified-output.json'))
            assert manifest['jobs']==children and manifest['original_manifest_sha256']==sha256(raw).hexdigest()
            for k,i in zip(stages,range(21,25)):
                f=root/f'{k}-report.html'
                expected=sha256(f.read_bytes()).hexdigest()
                archived=saved.read(f'{k}/{f.name}')
                assert f'<td>{i}</td>'.encode() in archived and sha256(archived).hexdigest()==expected
                if f.name in prior:
                    assert prior[f.name]==(expected,f.stat().st_mtime_ns)

proof=dict(platform=sys.platform, scenario='F', process_really_terminated=True,
           three_verified_milestones_reopened_without_modification=True,
           same_parent_and_original_child_ids_recovered=True,
           final_dependent_milestone_completed_and_bundle_reopened=True,
           tampered_completed_dependency_refused_without_new_job=True,
           direct_child_resume_could_not_bypass_project_checks=True,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
