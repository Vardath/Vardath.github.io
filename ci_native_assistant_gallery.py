"""Native Planner catalog creation, revision, and visible animated preview.

Uses owned synthetic image/document assets, not a claim of visual creativity.
All writes remain in an isolated project. No extension installation or upload.
"""
from __future__ import annotations
import argparse,json,os,subprocess,sys,time
from contextlib import redirect_stdout,redirect_stderr
from pathlib import Path
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local import assistant_library_build as build,assistant_library_update as update,assistant_gallery as gallery
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_model_json
from deepthort_local.triad_profiles import ALL_PROFILES,runtime_path

def make_fixture(project):
    from PIL import Image
    (project/'notes.md').write_bytes(b'Original approved owner notes.')
    with Image.new('RGB',(12,12),'red') as a,Image.new('RGB',(12,12),'blue') as b:
        a.save(project/'pet.gif',save_all=True,append_images=[b],duration=200,loop=0)

def preview(project,name,*,gui=True):
    source=project/name;before=source.read_bytes()
    g=gallery.Gallery(project,name)
    try:
        selected=g.selection
        frames=g.frames(selected['id'],selected['version'])
        if len(frames)!=2 or {f[1][:4] for f in frames}!={bytes((255,0,0,255)),bytes((0,0,255,255))}:
            raise ValueError('Actual animated avatar bytes were not preserved')
        # Inspect rendered Tk pixels, not merely asset metadata.
        colors=set()
        if gui:
            import tkinter as tk
            root=tk.Tk();root.withdraw()
            def children(widget):
                for child in widget.winfo_children():
                    yield child;yield from children(child)
            try:
                dialog=gallery.open_window(root,g)
                deadline=time.monotonic()+5
                while time.monotonic()<deadline:
                    root.update()
                    for widget in children(dialog):
                        photo=getattr(widget,'image',None)
                        if photo is not None:
                            colors.add(tuple(map(int,root.tk.call(str(photo),'get',0,0))))
                    if {(255,0,0),(0,0,255)}<=colors:break
                    time.sleep(.02)
                if not {(255,0,0),(0,0,255)}<=colors:
                    raise ValueError('Visible avatar playback did not change frames')
                dialog.destroy();root.update()
                if Path(g.temp.name).exists(): raise ValueError('Closing gallery did not clean temporary copy')
            finally:root.destroy()
        if before!=source.read_bytes():raise ValueError('Preview mutated approved catalog')
        return {'selection':selected,'decoded_frames':len(frames),'rendered_colors':sorted(colors),'native_gui':gui,'source_unchanged':True}
    finally:g.close()

def exercise_project(project,client,*,gui=True):
    make_fixture(project)
    original={p.name:p.read_bytes() for p in project.iterdir()}
    phrase=('Create assistant library catalog.db with pet.gif named Pet, category avatar, origin local_artifact, '
            'and notes.md named Notes, category document, origin owner_import.')
    row=resolve(phrase)
    if row['id']!='tool.assistant_library_build':raise ValueError('Create library route unavailable')
    draft=prepare_typed(client,'library-create',row,phrase,project,paths=tuple(original))
    spec=draft['spec'];wanted={'notes.md':('Notes','document','owner_import'),'pet.gif':('Pet','avatar','local_artifact')}
    observed={r['path']:(r['name'],r['category'],r['origin']) for r in spec['assets']}
    if draft['output']!='catalog.db' or observed!=wanted:raise ValueError('Native plan changed requested files or provenance')
    (project/'create.json').write_text(json.dumps(spec),encoding='utf8')
    plan,_=build.review(project,'create.json',draft['output'])
    result=build.execute(project,plan)
    ids={row['name']:r['id'] for row,r in zip(spec['assets'],result['assets'],strict=True)}
    previous=(project/'catalog.db').read_bytes()
    revised=b'Revised approved owner notes.'
    (project/'notes-revised.md').write_bytes(revised)
    phrase=('Update assistant library catalog.db: revise Notes from notes-revised.md, origin owner_import, '
            'select Pet avatar revision 1, save new selected.db.')
    row=resolve(phrase)
    if row['id']!='tool.assistant_library_update':raise ValueError('Update route unavailable')
    draft2=prepare_typed(client,'library-update',row,phrase,project,paths=('catalog.db','notes-revised.md'))
    s=draft2['spec'];expected={'catalog':'catalog.db','assets':[{'name':'Notes','path':'notes-revised.md','category':'document','origin':'owner_import','previous':{'id':ids['Notes'],'version':1}}],'select':{'id':ids['Pet'],'version':1}}
    if s!=expected or draft2['output']!='selected.db':raise ValueError('Native plan did not retain exact asset identity and selection')
    (project/'revise.json').write_text(json.dumps(s),encoding='utf8')
    plan,_=update.review(project,'revise.json',draft2['output'])
    receipt=update.execute(project,plan)
    if previous!=(project/'catalog.db').read_bytes():raise ValueError('Earlier catalog was modified')
    if any((project/name).read_bytes()!=raw for name,raw in original.items()):raise ValueError('Original source asset was modified')
    name=gallery.named_catalog('Open assistant library selected.db')
    if resolve('Open assistant library selected.db')['id']!='show_assistant_gallery' or name!='selected.db':
        raise ValueError('Gallery chat route unavailable')
    p=preview(project,name,gui=gui)
    if p['selection']!=expected['select']:raise ValueError('Avatar selection did not persist')
    g=gallery.Gallery(project,name)
    try:
        if g.catalog.read_asset('assistant',ids['Notes'],1)!=original['notes.md'] or g.catalog.read_asset('assistant',ids['Notes'],2)!=revised:
            raise ValueError('Original and revised contents not preserved')
    finally:g.close()
    return {'create':draft,'update':draft2,'create_receipt':result,'update_receipt':receipt,'preview':p,'both_origins_preserved':True,
            'previous_catalog_preserved':True,'model_created_art_verified':False,'external_extension_installed':False}

def exercise(record):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='native-gallery-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir();calls=[]
        class Client:
            def chat(self,session,prompt,*,max_tokens):
                request=work/f'call-{len(calls)}.json';output=work/f'answer-{len(calls)}.json'
                request.write_text(json.dumps(dict(role='janus',session=session,prompt=prompt,max_tokens=max_tokens,gallery_retry_evidence=True)),encoding='utf8')
                p=subprocess.run([str(runtime_path(ROOT)),'-I',str(ROOT/'ci_native_self_regression.py'),'--child',str(request),str(output)],
                    cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=600)
                print(p.stdout[-16000:],flush=True)
                if p.returncode:raise RuntimeError('Native library plan failed')
                value=json.loads(output.read_text('utf8'));calls.append(value)
                # These are wholly synthetic catalog proposals; retain the actual
                # rejected answer in diagnostic evidence, not just the exception.
                print('Native gallery proposal '+str(len(calls))+': '+json.dumps(value['answer'],ensure_ascii=True)[:12000],flush=True)
                return value.get('client_answer',value['answer'])
        evidence=exercise_project(project,Client())
        if len(calls)<2 or any(c.get('role')!='janus' or c.get('revision')!=ALL_PROFILES['janus'][2] or
                type(c.get('pid')) is not int or c['pid']<=0 or c.get('generation',{}).get('budget_observed') is not True for c in calls):
            raise ValueError('Native Planner identity missing')
        parsed=[]
        for call in calls:
            try:parsed.append(typed_model_json(call['answer']))
            except (TypeError,ValueError):continue
        for key in ('create','update'):
            if not any(isinstance(v,dict) and v.get('spec')==evidence[key]['spec'] and v.get('output')==evidence[key]['output'] for v in parsed):
                raise ValueError('Reviewed '+key+' did not originate in observed native answer')
        return dict(platform='win32',scope='installed-native-assistant-gallery',source_commit=record['source_commit'],
                    source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=calls,evidence=evidence,
                    whole_release_verified=False)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path);parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True)
    if log.is_file():print(log.read_text('utf8')[-24000:],flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
