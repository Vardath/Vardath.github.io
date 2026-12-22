"""Reviewed distance-binned sound propagation bank for local game runtime.

Uses the same physical preview renderer for each reviewed homogeneous path.
Discrete nearest-distance playback at event onset; not a continuous solver.
"""
from __future__ import annotations
import argparse,hashlib,io,json,re,sys,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import acoustic_propagation as acoustic,typed_project_tool as guard

SCHEMA='cobble-acoustic-runtime-bank-v1'
EXTRA=('audio','.wav')
MAX_CLIPS=16

def checked(s):
    if not isinstance(s,dict) or set(s)!={'audio','worlds','reference_distance_m','crossover_hz','listener_low_db','listener_high_db'} or not isinstance(s['audio'],str):
        raise ValueError('Expected source WAV and explicit world profiles')
    worlds=s['worlds']
    if not isinstance(worlds,list) or not 1<=len(worlds)<=4:raise ValueError('One to four worlds')
    ids=set();total=0
    for world in worlds:
        if not isinstance(world,dict) or set(world)!={'id','medium','distances_m','occlusion_db','reflections'}:
            raise ValueError('Each world requires id, medium, distance samples, occlusion, reflections')
        ident=world['id'];dist=world['distances_m']
        if not isinstance(ident,str) or not re.fullmatch('[a-z][a-z0-9_-]{0,31}',ident) or ident in ids:
            raise ValueError('Unique bounded world id required')
        ids.add(ident)
        if not isinstance(dist,list) or not 2<=len(dist)<=5 or not all(acoustic.number(v,.001,2000) for v in dist) or any(a>=b for a,b in zip(dist,dist[1:])):
            raise ValueError('Two to five strictly increasing distance samples')
        if not isinstance(world['medium'],dict) or 'distance_m' in world['medium']:
            raise ValueError('Medium properties must not include conflicting distance')
        for distance in dist:acoustic.checked(path_spec(s,world,distance))
        total+=len(dist)
    if total>MAX_CLIPS:raise ValueError('Distance bank exceeds bounded clip count')
    return s

def checked_request(spec,request):
    checked(spec)
    # Bind explicit common distance list and explicitly enumerated world ids.
    names=re.findall(r'\bworlds?\s*:\s*([a-z][a-z0-9_-]*(?:\s*,\s*[a-z][a-z0-9_-]*){1,3})[.]',request,re.I)
    if len(set(names))==1:
        actual=[w['id'].casefold() for w in spec['worlds']]
        expected=[n.strip().casefold() for n in names[0].split(',')]
        if actual!=expected:raise ValueError('Runtime bank changed explicitly named worlds')
    dist=re.findall(r'\b(?:all use|all worlds use) distances?\s+(\d+(?:\.\d+)?)\s+and\s+(\d+(?:\.\d+)?)\s*m\b',request,re.I)
    if len(set(dist))==1:
        expected=list(map(float,dist[0]))
        if any(w['distances_m']!=expected for w in spec['worlds']):
            raise ValueError('Runtime bank changed explicit shared distance samples')
    return spec


def path_spec(spec,world,distance):
    return dict(audio=spec['audio'],segments=[dict(world['medium'],distance_m=distance)],
        reference_distance_m=spec['reference_distance_m'],crossover_hz=spec['crossover_hz'],
        listener_low_db=spec['listener_low_db'],listener_high_db=spec['listener_high_db'],
        occlusion_db=world['occlusion_db'],reflections=world['reflections'])

def select(manifest,world,distance):
    if not acoustic.number(distance,.001,2000):raise ValueError('Distance outside bank numeric bound')
    row=next((r for r in manifest['worlds'] if r['id']==world),None)
    if row is None:raise ValueError('Unknown world')
    clips=row['clips']
    if distance<clips[0]['distance_m'] or distance>clips[-1]['distance_m']:
        raise ValueError('Distance outside reviewed bank extent')
    return min(clips,key=lambda r:(abs(r['distance_m']-distance),r['distance_m']))

RUNTIME='''extends Node
## Pre-rendered propagation at sampled distances. A caller can use one emitter
## instance per independently playing source. New events replace this voice.
var bank: Dictionary
var player: AudioStreamPlayer
var streams: Dictionary = {}
func _ready():
    bank = JSON.parse_string(FileAccess.get_file_as_string("res://acoustic-bank.json"))
    player = AudioStreamPlayer.new()
    add_child(player)
func clip_for(world: String, distance_m: float) -> Dictionary:
    for row in bank.worlds:
        if row.id != world:
            continue
        var clips = row.clips
        if not is_finite(distance_m) or distance_m < float(clips[0].distance_m) or distance_m > float(clips[-1].distance_m):
            return {}
        var best = clips[0]
        for clip in clips:
            if absf(float(clip.distance_m) - distance_m) < absf(float(best.distance_m) - distance_m):
                best = clip
        return best
    return {}
func play_event(world: String, distance_m: float) -> Dictionary:
    var clip = clip_for(world, distance_m)
    if clip.is_empty():
        return {}
    if not streams.has(clip.file):
        var stream = AudioStreamWAV.load_from_buffer(FileAccess.get_file_as_bytes("res://" + clip.file))
        if stream == null:
            return {}
        # Bound the per-emitter cache, no unbounded PCM accumulation.
        if streams.size() >= 3:
            streams.erase(streams.keys()[0])
        streams[clip.file] = stream
    player.stop()
    player.stream = streams[clip.file]
    player.play()
    return clip
'''
PROJECT='''config_version=5
[application]
config/name="Acoustic propagation bank"
run/main_scene="res://emitter.tscn"
[rendering]
renderer/rendering_method="gl_compatibility"
'''
SCENE='''[gd_scene load_steps=2 format=3]
[ext_resource type="Script" path="res://emitter.gd" id="1"]
[node name="AcousticEmitter" type="Node"]
script = ExtResource("1")
'''

def generate(raw,spec):
    checked(spec);_,rate,ch,frames=acoustic.pcm(raw)
    # Keep storage/CPU predictable: precompute at most 16 clips of a short effect.
    if frames>rate*4:raise ValueError('Runtime bank uses a source effect up to four seconds')
    manifest=dict(schema=SCHEMA,source_sha256=hashlib.sha256(raw).hexdigest(),sample_rate=rate,channels=ch,
        mode='nearest_reviewed_distance_per_event',worlds=[])
    data={'project.godot':PROJECT.encode(),'emitter.gd':RUNTIME.encode(),'emitter.tscn':SCENE.encode(),
        'source.wav':raw,'spec.json':(json.dumps(spec,sort_keys=True)+'\n').encode()}
    total=0
    for i,world in enumerate(spec['worlds']):
        clips=[]
        for j,distance in enumerate(world['distances_m']):
            wav,report=acoustic.render(raw,path_spec(spec,world,distance))
            filename=f'world-{i}-distance-{j}.wav'
            total+=len(wav)
            if total>guard.MAX_OUTPUT:raise ValueError('Runtime bank exceeds total PCM byte bound')
            data[filename]=wav
            clips.append(dict(distance_m=distance,file=filename,sha256=hashlib.sha256(wav).hexdigest(),
                delay_frames=report['delay_frames'],low_gain=report['low_gain'],high_gain=report['high_gain'],
                output_frames=report['output_frames'],blocked_by_vacuum=report['blocked_by_vacuum'],
                peak_pcm=report['peak_pcm']))
        manifest['worlds'].append(dict(id=world['id'],clips=clips))
    data['acoustic-bank.json']=(json.dumps(manifest,sort_keys=True)+'\n').encode()
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w') as z:
        for key,value in sorted(data.items()):
            entry=zipfile.ZipInfo(key,date_time=(1980,1,1,0,0,0));entry.compress_type=zipfile.ZIP_DEFLATED;z.writestr(entry,value)
    payload=buf.getvalue()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        if set(z.namelist())!=set(data) or z.testzip() is not None or any(z.read(k)!=v for k,v in data.items()):
            raise ValueError('Acoustic bank archive mismatch')
    return payload,manifest

def validate(root,plan):return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.zip',extra=EXTRA)
def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.zip',extra=EXTRA)
    _,_,path=validate(root,plan);_,rate,_,frames=acoustic.pcm(guard.exact(path,plan['guards'][1],guard.MAX_INPUT))
    if frames>rate*4:raise ValueError('Runtime bank uses a source effect up to four seconds')
    predictions={w['id']:[acoustic.predict(path_spec(spec,w,d),rate) for d in w['distances_m']] for w in spec['worlds']}
    return plan,dict(spec,predictions=predictions,scope='Discrete precomputed homogeneous world sound profiles, nearest reviewed distance per new event. No live continuous path simulation.')
def execute(root,plan):
    spec,dst,path=validate(root,plan)
    payload,manifest=generate(guard.exact(path,plan['guards'][1],guard.MAX_INPUT),spec)
    sha=guard.publish(payload,dst,lambda:validate(root,plan))
    return dict(schema=SCHEMA,status='acoustic_runtime_bank_generated',output=plan['output'],sha256=sha,source_unchanged=True,
        manifest=manifest,game_runtime_verified=False,listening_verified=False,continuous_propagation_verified=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Invalid reviewed acoustic bank'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
