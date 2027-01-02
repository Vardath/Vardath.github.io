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

def fixture_profile(variant=False):
    if variant:
        return dict(doc='field-log.md',doc_name='Field Log',avatar='moth.gif',avatar_name='Moth',
                    revised='field-log-revised.md',original=b'First field log: three samples.',
                    revision=b'Revised field log: four samples.',catalog='archive.db',selected='archive-selected.db',
                    size=(18,14),colors=((30,170,210),(220,70,35),(115,190,45)),delays=(130,240,310),
                    extra='samples.csv',extra_name='Samples',extra_bytes=b'id,count\nA,3\nB,1\n')
    return dict(doc='notes.md',doc_name='Notes',avatar='pet.gif',avatar_name='Pet',revised='notes-revised.md',
                original=b'Original approved owner notes.', revision=b'Revised approved owner notes.',
                catalog='catalog.db',selected='selected.db',size=(12,12),
                colors=((255,0,0),(0,0,255)),delays=(200,200))

def make_fixture(project,variant=False):
    from PIL import Image
    f=fixture_profile(variant)
    (project/f['doc']).write_bytes(f['original'])
    if variant:(project/f['extra']).write_bytes(f['extra_bytes'])
    images=[Image.new('RGB',f['size'],c) for c in f['colors']]
    try:images[0].save(project/f['avatar'],save_all=True,append_images=images[1:],duration=list(f['delays']),loop=0)
    finally:
        for im in images:im.close()

def check_frames(frames,f):
    if (len(frames)!=len(f['colors']) or
        [tuple(x[0]) for x in frames]!=[f['size']]*len(f['colors']) or
        [x[1][:4] for x in frames]!=[bytes((*c,255)) for c in f['colors']] or
        [x[2] for x in frames]!=list(f['delays'])):
        raise ValueError('Exact animated avatar frames, dimensions or timing changed')

def preview(project,name,*,gui=True,variant=False):
    source=project/name;before=source.read_bytes();f=fixture_profile(variant);expected_colors=set(f['colors'])
    g=gallery.Gallery(project,name)
    try:
        selected=g.selection
        frames=g.frames(selected['id'],selected['version'])
        check_frames(frames,f)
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
                    if expected_colors<=colors:break
                    time.sleep(.02)
                if not expected_colors<=colors:
                    raise ValueError('Visible avatar playback did not change frames')
                dialog.destroy();root.update()
                if Path(g.temp.name).exists(): raise ValueError('Closing gallery did not clean temporary copy')
            finally:root.destroy()
        if before!=source.read_bytes():raise ValueError('Preview mutated approved catalog')
        return {'selection':selected,'decoded_frames':len(frames),'frame_sizes':[x[0] for x in frames],'frame_delays':[x[2] for x in frames],'rendered_colors':sorted(colors),'native_gui':gui,'source_unchanged':True}
    finally:g.close()

def exercise_project(project,client,*,gui=True,variant=False):
    f=fixture_profile(variant);make_fixture(project,variant)
    original={p.name:p.read_bytes() for p in project.iterdir()}
    phrase=(f"Create assistant library {f['catalog']} with {f['avatar']} named {f['avatar_name']}, category avatar, origin local_artifact, "
            f"and {f['doc']} named {f['doc_name']}, category document, origin owner_import.")
    if variant:phrase+=f" Also import {f['extra']} named {f['extra_name']}, category reference, origin owner_import."
    row=resolve(phrase)
    if row['id']!='tool.assistant_library_build':raise ValueError('Create library route unavailable')
    draft=prepare_typed(client,'library-create',row,phrase,project,paths=tuple(original))
    spec=draft['spec'];wanted={f['doc']:(f['doc_name'],'document','owner_import'),f['avatar']:(f['avatar_name'],'avatar','local_artifact')}
    if variant:wanted[f['extra']]=(f['extra_name'],'reference','owner_import')
    observed={r['path']:(r['name'],r['category'],r['origin']) for r in spec['assets']}
    if draft['output']!=f['catalog'] or observed!=wanted:raise ValueError('Native plan changed requested files or provenance')
    (project/'create.json').write_text(json.dumps(spec),encoding='utf8')
    plan,_=build.review(project,'create.json',draft['output'])
    result=build.execute(project,plan)
    ids={row['name']:r['id'] for row,r in zip(spec['assets'],result['assets'],strict=True)}
    previous=(project/f['catalog']).read_bytes()
    revised=f['revision']
    (project/f['revised']).write_bytes(revised)
    phrase=(f"Update assistant library {f['catalog']}: revise {f['doc_name']} from {f['revised']}, origin owner_import, "
            f"select {f['avatar_name']} avatar revision 1, save new {f['selected']}.")
    row=resolve(phrase)
    if row['id']!='tool.assistant_library_update':raise ValueError('Update route unavailable')
    draft2=prepare_typed(client,'library-update',row,phrase,project,paths=(f['catalog'],f['revised']))
    s=draft2['spec'];expected={'catalog':f['catalog'],'assets':[{'name':f['doc_name'],'path':f['revised'],'category':'document','origin':'owner_import','previous':{'id':ids[f['doc_name']],'version':1}}],'select':{'id':ids[f['avatar_name']],'version':1}}
    if s!=expected or draft2['output']!=f['selected']:raise ValueError('Native plan did not retain exact asset identity and selection')
    (project/'revise.json').write_text(json.dumps(s),encoding='utf8')
    plan,_=update.review(project,'revise.json',draft2['output'])
    receipt=update.execute(project,plan)
    if previous!=(project/f['catalog']).read_bytes():raise ValueError('Earlier catalog was modified')
    if any((project/name).read_bytes()!=raw for name,raw in original.items()):raise ValueError('Original source asset was modified')
    open_phrase=f"Open assistant library {f['selected']}";name=gallery.named_catalog(open_phrase)
    if resolve(open_phrase)['id']!='show_assistant_gallery' or name!=f['selected']:
        raise ValueError('Gallery chat route unavailable')
    p=preview(project,name,gui=gui,variant=variant)
    if p['selection']!=expected['select']:raise ValueError('Avatar selection did not persist')
    g=gallery.Gallery(project,name)
    try:
        if g.catalog.read_asset('assistant',ids[f['doc_name']],1)!=original[f['doc']] or g.catalog.read_asset('assistant',ids[f['doc_name']],2)!=revised:
            raise ValueError('Original and revised contents not preserved')
        if variant and g.catalog.read_asset('assistant',ids[f['extra_name']],1)!=original[f['extra']]:
            raise ValueError('Unrelated reference asset was changed')
    finally:g.close()
    return {'create':draft,'update':draft2,'create_receipt':result,'update_receipt':receipt,'preview':p,'both_origins_preserved':True,
            'previous_catalog_preserved':True,'model_created_art_verified':False,'external_extension_installed':False}

def exercise(record,variant=False):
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
        evidence=exercise_project(project,Client(),variant=variant)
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
                    source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],fixture_profile='variety-v1' if variant else 'baseline-v1',native=calls,evidence=evidence,
                    whole_release_verified=False)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path);parser.add_argument('--capped',action='store_true');parser.add_argument('--variant',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,args.variant)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped']+(['--variant'] if args.variant else []),cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True)
    if log.is_file():print(log.read_text('utf8')[-24000:],flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
