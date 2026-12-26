"""Owned synthetic native grid design and actual Godot gameplay check."""
from __future__ import annotations
import argparse
from collections import deque
from contextlib import redirect_stdout,redirect_stderr
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local import game_project_generation as game

REQUEST=('Generate grid game named Echo Vault. Use a 7 by 5 grid, cell size 32, starting cell [0,0], '
         'goal at [6,4], exactly four walls and three distinct collectibles away from the start and goal. '
         'All collectibles and the goal must be reachable. Save editable Godot 4 project in echo-vault.zip.')
BASE_REQUEST=REQUEST
VARIANT_REQUEST=('Generate grid game named Tide Archive. Use a 9 by 6 grid, cell size 24, starting cell [8,0], '
         'goal at [0,5], exactly six walls and four distinct collectibles away from the start and goal. '
         'All collectibles and the goal must be reachable. Save editable Godot 4 project in tide-archive.zip.')
TITLE='Echo Vault'
OUTPUT='echo-vault.zip'
VARIANT=False

def configure(variant):
    global REQUEST,TITLE,OUTPUT,VARIANT
    VARIANT=variant
    REQUEST=VARIANT_REQUEST if variant else BASE_REQUEST
    TITLE='Tide Archive' if variant else 'Echo Vault'
    OUTPUT='tide-archive.zip' if variant else 'echo-vault.zip'

GODOT_ZIP_SHA='a7e86c1dcbf8a1846f5f26c3d35a2bdd222459b5fc74c52f13f4422941e38001'
GODOT_FILES={'Godot_v4.8-stable_win64.exe','Godot_v4.8-stable_win64_console.exe'}
MEMBERS={'project.godot','main.tscn','game.gd','README.txt','level.json'}

def sha(data):return hashlib.sha256(data).hexdigest()

def check_draft(draft):
    if set(draft)!={'spec','output'} or draft['output']!=OUTPUT:
        raise ValueError('Expected exact grid artifact')
    spec=game.checked_request(draft['spec'],REQUEST)
    if spec['title']!=TITLE:raise ValueError('Requested game title changed')
    return spec

def verify_native_trace(draft,calls):
    from deepthort_local.chat_action_router import typed_model_json
    spec=check_draft(draft)
    if not 1<=len(calls)<=3 or any(c.get('generation',{}).get('budget_observed') is not True for c in calls):
        raise ValueError('Missing bounded native generation information')
    count=0
    for c in calls[:2]:
        count+=1
        try:
            value=typed_model_json(c['answer'])
            game.checked_request(value['spec'],REQUEST)
            if set(value)!={'spec','output'} or not isinstance(value['output'],str):
                raise ValueError('Invalid outer object')
        except (ValueError,TypeError,KeyError):continue
        if value!=draft or count!=len(calls):
            raise ValueError('Valid model plan changed or unrelated extra generation')
        return {'model_selected_verified_layout':True,'rejected_proposals':count-1}
    if len(calls)!=3:raise ValueError('Missing actual model selection')
    previous=typed_model_json(calls[1]['answer'])
    options=game.valid_layout_options(previous['spec'],REQUEST)
    pick=typed_model_json(calls[2]['answer'])
    if (set(pick)!={'choice'} or type(pick['choice']) is not int or not 1<=pick['choice']<=len(options)
            or spec!=options[pick['choice']-1] or draft['output']!=previous['output']):
        raise ValueError('Final grid not selected by actual model')
    return {'model_selected_verified_layout':True,'rejected_proposals':2}

def native_draft(work):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from triad_openvino_worker import Engine
    role='janus';engine=Engine(role);calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body['triad_role']!=role or body['model']!=MODEL_ID:raise ValueError('Wrong role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'answer':answer,'generation':engine.last_generation.copy()})
        print('CI_NATIVE_GRID_RESPONSE '+json.dumps(calls[-1],ensure_ascii=False),flush=True)
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,
            'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    project=work/'project';project.mkdir()
    client=LocalModelClient(work/'role.sqlite3',timeout=None,role=role)
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        draft=prepare_typed(client,'grid-fixture',resolve(REQUEST),REQUEST,project)
    verify_native_trace(draft,calls)
    spec=check_draft(draft);source=project/'spec.json';source.write_text(json.dumps(spec),encoding='utf8')
    before=source.read_bytes();plan,_=game.review(project,'spec.json',draft['output'])
    receipt=game.execute(project,plan)
    if source.read_bytes()!=before:raise ValueError('Original spec changed')
    return dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),draft=draft,native_calls=calls,source_receipt=receipt)

def verify_zip(project,record):
    spec=check_draft(record['draft']);raw=(project/OUTPUT).read_bytes()
    expected,proof=game.generate(spec);receipt=record['source_receipt']
    if (raw!=expected or receipt['sha256']!=sha(raw) or receipt['files']!=proof['files']
            or receipt['source_unchanged'] is not True or receipt['engine_executed'] is not False):
        raise ValueError('Generated artifact differs from verified exact source')
    with zipfile.ZipFile(BytesIO(raw)) as z:
        if len(z.namelist())!=len(MEMBERS) or set(z.namelist())!=MEMBERS or z.testzip() is not None:
            raise ValueError('Unexpected archive members')
        return raw,{n:z.read(n) for n in z.namelist()}

def route(spec):
    start=tuple(spec['start']);goal=tuple(spec['goal']);walls=set(map(tuple,spec['walls']))
    items=list(map(tuple,spec['collectibles']));bits={p:1<<i for i,p in enumerate(items)}
    allbits=(1<<len(items))-1;q=deque([(start,0,[])]);seen={(start,0)}
    for _ in range(10000):
        if not q:break
        p,mask,steps=q.popleft()
        if p==goal and mask==allbits:return steps
        for name,delta in [('KEY_RIGHT',(1,0)),('KEY_LEFT',(-1,0)),('KEY_DOWN',(0,1)),('KEY_UP',(0,-1))]:
            z=(p[0]+delta[0],p[1]+delta[1]);m=mask|bits.get(z,0)
            if not 0<=z[0]<spec['width'] or not 0<=z[1]<spec['height'] or z in walls or (z,m) in seen:continue
            seen.add((z,m));q.append((z,m,steps+[name]))
    raise RuntimeError('No solution')

def engine_source(steps):
    allowed={'KEY_UP','KEY_DOWN','KEY_LEFT','KEY_RIGHT'}
    if not steps or len(steps)>1000 or set(steps)-allowed:raise ValueError('Invalid fixture steps')
    if VARIANT:return varied_engine_source(steps)
    return """extends SceneTree
func _initialize():
    call_deferred("exercise")
func exercise():
    var scene = load("res://main.tscn").instantiate()
    root.add_child(scene)
    await process_frame
    var path = [%s]
    for code in path:
        var event = InputEventKey.new()
        event.keycode = code
        event.pressed = true
        scene._unhandled_input(event)
    await process_frame
    if not scene.won or scene.player != scene.GOAL or not scene.remaining.is_empty():
        push_error("Actual gameplay did not reach goal and collect all items")
        quit(1)
        return
    var reset = InputEventKey.new()
    reset.keycode = KEY_R
    reset.pressed = true
    scene._unhandled_input(reset)
    if scene.won or scene.player != scene.START or scene.remaining.size() != scene.ITEMS.size():
        push_error("Reset did not restore actual state")
        quit(1)
        return
    print("OWNED_GAME_PROOF " + JSON.stringify({"won":true,"reset_verified":true,"key_events":path.size(),"collected":scene.ITEMS.size()}))
    quit()
"""%(','.join(steps))

def varied_engine_source(steps):
    # The route remains independently derived from the actual model-selected layout.
    return """extends SceneTree
func key(scene, code):
    var event = InputEventKey.new()
    event.keycode = code
    event.pressed = true
    scene._unhandled_input(event)
func destination(scene, code):
    var offsets = {KEY_UP: Vector2i.UP, KEY_DOWN: Vector2i.DOWN, KEY_LEFT: Vector2i.LEFT, KEY_RIGHT: Vector2i.RIGHT}
    return scene.player + offsets[code]
func exercise():
    var scene = load("res://main.tscn").instantiate()
    root.add_child(scene)
    await process_frame
    var path = [%s]
    var initial_remaining = scene.remaining.duplicate()
    key(scene, KEY_RIGHT)
    if scene.player != scene.START or scene.remaining != initial_remaining or scene.won:
        push_error("Boundary walk changed state")
        quit(1)
        return
    var first = destination(scene, path[0])
    var mouse = InputEventMouseButton.new()
    mouse.button_index = MOUSE_BUTTON_LEFT
    mouse.pressed = true
    mouse.position = scene._rect(first).get_center()
    scene._unhandled_input(mouse)
    if scene.player != first:
        push_error("Mouse move failed")
        quit(1)
        return
    var second = destination(scene, path[1])
    var touch = InputEventScreenTouch.new()
    touch.pressed = true
    touch.position = scene._rect(second).get_center()
    scene._unhandled_input(touch)
    if scene.player != second:
        push_error("Touch move failed")
        quit(1)
        return
    for i in range(2, path.size()):
        key(scene, path[i])
    await process_frame
    if not scene.won or scene.player != scene.GOAL or not scene.remaining.is_empty():
        push_error("Actual gameplay did not reach goal and collect all items")
        quit(1)
        return
    key(scene, KEY_RIGHT)
    if scene.player != scene.GOAL or not scene.won:
        push_error("Post-win movement not blocked")
        quit(1)
        return
    key(scene, KEY_R)
    if scene.won or scene.player != scene.START or scene.remaining.size() != scene.ITEMS.size():
        push_error("Reset did not restore actual state")
        quit(1)
        return
    print("OWNED_GAME_PROOF " + JSON.stringify({"won":true,"reset_verified":true,"key_events":path.size()-2,"collected":scene.ITEMS.size(),"boundary_verified":true,"mouse_verified":true,"touch_verified":true,"post_win_guard":true}))
    quit()
func _initialize():
    call_deferred("exercise")
"""%(','.join(steps))

def engine_check(exe,work,spec,data):
    from deepthort_local.godot_integration import engine_errors
    playable=work/'playable';playable.mkdir()
    if set(data)!=MEMBERS:raise ValueError('Unknown fixture source')
    for name,raw in data.items():(playable/name).write_bytes(raw)
    steps=route(spec);(playable/'probe.gd').write_text(engine_source(steps),encoding='utf8')
    env=dict(os.environ,XDG_CACHE_HOME=str(work/'cache'),XDG_DATA_HOME=str(work/'data'),XDG_CONFIG_HOME=str(work/'config'))
    p=subprocess.run([str(exe),'--headless','--path',str(playable),'--script','res://probe.gd','--quit-after','300'],
        capture_output=True,text=True,encoding='utf8',errors='replace',timeout=90,env=env)
    print(p.stdout,p.stderr,flush=True)
    lines=[line[len('OWNED_GAME_PROOF '):] for line in p.stdout.splitlines() if line.startswith('OWNED_GAME_PROOF ')]
    expected={'won':True,'reset_verified':True,'key_events':len(steps),'collected':len(spec['collectibles'])}
    if VARIANT:
        expected.update(key_events=len(steps)-2,boundary_verified=True,mouse_verified=True,
                        touch_verified=True,post_win_guard=True)
    if (p.returncode!=0 or engine_errors(p.stdout+'\n'+p.stderr) or len(lines)!=1
            or json.loads(lines[0])!=expected or 'Godot Engine v4.8.stable.official.6b1d9928d' not in p.stdout):
        raise ValueError('Real Godot runtime did not prove exact gameplay')
    return dict(expected,engine_version='4.8.stable.official.6b1d9928d',visual_playtest_verified=False)

def unpack_engine(archive,work):
    if archive.stat().st_size!=70001334 or sha(archive.read_bytes())!=GODOT_ZIP_SHA:
        raise ValueError('Pinned official Windows Godot archive differs')
    dest=work/'engine';dest.mkdir()
    with zipfile.ZipFile(archive) as z:
        if len(z.namelist())!=len(GODOT_FILES) or set(z.namelist())!=GODOT_FILES:
            raise ValueError('Unexpected Godot archive members')
        for name in GODOT_FILES:
            with (dest/name).open('xb') as f:f.write(z.read(name))
    return dest/'Godot_v4.8-stable_win64_console.exe'

def child(work,out):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true'
            or not ROOT.is_relative_to(temp) or not work.resolve(strict=True).is_relative_to(temp)
            or out.resolve().parent!=work.resolve() or out.exists() or not smoke_verified('janus',ROOT)):
        raise ValueError('Expected installed hosted native role')
    with out.open('x',encoding='utf8') as f:json.dump(native_draft(work),f,indent=2)

def exercise(record,proof,archive):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-grid-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);out=work/'native.json'
        exe=unpack_engine(archive,work)
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(work),str(out)]+(['--variant'] if VARIANT else []),
            cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=720)
        print(p.stdout[-16000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Native grid role failed')
        r=json.loads(out.read_text('utf8'))
        if r['role']!='janus' or r['revision']!=ALL_PROFILES['janus'][2] or type(r['pid']) is not int or r['pid']<=0:
            raise ValueError('Unexpected native role identity')
        trace=verify_native_trace(r['draft'],r['native_calls']);raw,data=verify_zip(work/'project',r)
        observed=engine_check(exe,work,r['draft']['spec'],data)
        with proof.with_name('Native-grid-game-varied.zip' if VARIANT else 'Native-grid-game.zip').open('xb') as f:f.write(raw)
        return dict(platform='win32',scope='installed-native-grid-and-real-godot',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=r,trace=trace,gameplay=observed,
            artifact_sha256=sha(raw),godot_archive_sha256=GODOT_ZIP_SHA,
            fixture_profile='varied' if VARIANT else 'baseline',production_broker_verified=False,whole_release_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv) not in (4,5) or (len(sys.argv)==5 and sys.argv[4]!='--variant'):raise ValueError('Expected child workspace and proof')
        configure(len(sys.argv)==5)
        child(Path(sys.argv[2]),Path(sys.argv[3]));return
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('archive',type=Path);parser.add_argument('--capped',action='store_true');parser.add_argument('--variant',action='store_true');args=parser.parse_args();configure(args.variant)
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    archive=args.archive.resolve(strict=True)
    if not archive.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve(strict=True)):raise ValueError('Expected runner temp archive')
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof,archive)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof),str(archive)]+(['--variant'] if VARIANT else []),cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-16000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()

