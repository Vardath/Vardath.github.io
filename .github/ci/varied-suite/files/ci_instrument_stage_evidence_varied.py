"""Independent synthetic instrument-stage archive and actual Godot checks."""
from __future__ import annotations
import hashlib,io,json,os,subprocess,zipfile
from pathlib import Path
from deepthort_local import instrument_stage as stage
from deepthort_local.godot_integration import engine_errors
from deepthort_local.chat_action_router import typed_model_json
from ci_native_audio_tools_varied import score_bytes,verify_music

def sha(raw):return hashlib.sha256(raw).hexdigest()

def verify_stage(raw,prepared,answers,source_raw,audio_raw,audio_receipt):
    """No fabricated model fields or unobserved substituted score/audio."""
    if not 1<=len(answers)<=4 or any(a['generation'].get('budget_observed') is not True for a in answers):
        raise ValueError('Expected one actual structured role output')
    exact=typed_model_json(answers[0]['answer'])
    if set(exact)!={'spec','output'} or exact['output']!='stage.zip':
        raise ValueError('Native structured design or exact requested output missing')
    proposed=exact['spec'];seen=set();index=1
    for i,d in enumerate(proposed['designs']):
        signature=stage.geometry_signature(d)
        if signature in seen:
            if index>=len(answers):raise ValueError('Missing actual model redesign')
            replacement=typed_model_json(answers[index]['answer']);index+=1
            if set(replacement)!={'design'} or replacement['design']['id']!=d['id']:
                raise ValueError('Wrong native redesign target')
            d=replacement['design'];signature=stage.geometry_signature(d)
            if signature in seen:raise ValueError('Repeated native geometry')
            proposed['designs'][i]=d
        seen.add(signature)
    if index!=len(answers) or prepared!=dict(proposed,synthesis_sha256=sha(source_raw)):
        raise ValueError('Model design changed or source hash not bound')
    cfg=stage.context(source_raw)
    verified=verify_music(cfg,audio_raw,audio_receipt)
    expected,meta=stage.bundle(prepared,cfg,score_bytes())
    if raw!=expected or meta['mix_sha256']!=sha(audio_raw):
        raise ValueError('Scene bundle or shared score audio changed')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names={'project.godot','stage.tscn','stage.gd','mix.wav','score.mid','synthesis.json','design.json','performance.json'}
        names|={x['stem'] for x in meta['instruments']}
        if len(z.namelist())!=len(names) or set(z.namelist())!=names or z.testzip() is not None:
            raise ValueError('Unexpected performance bundle members')
        pack={n:z.read(n) for n in z.namelist()}
        if pack['mix.wav']!=audio_raw or pack['score.mid']!=score_bytes():
            raise ValueError('Exact audio or MIDI source changed')
    return pack,meta,verified

PROBE='''extends SceneTree
func _initialize():
    call_deferred("exercise")
func exercise():
    var scene = load("res://stage.tscn").instantiate()
    root.add_child(scene)
    await process_frame
    scene.set_process(false)
    var expected_designs = JSON.parse_string(FileAccess.get_file_as_string("res://design.json")).designs
    for i in range(scene.metadata.instruments.size()):
        var instrument = scene.get_node("Instrument%d" % i)
        if instrument.get_child_count() != int(scene.metadata.instruments[i].mesh_pieces):
            push_error("Model geometry count mismatch")
            quit(6)
            return
        var design = expected_designs[i]
        for j in range(design.pieces.size()):
            var name = "Exciter" if j == int(design.exciter) else "Piece%d" % j
            var piece = instrument.get_node(name)
            var shape = design.pieces[j]
            var types = {"sphere":"SphereMesh","torus":"TorusMesh","box":"BoxMesh","cylinder":"CylinderMesh"}
            if not piece is MeshInstance3D or piece.mesh == null or piece.mesh.material.albedo_texture == null:
                push_error("Missing mesh or texture")
                quit(7)
                return
            var pos = Vector3(float(shape.position[0]),float(shape.position[1]),float(shape.position[2]))
            var sz = Vector3(float(shape.scale[0]),float(shape.scale[1]),float(shape.scale[2]))
            if piece.mesh.get_class() != types[shape.shape] or not piece.position.is_equal_approx(pos) or not piece.scale.is_equal_approx(sz):
                push_error("Actual geometry does not match model")
                quit(8)
                return
    if scene.player.stream == null or absf(scene.player.stream.get_length() - 1.8) > .001 or not scene.player.playing:
        push_error("Audio not loaded or playing")
        quit(1)
        return
    var first = scene.get_node("Instrument0/Exciter")
    var second = scene.get_node("Instrument1/Exciter")
    scene.pose_at_sample(6615)
    if first.rotation.length() < .01 or second.rotation.length() > .001:
        push_error("First onset failed")
        quit(2)
        return
    scene.pose_at_sample(19845)
    if first.rotation.length() < .01 or second.rotation.length() < .01:
        push_error("Overlap failed")
        quit(3)
        return
    scene.pose_at_sample(33075)
    if first.rotation.length() > .001 or second.rotation.length() < .01:
        push_error("Second onset failed")
        quit(4)
        return
    scene.pose_at_sample(39690)
    if first.rotation.length() > .001 or second.rotation.length() > .001:
        push_error("Rest failed")
        quit(5)
        return
    print("INSTRUMENT_STAGE_PROOF " + JSON.stringify({"geometry_matches":true,"textures_loaded":true,"audio_playing":true,"motion_samples":[6615,19845,33075,39690]}))
    scene.player.stop()
    await create_timer(0.15).timeout
    scene.player.stream = null
    scene.queue_free()
    await process_frame
    quit()
'''

def exercise_engine(exe,work,pack):
    root=Path(work);playable=root/'instrument-stage';playable.mkdir()
    for name,raw in pack.items():
        if not isinstance(name,str) or Path(name).name!=name or '/' in name or '\\' in name:
            raise ValueError('Unexpected archive file')
        (playable/name).write_bytes(raw)
    (playable/'probe.gd').write_text(PROBE,encoding='utf8')
    env=dict(os.environ,XDG_CACHE_HOME=str(root/'cache'),XDG_DATA_HOME=str(root/'data'),XDG_CONFIG_HOME=str(root/'config'))
    proc=subprocess.run([str(exe),'--headless','--path',str(playable),'--script','res://probe.gd','--quit-after','300'],
        timeout=90,capture_output=True,text=True,encoding='utf8',errors='replace',env=env)
    print(proc.stdout,proc.stderr,flush=True)
    lines=[x[len('INSTRUMENT_STAGE_PROOF '):] for x in proc.stdout.splitlines() if x.startswith('INSTRUMENT_STAGE_PROOF ')]
    expected={'geometry_matches':True,'textures_loaded':True,'audio_playing':True,'motion_samples':[6615,19845,33075,39690]}
    if (proc.returncode!=0 or engine_errors(proc.stdout+'\n'+proc.stderr) or len(lines)!=1
            or json.loads(lines[0])!=expected or 'Godot Engine v4.8.stable.official.6b1d9928d' not in proc.stdout):
        raise ValueError('Actual Godot instrument stage checks failed')
    return dict(expected,visual_quality_verified=False,listening_verified=False)
