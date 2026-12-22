"""Reviewed two-era, branch-aware playable Godot quest from exact approved fiction.

The artifact's immutable text originates in a reviewed manuscript. Branch
publication status is read from the ledger, never inferred from possession.
Game save state records physical possession and branch separately.
"""
from __future__ import annotations
import argparse, hashlib, io, json, re, sys, zipfile
from collections import deque
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon, typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file
SCHEMA='cobble-canon-quest-v1'

def checked(s):
    keys={'canon','manuscript','title','origin_branch','origin_year','target_branch','target_year','artifact','publication_subject','origin_map','target_map'}
    if not isinstance(s,dict) or set(s)!=keys or not all(canon.string(s[k],300) for k in ('canon','manuscript')):
        raise ValueError('Expected exact canon, manuscript and two branch maps')
    if not isinstance(s['title'],str) or not re.fullmatch('[A-Za-z0-9][A-Za-z0-9 ._-]{0,79}',s['title']):
        raise ValueError('Invalid quest title')
    if not all(canon.identifier(s[k]) for k in ('origin_branch','target_branch','artifact','publication_subject')) or s['origin_branch']==s['target_branch']:
        raise ValueError('Choose distinct branch IDs and exact subjects')
    if not all(canon.year(s[k]) for k in ('origin_year','target_year')) or s['origin_year']==s['target_year']:
        raise ValueError('Choose two distinct era years')
    for name in ('origin_map','target_map'):
        level=s[name]
        expected={'width','height','start','goal','walls'}|({'artifact_cell'} if name=='origin_map' else set())
        if not isinstance(level,dict) or set(level)!=expected:raise ValueError('Invalid quest map '+name)
        w,h=level['width'],level['height']
        if type(w) is not int or type(h) is not int or not 5<=w<=12 or not 5<=h<=10:
            raise ValueError('Bounded quest map size required')
        def point(v):
            if not isinstance(v,list) or len(v)!=2 or any(type(x) is not int for x in v) or not 0<=v[0]<w or not 0<=v[1]<h:
                raise ValueError('Point outside quest map')
            return tuple(v)
        start=point(level['start']);goal=point(level['goal'])
        if not isinstance(level['walls'],list) or len(level['walls'])>w*h:raise ValueError('Invalid walls')
        blocked=set(map(point,level['walls']))
        objectives=[goal]+([point(level['artifact_cell'])] if name=='origin_map' else [])
        if len(blocked)!=len(level['walls']) or len(set([start,*objectives]))!=len(objectives)+1 or any(x in blocked for x in [start,*objectives]):
            raise ValueError('Overlapping quest cells')
        seen={start};q=deque([start])
        while q:
            x,y=q.popleft()
            for p in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if 0<=p[0]<w and 0<=p[1]<h and p not in blocked and p not in seen:seen.add(p);q.append(p)
        if not set(objectives)<=seen:raise ValueError('Every quest objective must be reachable')
    return s

def checked_request(s,request):
    checked(s)
    for part in ('origin','target'):
        matches=re.findall(r'\b'+part+r' branch ([A-Za-z0-9._-]+) year (-?\d+)\b',request,re.I)
        if len(set(matches))==1:
            branch,year=matches[0]
            if s[part+'_branch']!=branch or s[part+'_year']!=int(year):
                raise ValueError('Quest changed explicit branch/year')
    for key,term in [('artifact','artifact id'),('publication_subject','publication subject')]:
        matches=re.findall(r'\b'+term+r' ([A-Za-z0-9_-]+)\b',request,re.I)
        if len(set(matches))==1 and s[key]!=matches[0]:raise ValueError('Quest changed explicit '+term)
    return s


def layout_options(s,request,limit=4):
    """Finite valid layout alternatives; preserve authored narrative/identity and objective cells."""
    import random
    import copy
    dims=re.findall(r'\b(\d+) by (\d+) maps? each\b',request,re.I)
    counts=re.findall(r'\b(\d+) walls each\b',request,re.I)
    if len(set(dims))!=1 or len(set(counts))!=1 or not isinstance(s,dict):return []
    w,h=map(int,dims[0]);count=int(counts[0])
    if not 5<=w<=12 or not 5<=h<=10 or not 0<=count<w*h-3:return []
    maps=[]
    for name in ('origin_map','target_map'):
        try:
            level=s[name];points=[tuple(level[k]) for k in ('start','goal')+ (('artifact_cell',) if name=='origin_map' else ())]
        except (TypeError,KeyError):return []
        if any(len(p)!=2 or any(type(x) is not int for x in p) or not 0<=p[0]<w or not 0<=p[1]<h for p in points) or len(set(points))!=len(points):return []
        maps.append((name,[p for p in ((x,y) for y in range(h) for x in range(w)) if p not in points]))
    rng=random.Random(int(hashlib.sha256(request.encode()).hexdigest()[:16],16))
    def portal_without_artifact(o):
        start=tuple(o['start']);goal=tuple(o['goal']);blocked=set(map(tuple,o['walls']))|{tuple(o['artifact_cell'])}
        seen={start};q=deque([start])
        while q:
            x,y=q.popleft()
            for pos in ((x-1,y),(x+1,y),(x,y-1),(x,y+1)):
                if 0<=pos[0]<w and 0<=pos[1]<h and pos not in blocked and pos not in seen:seen.add(pos);q.append(pos)
        return goal in seen
    choices=[];seen=set()
    for _ in range(128):
        proposed=copy.deepcopy(s)
        for name,free in maps:
            proposed[name].update(width=w,height=h,walls=[list(p) for p in sorted(rng.sample(free,count))])
        if count and proposed['origin_map']['walls']==proposed['target_map']['walls']:continue
        try:checked_request(proposed,request)
        except ValueError:continue
        if not portal_without_artifact(proposed['origin_map']):continue
        key=json.dumps([proposed['origin_map'],proposed['target_map']],sort_keys=True)
        if key in seen:continue
        seen.add(key);choices.append(proposed)
        if len(choices)>=limit:break
    return choices


def paths(root,s,exclude):
    return [guard.path_for(root,s['canon'],exclude,{'.json'},exists=True),
            guard.path_for(root,s['manuscript'],exclude,{'.txt','.md'},exists=True)]

def evidence(s,raw,manuscript):
    checked(s);branches,events=canon.ledger(raw)
    origin,target=s['origin_branch'],s['target_branch']
    if target not in branches or branches[target]['parent']!=origin:
        raise ValueError('This two-era quest requires a direct alternate branch')
    artifact=s['artifact'];pub=s['publication_subject']
    rows={}
    for label,branch,year in [('origin',origin,s['origin_year']),('target',target,s['target_year'])]:
        def fact(kind,subject,prop):
            row=canon.at(branches,events,dict(kind=kind,subject=subject,property=prop,branch=branch,year=year))
            if row is None:raise ValueError('Missing approved '+label+' '+prop+' record')
            return row
        rows[label]={'publication':fact('fact',pub,'publication'),'artifact_origin':fact('artifact',artifact,'origin'),
                     'passage':fact('artifact',artifact,'passage')}
    o,t=rows['origin'],rows['target']
    if o['publication']['value']!='published' or t['publication']['value']!='unwritten':
        raise ValueError('Quest requires explicit published origin and unwritten alternate edition')
    if any(row['artifact_origin']['value']!=origin for row in (o,t)) or o['passage']['value']!=t['passage']['value']:
        raise ValueError('Artifact identity is not preserved across branches')
    # The exact passage must be somewhere inside the actual selected text, not
    # silently substituted with a model's paraphrase or a ledger-only quotation.
    passage=o['passage']['value'];text=manuscript.decode('utf-8-sig')
    if len(passage)>1000 or text.count(passage)!=1:raise ValueError('Exact passage must occur uniquely within the reviewed manuscript')
    return dict(schema=SCHEMA,title=s['title'],ledger_sha256=hashlib.sha256(raw).hexdigest(),
                manuscript_sha256=hashlib.sha256(manuscript).hexdigest(),passage=passage,
                passage_sha256=hashlib.sha256(passage.encode()).hexdigest(),artifact_id=artifact,
                origin_branch=origin,origin_year=s['origin_year'],target_branch=target,target_year=s['target_year'],
                publication_subject=pub,records=rows,origin_map=s['origin_map'],target_map=s['target_map'])

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards'])!=3:
        raise ValueError('Quest requires reviewed source, canon and manuscript')
    spec,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.zip')
    p=paths(Path(root).resolve(strict=True),spec,plan['exclude'])
    if [snapshot_file(x) for x in p]!=plan['guards'][1:]:raise ValueError('Reviewed book or canon changed')
    return spec,dst,guard.exact(p[0],plan['guards'][1],canon.MAX_LEDGER),guard.exact(p[1],plan['guards'][2],canon.MAX_DRAFT)

PROJECT='''config_version=5
[application]
config/name="Chronicle quest"
run/main_scene="res://quest.tscn"
[display]
window/size/viewport_width=720
window/size/viewport_height=560
window/stretch/mode="canvas_items"
[rendering]
renderer/rendering_method="gl_compatibility"
'''
SCENE='''[gd_scene load_steps=2 format=3]
[ext_resource type="Script" path="res://quest.gd" id="1"]
[node name="ChronicleQuest" type="Node2D"]
script = ExtResource("1")
[node name="Status" type="Label" parent="."]
offset_right = 710.0
offset_bottom = 60.0
[node name="Passage" type="Label" parent="."]
offset_top = 400.0
offset_right = 710.0
offset_bottom = 550.0
autowrap_mode = 3
'''
RUNTIME='''extends Node2D
const SAVE = "user://chronicle-quest-save.json"
const CELL = 32
const OFFSET = Vector2(12, 72)
var data: Dictionary
var era := 0
var player := Vector2i.ZERO
var carried := false
var won := false
var identity := ""

func _ready():
    var manifest = FileAccess.get_file_as_string("res://quest.json")
    identity = manifest.sha256_text()
    data = JSON.parse_string(manifest)
    player = point(data.origin_map.start)
    refresh()

func point(v) -> Vector2i:
    return Vector2i(int(v[0]), int(v[1]))

func level_for(index: int) -> Dictionary:
    return data.origin_map if index == 0 else data.target_map

func inside(p: Vector2i, level: Dictionary) -> bool:
    if p.x < 0 or p.y < 0 or p.x >= int(level.width) or p.y >= int(level.height):
        return false
    for wall in level.walls:
        if p == point(wall):
            return false
    return true

func refresh():
    var state = data.records.origin if era == 0 else data.records.target
    var year = int(data.origin_year) if era == 0 else int(data.target_year)
    var branch = data.origin_branch if era == 0 else data.target_branch
    $Status.text = "%s | Year %s | Local edition: %s\\nArrows: move; E: cross/archive; F5: save; F9: load" % [branch,year,state.publication.value]
    if won:
        $Status.text += "\\nQuest complete: carried copy archived"
    $Passage.text = data.passage if carried else "Find the copy before crossing."
    queue_redraw()

func move(delta: Vector2i):
    if won:
        return
    var level = level_for(era)
    var dest = player + delta
    if not inside(dest, level):
        return
    player = dest
    if era == 0 and player == point(level.artifact_cell):
        carried = true
    refresh()

func interact():
    var level = level_for(era)
    if won or not carried or player != point(level.goal):
        return
    if era == 0:
        era = 1
        player = point(data.target_map.start)
    else:
        won = true
    refresh()

func save_game() -> bool:
    var f = FileAccess.open(SAVE, FileAccess.WRITE)
    if f == null:
        return false
    f.store_string(JSON.stringify({"identity":identity,"era":era,"player":[player.x,player.y],"carried":carried,"won":won}))
    f.close()
    return true

func load_game() -> bool:
    if not FileAccess.file_exists(SAVE):
        return false
    var saved = JSON.parse_string(FileAccess.get_file_as_string(SAVE))
    if not saved is Dictionary or saved.size() != 5 or saved.get("identity") != identity:
        return false
    var e = saved.get("era")
    var p = saved.get("player")
    var c = saved.get("carried")
    var w = saved.get("won")
    if not (e is float or e is int) or (e != 0 and e != 1) or not p is Array or p.size() != 2 or not c is bool or not w is bool:
        return false
    for coord in p:
        if not (coord is float or coord is int) or not is_finite(float(coord)) or coord != int(coord):
            return false
    var v = point(p)
    var map = level_for(int(e))
    if not inside(v,map) or (e == 1 and not c) or (w and (e != 1 or v != point(map.goal) or not c)):
        return false
    if e == 0 and v == point(map.artifact_cell) and not c:
        return false
    era = int(e)
    player = v
    carried = c
    won = w
    refresh()
    return true

func _unhandled_input(event):
    if event is InputEventKey and event.pressed and not event.echo:
        match event.keycode:
            KEY_UP: move(Vector2i.UP)
            KEY_DOWN: move(Vector2i.DOWN)
            KEY_LEFT: move(Vector2i.LEFT)
            KEY_RIGHT: move(Vector2i.RIGHT)
            KEY_E: interact()
            KEY_F5: save_game()
            KEY_F9: load_game()

func _draw():
    if data.is_empty():
        return
    var level = level_for(era)
    for y in range(int(level.height)):
        for x in range(int(level.width)):
            var pos = Vector2i(x,y)
            var tint = Color(0.17,0.35,0.42) if era == 0 else Color(0.32,0.23,0.46)
            if not inside(pos,level):
                tint = Color(0.08,0.09,0.12)
            if pos == point(level.goal):
                tint = Color(0.5,0.25,0.1)
            if era == 0 and not carried and pos == point(level.artifact_cell):
                tint = Color(0.8,0.7,0.2)
            if pos == player:
                tint = Color(0.3,0.8,0.5)
            draw_rect(Rect2(OFFSET + Vector2(pos)*CELL,Vector2(CELL-2,CELL-2)),tint)
'''
def generate(spec,raw,manuscript):
    data=evidence(spec,raw,manuscript)
    files={'project.godot':PROJECT.encode(),'quest.tscn':SCENE.encode(),'quest.gd':RUNTIME.encode(),
           'quest.json':json.dumps(data,ensure_ascii=True,sort_keys=True).encode()}
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for name,blob in sorted(files.items()):
            entry=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED;z.writestr(entry,blob)
    payload=out.getvalue()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        if z.testzip() is not None or set(z.namelist())!=set(files) or any(z.read(k)!=v for k,v in files.items()):
            raise ValueError('Quest archive mismatch')
    return payload,data

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.zip')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),s,plan['exclude']))
    _,_,raw,book=validate(root,plan);data=evidence(s,raw,book)
    return plan,dict(s,exact_passage=data['passage'],ledger_sha256=data['ledger_sha256'],scope='Playable two-era branch quest; no source canon or manuscript changes.')

def execute(root,plan):
    spec,dst,raw,book=validate(root,plan);payload,data=generate(spec,raw,book)
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return dict(status='canon_quest_project_generated',output=plan['output'],sha256=digest,ledger_sha256=data['ledger_sha256'],
                manuscript_sha256=data['manuscript_sha256'],passage_sha256=data['passage_sha256'],canon_changed=False,manuscript_changed=False,game_runtime_verified=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Invalid reviewed canon quest'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
