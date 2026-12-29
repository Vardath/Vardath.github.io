"""Reviewed, editable low-poly Godot instrument performance scene from a custom score.

Geometry and material design are explicit model parameters. The bundled runtime
uses score-sample timing for motion, and plays the exact synthesized full mix.
No claim of physical acoustic radiation simulation or artist-reviewed quality.
"""
from __future__ import annotations
import argparse,hashlib,io,json,math,re,sys,wave,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import instrumental_synthesis as synth,typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file

SCHEMA='cobble-instrument-stage-v1'
SHAPES=('sphere','cylinder','box','torus')
AXES=('x','y','z')
def ident(x):return isinstance(x,str) and re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}',x) is not None
def vec(v,n,lo,hi):return isinstance(v,list) and len(v)==n and all(synth.number(x,lo,hi) for x in v)
def checked(s):
    if not isinstance(s,dict) or set(s) not in ({'synthesis','designs'},{'synthesis','designs','synthesis_sha256'}) or not isinstance(s['synthesis'],str):
        raise ValueError('Expected existing custom synthesis specification and designs')
    if 'synthesis_sha256' in s and (not isinstance(s['synthesis_sha256'],str) or not re.fullmatch('[0-9a-f]{64}',s['synthesis_sha256'])):
        raise ValueError('Invalid reviewed synthesis digest')
    rows=s['designs']
    if not isinstance(rows,list) or not 1<=len(rows)<=4:raise ValueError('One to four instrument designs')
    ids=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'id','description','pieces','exciter','axis','degrees'}:
            raise ValueError('Design requires id, description, pieces and animation')
        if not ident(row['id']) or row['id'] in ids or not isinstance(row['description'],str) or not 1<=len(row['description'])<=160 or not row['description'].isprintable():
            raise ValueError('Unique profile ID and concise physical design required')
        ids.add(row['id']);pieces=row['pieces']
        if not isinstance(pieces,list) or not 2<=len(pieces)<=8:raise ValueError('Two to eight editable primitive pieces')
        for p in pieces:
            if not isinstance(p,dict) or set(p)!={'shape','position','scale','color','roughness'} or p['shape'] not in SHAPES or not vec(p['position'],3,-3,3) or not vec(p['scale'],3,.05,3) or not vec(p['color'],3,0,1) or not synth.number(p['roughness'],.05,1):
                raise ValueError('Invalid bounded geometry/material parameters')
        if type(row['exciter']) is not int or not 0<=row['exciter']<len(pieces) or row['axis'] not in AXES or not synth.number(row['degrees'],3,90):
            raise ValueError('Explicit bounded exciter animation required')
    return s

def context(raw):
    from deepthort_local.structured_source import strict_json
    spec=synth.checked(strict_json(raw.decode('utf-8')))
    if spec.get('stem') is not None or spec.get('shared_mix') is not True or any(v['timbre']!='custom' for v in spec['voices']):
        raise ValueError('Use full shared mix specification with custom instrument profiles')
    ids=[v['profile']['id'] for v in spec['voices']]
    if len(set(ids))!=len(ids) or len(ids)>4:raise ValueError('Unique custom instruments required')
    return spec

def paths(root,spec,exclude):
    # Canonical selected project root, retaining every descendant source guard.
    root=Path(root).resolve(strict=True)
    checked(spec)
    source=guard.path_for(root,spec['synthesis'],exclude,{'.json'},exists=True)
    raw=guard.read_bound(source,32768)
    if 'synthesis_sha256' in spec and hashlib.sha256(raw).hexdigest()!=spec['synthesis_sha256']:
        raise ValueError('Instrument profile changed after design preparation')
    cfg=context(raw)
    midi=guard.path_for(root,cfg['midi'],exclude,{'.mid','.midi'},exists=True)
    return [source,midi]
def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards'])!=3:
        raise ValueError('Expected exact reviewed scene specification plus synthesis and MIDI guards')
    spec,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.zip')
    inputs=paths(Path(root).resolve(strict=True),spec,plan['exclude'])
    if any(snapshot_file(p)!=g for p,g in zip(inputs,plan['guards'][1:])):
        raise ValueError('Original instrument source changed')
    return spec,dst,inputs

def geometry_signature(design):
    return json.dumps(sorted((p['shape'],tuple(num(x) for x in p['position']),tuple(num(x) for x in p['scale'])) for p in design['pieces']),sort_keys=True)


def reviewed_assets(spec,cfg,midi):
    checked(spec)
    profiles=[v['profile'] for v in cfg['voices']]
    if [p['id'] for p in profiles]!=[d['id'] for d in spec['designs']]:
        raise ValueError('Design IDs and order must match the source custom profile IDs')
    # Reject exact duplicate geometry across independently named instruments.
    geometries=[geometry_signature(d) for d in spec['designs']]
    if len(set(geometries))!=len(geometries):
        raise ValueError('Distinct instruments must not share identical geometry')
    jobs,frames,data=synth.schedule(midi,cfg)
    return profiles,jobs,frames,data

def num(v):return format(float(v),'.9g')
def v3(v):return 'Vector3('+', '.join(map(num,v))+')'
def color(v):return 'Color('+', '.join(map(num,v))+', 1)'
def scene_text(designs):
    resources=[];nodes=['[node name="InstrumentStage" type="Node3D"]','script = ExtResource("runtime")']
    for i,row in enumerate(designs):
        prefix='Instrument%d'%i
        nodes+=['','[node name="'+prefix+'" type="Node3D" parent="."]','position = '+v3([(i-(len(designs)-1)/2)*8,0,0])]
        for j,p in enumerate(row['pieces']):
            key=f'{i}_{j}';mat='mat'+key;mesh='mesh'+key;gradient='gradient'+key;texture='texture'+key
            shape={'sphere':'SphereMesh','cylinder':'CylinderMesh','box':'BoxMesh','torus':'TorusMesh'}[p['shape']]
            # Godot primitive meshes preserve editability; fixed low mesh density.
            props={'sphere':['radial_segments = 12','rings = 6'],'cylinder':['radial_segments = 12','rings = 1'],
                'torus':['rings = 12','ring_segments = 8'],'box':[]}[p['shape']]
            dark=[v*.65 for v in p['color']]
            light=[min(1,v*1.15+.04) for v in p['color']]
            resources+=['','[sub_resource type="Gradient" id="'+gradient+'"]',
                'colors = PackedColorArray('+', '.join(map(num,[*dark,1,*light,1]))+')',
                '', '[sub_resource type="GradientTexture2D" id="'+texture+'"]',
                'gradient = SubResource("'+gradient+'")','width = 16','height = 16',
                '', '[sub_resource type="StandardMaterial3D" id="'+mat+'"]','albedo_texture = SubResource("'+texture+'")','roughness = '+num(p['roughness']),
                '','[sub_resource type="'+shape+'" id="'+mesh+'"]','material = SubResource("'+mat+'")',*props]
            name='Exciter' if j==row['exciter'] else f'Piece{j}'
            nodes+=['','[node name="'+name+'" type="MeshInstance3D" parent="'+prefix+'"]','mesh = SubResource("'+mesh+'")',
                'position = '+v3(p['position']),'scale = '+v3(p['scale'])]
    nodes+=['','[node name="Performance" type="AudioStreamPlayer" parent="."]',
        '', '[node name="Camera" type="Camera3D" parent="."]','position = Vector3(0, 3, 24)',
        'rotation_degrees = Vector3(-7, 0, 0)','projection = 1','size = '+num(max(12,len(designs)*8+4)),'current = true',
        '', '[node name="KeyLight" type="DirectionalLight3D" parent="."]','rotation_degrees = Vector3(-35, -25, 0)','light_energy = 1.3',
        '', '[node name="FillLight" type="DirectionalLight3D" parent="."]','rotation_degrees = Vector3(-15, 135, 0)','light_energy = 0.55']
    return '\n'.join(['[gd_scene load_steps='+str(2+sum(4*len(d['pieces']) for d in designs))+' format=3]',
        '', '[ext_resource type="Script" path="res://stage.gd" id="runtime"]',*resources,'',*nodes,''])

PROJECT='''config_version=5
[application]
config/name="Instrument performance"
run/main_scene="res://stage.tscn"
[rendering]
renderer/rendering_method="gl_compatibility"
renderer/rendering_method.mobile="gl_compatibility"
'''
RUNTIME='''extends Node3D
var metadata: Dictionary
var player: AudioStreamPlayer
var last_sample := 0
var output_latency := 0.0
func _ready():
    metadata = JSON.parse_string(FileAccess.get_file_as_string("res://performance.json"))
    player = $Performance
    player.stream = AudioStreamWAV.load_from_buffer(FileAccess.get_file_as_bytes("res://mix.wav"))
    output_latency = AudioServer.get_output_latency()
    player.play()
func _process(_delta):
    if player.playing:
        var playback_seconds = player.get_playback_position() + AudioServer.get_time_since_last_mix()
        var observed = roundi(maxf(0.0, playback_seconds - output_latency) * float(metadata.sample_rate))
        last_sample = maxi(last_sample, observed)
        pose_at_sample(last_sample)
    else:
        pose_at_sample(-1)
func pose_at_sample(sample: int):
    for i in range(metadata.instruments.size()):
        var d = metadata.instruments[i]
        var node = get_node("Instrument%d/Exciter" % i)
        var angle = 0.0
        for interval in d.intervals:
            if sample >= int(interval[0]) and sample < int(interval[1]):
                var t = float(sample - int(interval[0])) / float(int(interval[1]) - int(interval[0]))
                angle = maxf(angle, sin(PI * t) * deg_to_rad(float(d.degrees)))
        var pose = Vector3.ZERO
        if d.axis == "x":
            pose.x = angle
        elif d.axis == "y":
            pose.y = angle
        else:
            pose.z = angle
        node.rotation = pose
'''
def bundle(spec,cfg,midi):
    profiles,jobs,frames,data=reviewed_assets(spec,cfg,midi)
    mix,info=synth.render(midi,cfg)
    entries={'project.godot':PROJECT.encode(),'stage.tscn':scene_text(spec['designs']).encode(),'stage.gd':RUNTIME.encode(),'mix.wav':mix,
             'score.mid':midi,'synthesis.json':(json.dumps(cfg,sort_keys=True)+'\n').encode(),
             'design.json':(json.dumps(spec,sort_keys=True)+'\n').encode()}
    items=[]
    for i,(d,profile,part) in enumerate(zip(spec['designs'],profiles,data['parts'])):
        stem,proof=synth.render(midi,dict(cfg,stem=part['name']))
        if proof['frames']!=frames or proof['shared_gain']!=info['shared_gain']:raise ValueError('Stem timing or gain mismatch')
        filename=f'stem-{i}.wav';entries[filename]=stem
        items.append(dict(id=profile['id'],part=part['name'],profile=profile,description=d['description'],axis=d['axis'],degrees=d['degrees'],
                          intervals=[[a,b] for a,b,_,_,_,p in jobs if p==part['name']],stem=filename,stem_sha256=hashlib.sha256(stem).hexdigest(),
                          mesh_pieces=len(d['pieces'])))
    meta=dict(sample_rate=synth.RATE,frames=frames,bpm=data['bpm'],composition_sha256=hashlib.sha256(midi).hexdigest(),
              mix_sha256=hashlib.sha256(mix).hexdigest(),instruments=items)
    entries['performance.json']=(json.dumps(meta,sort_keys=True)+'\n').encode()
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        for key,value in sorted(entries.items()):
            info=zipfile.ZipInfo(key,date_time=(1980,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;z.writestr(info,value)
    raw=stream.getvalue()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if set(z.namelist())!=set(entries) or z.testzip() is not None or any(z.read(k)!=v for k,v in entries.items()):
            raise ValueError('Instrument archive round trip failed')
    return raw,meta

def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.zip')
    inputs=paths(Path(plan['root']),spec,plan['exclude'])
    plan['guards'].extend(snapshot_file(p) for p in inputs)
    _,_,inputs=validate(root,plan)
    cfg=context(guard.exact(inputs[0],plan['guards'][1],32768));midi=guard.exact(inputs[1],plan['guards'][2],32768)
    profiles,jobs,frames,data=reviewed_assets(spec,cfg,midi)
    return plan,dict(spec,instrument_ids=[p['id'] for p in profiles],duration_seconds=frames/synth.RATE,
        scope='Editable low-poly Godot performance scene, actual synthesized mix and synchronized stems; no automatic engine execution.')
def execute(root,plan):
    spec,dst,inputs=validate(root,plan);cfg=context(guard.exact(inputs[0],plan['guards'][1],32768))
    midi=guard.exact(inputs[1],plan['guards'][2],32768);raw,meta=bundle(spec,cfg,midi)
    sha=guard.publish(raw,dst,lambda:validate(root,plan))
    return dict(schema=SCHEMA,status='editable_instrument_stage_generated',output=plan['output'],sha256=sha,source_unchanged=True,
                performance=meta,engine_executed=False,visual_quality_verified=False,listening_verified=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Invalid reviewed performance scene request'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
