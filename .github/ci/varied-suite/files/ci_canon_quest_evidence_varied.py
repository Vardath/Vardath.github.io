"""Independent synthetic book-to-game canon quest verification and Godot probe."""
from __future__ import annotations
import hashlib,io,json,os,subprocess,zipfile
from collections import deque
from pathlib import Path
from deepthort_local import canon_quest as quest
from deepthort_local.chat_action_router import typed_model_json
from deepthort_local.godot_integration import engine_errors
PASSAGE='Beneath the floating observatory, a copper bell kept the sea’s oldest promise.'
BOOK=('Chapter seven. The apprentice climbed the tower. '+PASSAGE+' At dusk the lantern flickered.').encode()
REQUEST=('Build branch-aware canon quest from chronicle.json and excerpt.txt. Origin branch first year 820; target branch changed year 320. '
         'Artifact id scroll-9; publication subject tower-edition. 6 by 6 maps each, 3 walls each. Save quest.zip.')
def sha(raw):return hashlib.sha256(raw).hexdigest()
def ledger_fixture():
    def event(id,branch,year,kind,subject,prop,value):
        return dict(id=id,branch=branch,year=year,kind=kind,subject=subject,property=prop,value=value)
    data=dict(schema='cobble-branch-ledger-v1',branches=[dict(id='first',parent=None,fork_year=None),dict(id='changed',parent='first',fork_year=250)],
        events=[event('pub-first','first',780,'fact','tower-edition','publication','published'),
          event('pub-changed','changed',320,'fact','tower-edition','publication','unwritten'),
          event('source-first','first',780,'artifact','scroll-9','origin','first'),
          event('text-first','first',780,'artifact','scroll-9','passage',PASSAGE),
          event('source-changed','changed',320,'artifact','scroll-9','origin','first'),
          event('text-changed','changed',320,'artifact','scroll-9','passage',PASSAGE),
          event('other-first','first',250,'fact','archive','color','blue'),
          event('other-changed','changed',320,'fact','archive','color','green')])
    return json.dumps(data).encode()

def verify_quest(raw,draft,calls,ledger,book,receipt):
    if ledger!=ledger_fixture() or book!=BOOK or draft['output']!='quest.zip' or not 1<=len(calls)<=3 or any(c['generation'].get('budget_observed') is not True for c in calls):
        raise ValueError('Actual scoped native source and output proof missing')
    if len(calls)<=2:
        if typed_model_json(calls[-1]['answer'])!=draft:raise ValueError('Native quest design changed')
    else:
        previous=typed_model_json(calls[-2]['answer'])
        for answer in calls[:2]:
            try:quest.checked_request(typed_model_json(answer['answer'])['spec'],REQUEST)
            except (ValueError,TypeError,KeyError):pass
            else:raise ValueError('Unnecessary native layout replacement')
        options=quest.layout_options(previous['spec'],REQUEST)
        pick=typed_model_json(calls[-1]['answer'])
        if set(pick)!={'choice'} or type(pick['choice']) is not int or not 1<=pick['choice']<=len(options) or draft!={'spec':options[pick['choice']-1],'output':previous['output']}:
            raise ValueError('Native quest layout choice not preserved')
    spec=quest.checked_request(draft['spec'],REQUEST)
    if any(spec[which]['width']!=6 or spec[which]['height']!=6 or len(spec[which]['walls'])!=3 for which in ('origin_map','target_map')):
        raise ValueError('Requested varied map dimensions or wall counts changed')
    if (spec['canon'],spec['manuscript'])!=('chronicle.json','excerpt.txt'):
        raise ValueError('Selected source changed')
    expected,data=quest.generate(spec,ledger,book)
    if raw!=expected or receipt['sha256']!=sha(raw) or receipt['canon_changed'] is not False or receipt['manuscript_changed'] is not False:
        raise ValueError('Generated quest artifact or authority differs')
    if (data['passage']!=PASSAGE or data['records']['origin']['publication']['id']!='pub-first' or data['records']['target']['publication']['id']!='pub-changed'
            or data['records']['target']['artifact_origin']['id']!='source-changed' or data['records']['target']['passage']['id']!='text-changed'
            or receipt['ledger_sha256']!=sha(ledger) or receipt['manuscript_sha256']!=sha(book) or receipt['passage_sha256']!=sha(PASSAGE.encode())):
        raise ValueError('Exact canon provenance mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names={'project.godot','quest.tscn','quest.gd','quest.json'}
        if len(z.namelist())!=len(names) or set(z.namelist())!=names or z.testzip() is not None:
            raise ValueError('Unexpected quest archive')
        return {n:z.read(n) for n in z.namelist()},data

def route(level,start,goal):
    start=tuple(start);goal=tuple(goal);walls=set(map(tuple,level['walls']))
    q=deque([(start,[])]);seen={start}
    while q:
        p,steps=q.popleft()
        if p==goal:return steps
        for label,(dx,dy) in [('KEY_RIGHT',(1,0)),('KEY_DOWN',(0,1)),('KEY_LEFT',(-1,0)),('KEY_UP',(0,-1))]:
            n=(p[0]+dx,p[1]+dy)
            if 0<=n[0]<level['width'] and 0<=n[1]<level['height'] and n not in seen and n not in walls:
                seen.add(n);q.append((n,steps+[label]))
    raise ValueError('Invalid dynamic quest route')

PROBE='''extends SceneTree
func _initialize():
    call_deferred("exercise")
func key(scene,code):
    var event=InputEventKey.new()
    event.keycode=code
    event.pressed=true
    scene._unhandled_input(event)
func exercise():
    var scene=load("res://quest.tscn").instantiate()
    root.add_child(scene)
    await process_frame
    for code in [PORTAL_DIRECT]:
        key(scene,code)
    key(scene,KEY_E)
    # A direct route can cross the artifact cell; test the blocked portal in
    # a separate fresh world with a path avoiding that cell if one exists.
    if scene.carried:
        push_error("Direct test path unexpectedly acquired the artifact")
        quit(9)
        return
    if scene.era != 0:
        push_error("Portal allowed without artifact")
        quit(1)
        return
    scene.queue_free()
    await process_frame
    scene=load("res://quest.tscn").instantiate()
    root.add_child(scene)
    await process_frame
    for code in [ARTIFACT_PATH]:
        key(scene,code)
    if not scene.carried or scene.get_node("Passage").text != scene.data.passage:
        push_error("Artifact was not discovered verbatim")
        quit(2)
        return
    for code in [PORTAL_PATH]:
        key(scene,code)
    key(scene,KEY_E)
    if scene.era != 1 or not scene.carried or scene.data.records.target.publication.value != "unwritten":
        push_error("Branch or carried artifact failed")
        quit(3)
        return
    key(scene,KEY_F5)
    scene.queue_free()
    await process_frame
    scene=load("res://quest.tscn").instantiate()
    root.add_child(scene)
    await process_frame
    if scene.carried or scene.era != 0:
        quit(4)
        return
    key(scene,KEY_F9)
    if scene.era != 1 or not scene.carried or scene.player != scene.point(scene.data.target_map.start) or scene.get_node("Passage").text != scene.data.passage:
        push_error("Reload failed")
        quit(5)
        return
    for code in [TARGET_PATH]:
        key(scene,code)
    key(scene,KEY_E)
    if not scene.won or scene.era != 1 or not scene.carried:
        push_error("Archive goal failed")
        quit(6)
        return
    var save = FileAccess.open(scene.SAVE, FileAccess.WRITE)
    save.store_string(JSON.stringify({"identity":scene.identity,"era":1,"player":[0,0],"carried":false,"won":false}))
    save.close()
    if scene.load_game():
        push_error("Invalid branch save admitted")
        quit(7)
        return
    if not scene.won or not scene.carried:
        push_error("Invalid save disturbed live game")
        quit(8)
        return
    DirAccess.remove_absolute(ProjectSettings.globalize_path(scene.SAVE))
    print("QUEST_PROOF " + JSON.stringify({"pickup":true,"unwritten_local_edition":true,"branch_crossed":true,"reopened_save":true,"archive":true,"bad_save_rejected":true,"portal_guard_checked":true}))
    scene.queue_free()
    await process_frame
    quit()
'''
def exercise_engine(exe,work,pack,data):
    p=Path(work)/'quest-engine';p.mkdir()
    for name,raw in pack.items():
        if Path(name).name!=name:raise ValueError('Unexpected archive filename')
        (p/name).write_bytes(raw)
    o,t=data['origin_map'],data['target_map']
    try:direct=route(dict(o,walls=o['walls']+[o['artifact_cell']]),o['start'],o['goal'])
    except ValueError:
        # If the artifact is an unavoidable chokepoint, the initial interaction
        # is still tested without possession, but full portal-without-item
        # proof is required by this fixture and the model should revise.
        raise ValueError('Fixture must have a portal route avoiding the artifact to test possession gate')
    moves={'PORTAL_DIRECT':direct,'ARTIFACT_PATH':route(o,o['start'],o['artifact_cell']),
        'PORTAL_PATH':route(o,o['artifact_cell'],o['goal']),'TARGET_PATH':route(t,t['start'],t['goal'])}
    script=PROBE
    for name,seq in moves.items():script=script.replace(name,','.join(seq))
    (p/'probe.gd').write_text(script,encoding='utf8')
    env=dict(os.environ,XDG_CACHE_HOME=str(p/'cache'),XDG_DATA_HOME=str(p/'data'),XDG_CONFIG_HOME=str(p/'config'))
    # Isolate Godot save data from the other hosted synthetic fixtures.
    env['APPDATA']=str(p/'appdata')
    proc=subprocess.run([str(exe),'--headless','--path',str(p),'--script','res://probe.gd','--quit-after','500'],
        timeout=90,capture_output=True,text=True,encoding='utf8',errors='replace',env=env)
    print(proc.stdout,proc.stderr,flush=True)
    lines=[x[len('QUEST_PROOF '):] for x in proc.stdout.splitlines() if x.startswith('QUEST_PROOF ')]
    expected={'pickup':True,'unwritten_local_edition':True,'branch_crossed':True,'reopened_save':True,'archive':True,'bad_save_rejected':True,'portal_guard_checked':True}
    if proc.returncode!=0 or engine_errors(proc.stdout+'\n'+proc.stderr) or len(lines)!=1 or json.loads(lines[0])!=expected or 'Godot Engine v4.8.stable.official.6b1d9928d' not in proc.stdout:
        raise ValueError('Actual Godot branch quest failed')
    return dict(expected,synthetic_scope=True,visual_quality_verified=False,whole_game_verified=False)
