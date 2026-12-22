"""Reviewed offline audio-path approximation for virtual worlds, not a full wave solver.

Ideal-gas sound speed: NASA Glenn, https://www.grc.nasa.gov/www/k-12/VirtualAero/BottleRocket/airplane/sound.html
Ocean temperature/pressure influence: NOAA, https://oceanservice.noaa.gov/facts/sound.html
Liquid speed uses the supplied adiabatic bulk modulus and density at the
specified environment/depth. We do not infer ocean absorption from depth alone.
Gains are relative to the recorded reference signal, not calibrated SPL.
"""
from __future__ import annotations
import argparse
from array import array
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import wave
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.noise_reduction import encode
from deepthort_local.artifact_media_checks import wav

SCHEMA='cobble-acoustic-propagation-v1'
EXTRA=('audio','.wav')
R_GAS=8.314462618
MAX_INPUT_SECONDS=10
MAX_DELAY_SECONDS=4

def number(v,lo,hi):
    return type(v) in (float,int) and lo<=v<=hi and math.isfinite(v)

def medium(p):
    if not isinstance(p,dict):raise ValueError('Expected environment profile')
    kind=p.get('kind')
    shared={'kind','distance_m','absorption_low_db_m','absorption_high_db_m'}
    if kind=='gas':
        if set(p)!=shared|{'temperature_k','molar_mass_kg','gamma','pressure_pa'}:raise ValueError('Incomplete ideal-gas profile')
        for key,lo,hi in (('temperature_k',50,1200),('molar_mass_kg',.002,.2),('gamma',1.01,1.67),('pressure_pa',1,2e6)):
            if not number(p[key],lo,hi):raise ValueError('Invalid gas parameter '+key)
        speed=math.sqrt(p['gamma']*R_GAS*p['temperature_k']/p['molar_mass_kg'])
        density=p['pressure_pa']*p['molar_mass_kg']/(R_GAS*p['temperature_k'])
    elif kind=='liquid':
        if set(p)!=shared|{'density_kg_m3','bulk_modulus_pa','pressure_pa'}:raise ValueError('Incomplete liquid profile')
        for key,lo,hi in (('density_kg_m3',500,3000),('bulk_modulus_pa',1e8,1e10),('pressure_pa',1,2e8)):
            if not number(p[key],lo,hi):raise ValueError('Invalid liquid parameter '+key)
        density=p['density_kg_m3'];speed=math.sqrt(p['bulk_modulus_pa']/density)
    elif kind=='vacuum':
        if set(p)!=shared:raise ValueError('Vacuum has no airborne propagation parameters')
        speed=density=None
    else:raise ValueError('Use gas, liquid or vacuum')
    for key,lo,hi in (('distance_m',.001,2000),('absorption_low_db_m',0,1),('absorption_high_db_m',0,1)):
        if not number(p[key],lo,hi):raise ValueError('Invalid path parameter '+key)
    if p['absorption_high_db_m']<p['absorption_low_db_m']:raise ValueError('High-band loss must not be lower than low-band loss in this approximation')
    return speed,density

def checked(s):
    if not isinstance(s,dict) or set(s)!={'audio','segments','reference_distance_m','crossover_hz',
          'occlusion_db','listener_low_db','listener_high_db','reflections'} or not isinstance(s['audio'],str):
        raise ValueError('Expected WAV, propagation path, listener response and bounded reflected paths')
    seg=s['segments']
    if not isinstance(seg,list) or not 1<=len(seg)<=4:raise ValueError('Use 1–4 homogeneous path segments')
    for p in seg:medium(p)
    for k,lo,hi in (('reference_distance_m',.01,10),('crossover_hz',80,4000),('occlusion_db',0,80),
                    ('listener_low_db',-80,0),('listener_high_db',-80,0)):
        if not number(s[k],lo,hi):raise ValueError('Invalid '+k)
    reflections=s['reflections']
    if not isinstance(reflections,list) or len(reflections)>4:raise ValueError('Use at most four explicit reflected paths')
    for item in reflections:
        if (not isinstance(item,list) or len(item)!=2 or not number(item[0],.001,2)
                or not number(item[1],-80,-6)):
            raise ValueError('Reflections use [extra_delay_seconds,relative_gain_db]')
    return s

def predict(s,rate):
    checked(s)
    if type(rate) is not int or not 8000<=rate<=48000 or s['crossover_hz']>=rate/2:
        raise ValueError('Crossover must fit the actual sample rate')
    if any(seg['kind']=='vacuum' for seg in s['segments']):
        return {'blocked_by_vacuum':True,'delay_frames':0,'delay_seconds':None,
                'low_gain':0.,'high_gain':0.,'segment_speeds_m_s':[],'reflection_paths':[]}
    distance=delay=low=high=0.
    boundary=1.
    previous=None;speeds=[]
    for p in s['segments']:
        speed,density=medium(p);z=speed*density;d=p['distance_m']
        distance+=d;delay+=d/speed;speeds.append(speed)
        low+=d*p['absorption_low_db_m'];high+=d*p['absorption_high_db_m']
        if previous is not None:
            # Normal-incidence energy transmission; sqrt for normalized signal
            # amplitude. No claim of calibrated pressure across an interface.
            boundary*=math.sqrt(4*z*previous/(z+previous)**2)
        previous=z
    reflections=[(round(d*rate),10**(db/20)) for d,db in s['reflections']]
    if delay+max((off/rate for off,_ in reflections),default=0)>MAX_DELAY_SECONDS:
        raise ValueError('Preview exceeds propagation delay bound')
    spreading=min(1,s['reference_distance_m']/distance)
    # Source reference level held fixed; do not normalize far-away signals.
    factor=boundary*spreading*10**(-s['occlusion_db']/20)
    return {'blocked_by_vacuum':False,'delay_frames':round(delay*rate),'delay_seconds':delay,
            'low_gain':factor*10**((s['listener_low_db']-low)/20),
            'high_gain':factor*10**((s['listener_high_db']-high)/20),
            'segment_speeds_m_s':speeds,'reflection_paths':reflections,
            'distance_m':distance,'boundary_normalized_gain':boundary,'spreading_gain':spreading}

def pcm(raw):
    wav(raw,max_chunks=16)
    with wave.open(io.BytesIO(raw),'rb') as f:
        rate=f.getframerate();ch=f.getnchannels();frames=f.getnframes()
        if (not 8000<=rate<=48000 or ch not in (1,2) or f.getsampwidth()!=2
                or f.getcomptype()!='NONE' or not 1<=frames<=MAX_INPUT_SECONDS*rate):
            raise ValueError('Use bounded 16-bit mono/stereo PCM WAV')
        data=f.readframes(frames)
    if len(data)!=frames*ch*2:raise ValueError('Incomplete PCM source')
    samples=array('h');samples.frombytes(data)
    if sys.byteorder!='little':samples.byteswap()
    return samples,rate,ch,frames

def render(raw,spec):
    samples,rate,ch,frames=pcm(raw);d=predict(spec,rate)
    if d['blocked_by_vacuum']:
        out=array('h',[0])*(frames*ch)
    else:
        delay=d['delay_frames'];ref=d['reflection_paths'];tail=max((offset for offset,_ in ref),default=0)
        values=array('d',[0])*(ch*(frames+delay+tail))
        # Complementary first-order split. Exact unity when both gains unity.
        # Reflection taps are explicitly relative delays/gains; no inferred room geometry.
        coefficient=math.exp(-2*math.pi*spec['crossover_hz']/rate)
        state=[0.]*ch
        # A fixed conservative scale protects the mix without normalizing distant sound.
        headroom=1/max(1,(d['high_gain']+abs(d['low_gain']-d['high_gain']))*(1+sum(v for _,v in ref)))
        for i,x in enumerate(samples):
            c=i%ch
            state[c]=coefficient*state[c]+(1-coefficient)*x
            value=(state[c]*d['low_gain']+(x-state[c])*d['high_gain'])*headroom
            k=i+delay*ch;values[k]+=value
            for offset,gain in ref:values[k+offset*ch]+=value*gain
        out=array('h',(min(32767,max(-32768,round(v))) for v in values))
    payload=encode(out,rate,ch)
    wav(payload,max_chunks=16)
    # Verify output header/PCM bytes including the additional propagation delay.
    with wave.open(io.BytesIO(payload),'rb') as f:
        decoded=array('h');decoded.frombytes(f.readframes(f.getnframes()))
        if sys.byteorder!='little':decoded.byteswap()
        if (decoded!=out or f.getframerate()!=rate or f.getnchannels()!=ch
                or f.getnframes()!=len(out)//ch):raise ValueError('Rendered acoustic PCM mismatch')
    return payload,dict(d,source_sha256=hashlib.sha256(raw).hexdigest(),sample_rate=rate,channels=ch,
        input_frames=frames,output_frames=len(out)//ch,peak_pcm=max(abs(v) for v in out),
        method='homogeneous segments, normal-incidence boundary estimate, spherical spreading, two-band loss, explicit reflection taps',
        listening_verified=False,full_wave_solver=False,game_runtime_verified=False,calibrated_spl=False)

def validate(root,plan):
    return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.wav',extra=EXTRA)

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.wav',extra=EXTRA)
    _,_,path=validate(root,plan)
    _,rate,ch,frames=pcm(guard.exact(path,plan['guards'][1],guard.MAX_INPUT))
    return plan,dict(s,prediction=predict(s,rate),source_format={'rate':rate,'channels':ch,'frames':frames})

def execute(root,plan):
    spec,dst,path=validate(root,plan)
    payload,report=render(guard.exact(path,plan['guards'][1],guard.MAX_INPUT),spec)
    sha=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'schema':SCHEMA,'status':'acoustic_preview_pcm_verified','output':plan['output'],
            'sha256':sha,'source_unchanged':True,**report}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except (OSError,ValueError,TypeError,KeyError,wave.Error):
        print(json.dumps({'status':'blocked_or_failed','reason':'Acoustic preview requires valid reviewed PCM and propagation parameters'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
