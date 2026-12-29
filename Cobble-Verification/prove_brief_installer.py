"""Exercise a typed Windows installer selected from a saved larger brief."""
from contextlib import closing
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import json, sqlite3, subprocess, sys, time

app,compiler,nsis,receipt=(Path(x).resolve() for x in sys.argv[1:5])
crash_mode=sys.argv[5:]==['crash']
marked_mode=sys.argv[5:]==['marked']
queued_mode=sys.argv[5:]==['queued']
assert len(sys.argv)==5 or crash_mode or marked_mode or queued_mode
assert sys.platform=='win32' and nsis.is_file()
BRIEF=(
    'Build this local Windows desktop application. Keep the specification and require actual native outcomes.\n\n'
    '# Stock trial\n\n## Installable records application\n\n'
    'Build a Windows records app called "Parts Bench" with text Part, integer Count (0 to 50), '
    'and choice Shelf (Main|Overflow). Save records locally. Let me search saved records. '
    'Let me edit and delete saved records. And make an installer.\n\n'
    '## Future work\n\nKeep the supplied scope and only work on expressly selected deliverables.\n\n'
    '## Release checks\n\n### Scenario A — Full native acceptance\n'
    'Do not mark the whole brief complete from one artifact.\n')
if marked_mode:
    BRIEF=BRIEF.replace('outcomes.','outcomes. Run the marked independent deliverables now.',1)
    BRIEF=BRIEF.replace('Build a Windows records app','Deliverable: Build a Windows records app',1)
with TemporaryDirectory(prefix='cobble-selected-setup-') as data:
    root=Path(data).resolve()
    project=root/'empty project'
    project.mkdir()
    state=root/'state.sqlite'
    command=[sys.executable,'-I',app,'--state',state,'--workspace',project,'--compiler',compiler,'--nsis',nsis]
    def ask(request):
        result=subprocess.run([*command,'--ask',request],capture_output=True,encoding='utf-8',timeout=350)
        assert result.returncode==0,(result.stdout,result.stderr)
        return json.loads(result.stdout)['response']
    assert 'retained the exact build brief' in ask(BRIEF)
    selection='Build section 1 of brief job #1'
    if not marked_mode:
        assert 'No selected section started' in ask('Build sections 1 and 2 of brief job #1')
        assert not list(project.iterdir())
    if crash_mode or queued_mode:
        flag=root/'ready.flag'
        checkpoint=r"""
import sys,time
from pathlib import Path
app,project,state,compiler,nsis,flag,selection,mode=sys.argv[1:]
sys.path.insert(0,app)
from cobble.__main__ import main
from cobble import tool_installer
original=tool_installer.build_checked_application_installer
def verified_before_publication(*args,**kwargs):
    result=original(*args,**kwargs)
    Path(flag).write_text('Clean installation and native controls checked; no project publication.',encoding='utf-8')
    time.sleep(300)
    return result
if mode=='queued':
    from cobble.python_package import PythonPackager
    def die_before_claim(*args,**kwargs):
        Path(flag).write_text('Durable job is queued; no worker lease yet.',encoding='utf-8')
        time.sleep(300)
    PythonPackager.build=die_before_claim
else:
    tool_installer.build_checked_application_installer=verified_before_publication
raise SystemExit(main(['--workspace',project,'--state',state,'--compiler',compiler,'--nsis',nsis,'--ask',selection]))
"""
        process=subprocess.Popen([sys.executable,'-I','-c',checkpoint,app,project,state,compiler,nsis,flag,selection,'queued' if queued_mode else 'crash'],
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
        try:
            deadline=time.monotonic()+160
            while not flag.is_file() and process.poll() is None and time.monotonic()<deadline:
                time.sleep(.1)
            if not flag.is_file():
                process.kill()
                raise AssertionError(process.communicate(timeout=8))
            process.kill()
            out,err=process.communicate(timeout=12)
            if not queued_mode:
                assert 'section 1 as job #2' in out,(out,err)
            assert not (project/'parts_bench').exists()
        finally:
            if process.poll() is None:
                process.kill()
                process.communicate(timeout=10)
        with closing(sqlite3.connect(state)) as resumed_db:
            assert resumed_db.execute('SELECT COUNT(*) FROM work').fetchone()==(2,)
            assert resumed_db.execute('SELECT state FROM work WHERE id=2').fetchone()==('queued' if queued_mode else 'running',)
            assert resumed_db.execute('SELECT COUNT(*) FROM work_publications WHERE work_id=2').fetchone()==(0,)
            # The actual process is gone. Expire its test lease without a two-minute idle delay.
            if not queued_mode:
                resumed_db.execute('UPDATE work_leases SET expires=0 WHERE work_id=2')
                resumed_db.commit()
            else:
                assert resumed_db.execute('SELECT COUNT(*) FROM work_leases WHERE work_id=2').fetchone()==(0,)
        assert ('queued' if queued_mode else 'interrupted') in ask('What is the status of job #2?')
        assert not (project/'parts_bench').exists()
        assert 'Continued the same job #2' in ask('Continue job #2.' if queued_mode else 'Continue interrupted job #2.')
    elif not marked_mode:
        reply=ask(selection)
        assert 'section 1 as job #2' in reply and 'Other sections were not started' in reply,reply
    with closing(sqlite3.connect(state)) as db:
        original,stage=db.execute('SELECT original,state FROM work WHERE id=1').fetchone()
        linked=db.execute('SELECT p.plan,m.plan_sha256,m.section,m.section_sha256,c.brief_index,'
                          'i.relative_path,i.sha256,i.size_bytes,w.state,w.saved '
                          'FROM commission_installer_plans p JOIN commission_milestones m ON m.work_id=p.work_id '
                          'JOIN work_installers i ON i.work_id=p.work_id JOIN work w ON w.id=p.work_id '
                          'JOIN commission_work c ON c.work_id=m.brief_id').fetchone()
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(2,)
    assert (original,stage)==(BRIEF,'waiting_verification' if marked_mode else 'failed')
    plan,plan_sha,section,section_sha,index,relative,digest,size,stage,saved=linked
    assert (sha256(plan).hexdigest(),section,section_sha)==(plan_sha,1,json.loads(index)['index'][0]['sha256'])
    assert json.loads(index)['brief_sha256']==sha256(BRIEF.encode()).hexdigest()
    assert (relative,stage,saved)==('parts_bench/parts_bench-Setup.exe','complete',1)
    setup=project/relative
    with setup.open('rb') as f:
        assert file_digest(f,'sha256').hexdigest()==digest and setup.stat().st_size==size
    target=root/'installed from section'
    target.mkdir()
    observed=subprocess.run(f'"{setup}" /S /D={target}',executable=setup,capture_output=True,timeout=90)
    assert observed.returncode==0,observed
    exe=target/'parts_bench.exe'
    for flag,wanted in (('--acceptance-write','COBBLE_RECORDS_WRITE_PASS'),
                        ('--acceptance-reopen','COBBLE_RECORDS_REOPEN_PASS')):
        observed=subprocess.run([exe,flag],cwd=target,capture_output=True,text=True,timeout=55)
        assert observed.returncode==0 and observed.stdout.strip()==wanted,(observed.stdout,observed.stderr)
    progress=ask('What is the status of brief job #1?')
    assert '1/3 sections have a checked milestone' in progress and 'scenario is not verified' in progress,progress
    section_status=ask('Check section 1 of brief job #1')
    assert 'recorded a checked deliverable' in section_status and 'does not verify the entire section' in section_status,section_status
    assert 'already has job #2' in ask(selection)
    report={'platform':sys.platform,'selected_installer_linked_to_preserved_incomplete_brief':True,
            'mixed_unsupported_sections_did_not_dispatch':not marked_mode,
            'opted_in_brief_started_installer_without_second_command':marked_mode,'fresh_install_reopened_real_records':True,
            'full_brief_not_treated_as_passed':True,'recovered_same_job_after_real_process_kill':crash_mode,
            'recovered_preclaim_queue_after_real_process_kill':queued_mode,
            'setup_sha256':digest,
            'app_archive_sha256':sha256(app.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
