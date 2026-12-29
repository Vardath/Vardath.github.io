"""Independent native acoustic runtime bank verification for owned fixtures."""
from __future__ import annotations
import hashlib,io,json,math,os,subprocess,zipfile
from pathlib import Path
from deepthort_local import acoustic_runtime_bank as bank,acoustic_propagation as acoustic
from deepthort_local.chat_action_router import typed_model_json
from deepthort_local.godot_integration import engine_errors

REQUEST=('Build world acoustic runtime bank from band.wav. Three worlds: air, water, vacuum. '
 'All use distances 5 and 20 m, low absorption 0 dB/m, high absorption 0.1 dB/m; no occlusion, no reflections. '
 'Air gas temperature 293.15 K, molar mass 0.02897 kg/mol, gamma 1.4, pressure 101325 Pa. '
 'Water liquid density 1000 kg/m3, bulk modulus 2200000000 Pa, pressure 201325 Pa. '
 'Vacuum kind vacuum. Reference 1 m, crossover 500 Hz, both listener gains 0 dB. Save bank.zip.')

def expected_spec():
    def world(id,kind,**params):return dict(id=id,medium=dict(kind=kind,absorption_low_db_m=0,absorption_high_db_m=.1,**params),
                distances_m=[5,20],occlusion_db=0,reflections=[])
    return dict(audio='band.wav',worlds=[
        world('air','gas',temperature_k=293.15,molar_mass_kg=.02897,gamma=1.4,pressure_pa=101325),
        world('water','liquid',density_kg_m3=1000,bulk_modulus_pa=2200000000,pressure_pa=201325),
        world('vacuum','vacuum')],reference_distance_m=1,crossover_hz=500,listener_low_db=0,listener_high_db=0)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def verify_bank(raw,draft,calls,audio,receipt):
    if draft!={'spec':expected_spec(),'output':'bank.zip'} or len(calls)!=1 or typed_model_json(calls[0]['answer'])!=draft or calls[0]['generation'].get('budget_observed') is not True:
        raise ValueError('Exact requested native world parameters were not preserved')
    expected,manifest=bank.generate(audio,draft['spec'])
    if raw!=expected or receipt['sha256']!=sha(raw) or receipt['manifest']!=manifest or receipt['source_unchanged'] is not True:
        raise ValueError('Runtime bank source or archive receipt mismatch')
    _,rate,ch,frames=acoustic.pcm(audio)
    air=math.sqrt(1.4*8.314462618*293.15/.02897);water=math.sqrt(2.2e9/1000)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names={'project.godot','emitter.gd','emitter.tscn','source.wav','spec.json','acoustic-bank.json'}
        names|={c['file'] for w in manifest['worlds'] for c in w['clips']}
        if len(z.namelist())!=len(names) or set(z.namelist())!=names or z.testzip() is not None:
            raise ValueError('Unexpected acoustic archive members')
        pack={n:z.read(n) for n in z.namelist()}
        if pack['source.wav']!=audio:raise ValueError('Source waveform changed')
        for i,world in enumerate(manifest['worlds']):
            for clip in world['clips']:
                data=pack[clip['file']]
                if sha(data)!=clip['sha256']:raise ValueError('Actual waveform hash mismatch')
                pcm,r,c,n=acoustic.pcm(data)
                if (r,c)!=(rate,ch):raise ValueError('PCM format changed')
                if i==2:
                    if any(pcm) or n!=frames or not clip['blocked_by_vacuum']:
                        raise ValueError('Vacuum effect is not silent')
                else:
                    d=clip['distance_m'];delay=round(d/(air if i==0 else water)*rate)
                    if (delay!=clip['delay_frames'] or n!=frames+delay or any(pcm[:delay*ch]) or not any(pcm[delay*ch:])
                            or abs(clip['low_gain']-1/d)>1e-12 or abs(clip['high_gain']-(1/d)*10**(-d*.1/20))>1e-12):
                        raise ValueError('Physical delay/gain or decoded PCM mismatch')
    return pack,manifest,{'independent_pcm_delay_gain_verified':True,'air_20m_delay_frames':manifest['worlds'][0]['clips'][1]['delay_frames'],
        'water_20m_delay_frames':manifest['worlds'][1]['clips'][1]['delay_frames'],'vacuum_silent':True}

PROBE='''extends SceneTree
func _initialize():
    call_deferred("exercise")
func exercise():
    var emitter = load("res://emitter.tscn").instantiate()
    root.add_child(emitter)
    await process_frame
    var count = 0
    for world in ["air", "water", "vacuum"]:
        for distance in [5.0, 20.0]:
            var clip = emitter.play_event(world, distance)
            if clip.is_empty() or not emitter.player.playing or emitter.player.stream == null:
                push_error("No real audio event")
                quit(1)
                return
            var duration = float(clip.output_frames) / float(emitter.bank.sample_rate)
            if absf(emitter.player.stream.get_length() - duration) > 0.001:
                push_error("Wrong runtime sound duration")
                quit(2)
                return
            count += 1
            emitter.player.stop()
            await create_timer(0.15).timeout
    if not emitter.clip_for("water",30).is_empty() or not emitter.clip_for("missing",10).is_empty():
        push_error("Unreviewed distance or world admitted")
        quit(3)
        return
    if emitter.clip_for("water",12.5).distance_m != 5.0 or emitter.clip_for("water",13).distance_m != 20.0 or emitter.streams.size() > 3:
        push_error("Selection/cache limit failed")
        quit(4)
        return
    print("BANK_PROOF " + JSON.stringify({"audio_events":count,"distance_selection":true,"unknown_rejected":true,"bounded_cache":true}))
    emitter.player.stream = null
    emitter.streams.clear()
    await create_timer(0.15).timeout
    emitter.queue_free()
    await process_frame
    quit()
'''

def exercise_engine(exe,work,pack):
    root=Path(work);playable=root/'acoustic-bank';playable.mkdir()
    for name,raw in pack.items():
        if not isinstance(name,str) or Path(name).name!=name or '/' in name or '\\' in name:
            raise ValueError('Unexpected archive file')
        (playable/name).write_bytes(raw)
    (playable/'probe.gd').write_text(PROBE,encoding='utf8')
    env=dict(os.environ,XDG_CACHE_HOME=str(root/'cache'),XDG_DATA_HOME=str(root/'data'),XDG_CONFIG_HOME=str(root/'config'))
    p=subprocess.run([str(exe),'--headless','--path',str(playable),'--script','res://probe.gd','--quit-after','500'],
        timeout=90,capture_output=True,text=True,encoding='utf8',errors='replace',env=env)
    print(p.stdout,p.stderr,flush=True)
    lines=[x[len('BANK_PROOF '):] for x in p.stdout.splitlines() if x.startswith('BANK_PROOF ')]
    expected={'audio_events':6,'distance_selection':True,'unknown_rejected':True,'bounded_cache':True}
    if p.returncode!=0 or engine_errors(p.stdout+'\n'+p.stderr) or len(lines)!=1 or json.loads(lines[0])!=expected or 'Godot Engine v4.8.stable.official.6b1d9928d' not in p.stdout:
        raise ValueError('Actual Godot acoustic playback failed')
    return dict(expected,listening_verified=False,continuous_propagation_verified=False)
