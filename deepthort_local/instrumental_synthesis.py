"""Bounded reviewed additive synthesis from canonical JANUS MIDI profiles."""
from __future__ import annotations
import argparse
from array import array
import hashlib
import io
import json
import math
import re
from pathlib import Path
import sys
import wave
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.musical_arrangement import inspect as inspect_arrangement
from deepthort_local.audio_to_midi import inspect as inspect_timed,frequency
from deepthort_local.noise_reduction import encode
from deepthort_local.artifact_media_checks import wav

SCHEMA='janus-instrumental-synthesis-v1'
EXTRA=('midi',{'.mid','.midi'})
RATE=22050
MAX_SECONDS=30
MAX_WORK=2000000
# Harmonic amplitudes, attack and release fractions, and within-note decay.
TIMBRES={
    'sine':((1,),.025,.08,0),
    'organ':((1,.5,.25,.12),.02,.06,0),
    'pluck':((1,.5,.28,.15,.08),.025,.12,3),
    'strings':((1,.65,.45,.3,.2),.22,.18,.1),
    'bass':((1,.35,.12),.04,.10,1),
}
def number(value,lo,hi):
    return type(value) in (int,float) and math.isfinite(value) and lo<=value<=hi

def profile(value):
    """Custom deterministic virtual instrument, not a real-world recording."""
    if not isinstance(value,dict) or set(value)!={'id','name','species','excitation','material',
            'partials','attack_fraction','release_fraction','decay','tuning_cents','pitch_low','pitch_high'}:
        raise ValueError('Incomplete custom instrument profile')
    if not isinstance(value['id'],str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}',value['id']):
        raise ValueError('Invalid stable instrument ID')
    for field in ('name','species','excitation','material'):
        item=value[field]
        if not isinstance(item,str) or not item.strip() or len(item)>100 or not item.isprintable():
            raise ValueError('Invalid instrument design description')
    partials=value['partials']
    if not isinstance(partials,list) or not 1<=len(partials)<=12:
        raise ValueError('Use 1–12 [frequency_ratio,amplitude] partials')
    previous=0
    for pair in partials:
        if (not isinstance(pair,list) or len(pair)!=2 or not number(pair[0],.25,32)
                or not number(pair[1],.001,1) or pair[0]<=previous):
            raise ValueError('Partials must be distinct increasing positive ratios and amplitudes')
        previous=pair[0]
    attack=value['attack_fraction'];release=value['release_fraction']
    if not number(attack,.001,.8) or not number(release,.001,.8) or attack+release>1:
        raise ValueError('Attack/release exceed note duration')
    if not number(value['decay'],0,12) or not number(value['tuning_cents'],-100,100):
        raise ValueError('Invalid decay or tuning')
    lo,hi=value['pitch_low'],value['pitch_high']
    if type(lo) is not int or type(hi) is not int or not 0<=lo<=hi<=127:
        raise ValueError('Invalid playable MIDI range')
    return value

def spectral_contract(text,parts):
    """Extract only explicit, part-bound harmonic/inharmonic partial requirements.

    Named score parts or explicit ensemble ordinals identify the part. Do not
    infer a spectral constraint from subjective adjectives such as "watery".
    """
    result={}
    words=('zero','one','two','three','four','five','six','seven','eight','nine','ten','eleven','twelve')
    ordinals=('first','second','third','fourth','fifth','sixth','seventh','eighth')
    for clause in re.split(r'[,;.!?]+',text.casefold()):
        term=re.search(r'\b(?:(at least|exactly)\s+('+'|'.join(words)+r'|[0-9]+)\s+)?(inharmonic|harmonic)\s+partials?\b',clause)
        if not term:continue
        named=[i for i,p in enumerate(parts) if re.search(r'(?<!\w)'+re.escape(p['name'].casefold())+r'(?!\w)',clause)]
        ordinal=re.match(r'\s*(?:and )?(?:the )?('+'|'.join(ordinals)+r')\b',clause)
        if ordinal:
            index=ordinals.index(ordinal[1])
            if index<len(parts) and (not named or named==[index]):named=[index]
        if len(named)!=1:continue
        mode,count,kind=term.groups()
        if count is None:
            rule={'kind':kind,'mode':'all' if kind=='harmonic' else 'at_least','count':0 if kind=='harmonic' else 1}
        else:
            n=words.index(count) if count in words else int(count)
            rule={'kind':kind,'mode':'exactly' if mode=='exactly' else 'at_least','count':n}
        checked_spectral(rule)
        name=parts[named[0]]['name']
        if name in result and result[name]!=rule:raise ValueError('Conflicting explicit spectral requirements for '+name)
        result[name]=rule
    return result

def checked_spectral(rule):
    if (not isinstance(rule,dict) or set(rule)!={'kind','mode','count'}
            or rule['kind'] not in ('harmonic','inharmonic') or rule['mode'] not in ('all','at_least','exactly')
            or type(rule['count']) is not int or not 0<=rule['count']<=12
            or rule['mode']=='all' and (rule['kind']!='harmonic' or rule['count']!=0)):
        raise ValueError('Invalid explicit spectral constraint')
    return rule

def spectral_satisfied(design,rule,pitch):
    checked_spectral(rule)
    freq=frequency(pitch)*2**(design['tuning_cents']/1200)
    parts=[r for r,a in design['partials'] if r*freq<RATE/2]
    if not parts:return False
    harmonic=sum(abs(r-round(r))<1e-7 and r>=1 for r in parts)
    count=harmonic if rule['kind']=='harmonic' else len(parts)-harmonic
    if rule['mode']=='all':return harmonic==len(parts)
    return count==rule['count'] if rule['mode']=='exactly' else count>=rule['count']

def spectral_candidates(design,rule,pitch):
    """Search a few bounded, audibly feasible spectral alternatives.

    Keep the model's amplitudes, envelope, tuning and identity, and alter only
    the ratios (adding quiet partials only if the explicit count requires it).
    This is creative exploration, not measurements of a real resonator.
    """
    checked_spectral(rule);profile(design)
    freq=frequency(pitch)*2**(design['tuning_cents']/1200)
    ceiling=min(32.,RATE/(2*freq)-.0001)
    n=max(len(design['partials']),rule['count'],1)
    if n>12 or ceiling<1:raise ValueError('Explicit spectral request cannot fit supported pitch range')
    weights=[a for _,a in design['partials']]
    while len(weights)<n:weights.append(max(.001,min(weights)*.5))
    count=rule['count']
    noninteger=0 if rule['mode']=='all' else count if rule['kind']=='inharmonic' else n-count
    if rule['mode']=='at_least' and rule['kind']=='harmonic':noninteger=0
    if rule['mode']=='exactly' and count>n:raise ValueError('Impossible spectral count')
    # Prefer preserving the fundamental when the requested count allows it.
    indices=set(range(n-noninteger,n))
    options=[]
    for offset,sign in ((.17,1),(.31,1),(.43,-1)):
        ratios=[float(i+1) for i in range(n)]
        for i in indices:ratios[i]+=sign*offset
        if any(r<.25 or r>ceiling for r in ratios):continue
        proposed=dict(design,partials=[[round(r,7),a] for r,a in zip(ratios,weights)])
        try:profile(proposed)
        except ValueError:continue
        if spectral_satisfied(proposed,rule,pitch):
            options.append({'id':'S'+str(len(options)+1),'partials':proposed['partials'],
                            'noninteger_count':sum(abs(r-round(r))>1e-7 for r in ratios),
                            'spectral_centroid_ratio':round(sum(r*a for r,a in proposed['partials'])/sum(weights),5)})
    if not options:raise ValueError('No feasible bounded spectrum in requested pitch range')
    return options

def checked(spec):
    if (not isinstance(spec,dict) or not {'midi','voices','peak_dbfs'}<=set(spec)
            or set(spec)-{'midi','voices','peak_dbfs','shared_mix','stem','spectral_constraints'} or not isinstance(spec['midi'],str)):
        raise ValueError('Expected MIDI, explicit per-part synthesizer voices and peak ceiling')
    if 'shared_mix' in spec and type(spec['shared_mix']) is not bool:
        raise ValueError('shared_mix must be boolean')
    if 'stem' in spec and (spec.get('shared_mix') is not True or not isinstance(spec['stem'],str) or not spec['stem']):
        raise ValueError('A solo stem requires shared_mix and an exact MIDI part name')
    constraints=spec.get('spectral_constraints',{})
    if not isinstance(constraints,dict) or len(constraints)>8 or any(not isinstance(name,str) or not name for name in constraints):
        raise ValueError('Invalid part-bound spectral constraints')
    for rule in constraints.values():checked_spectral(rule)
    voices=spec['voices']
    if not isinstance(voices,list) or not 1<=len(voices)<=8:raise ValueError('Expected 1–8 voices')
    identities={}
    for v in voices:
        if not isinstance(v,dict) or not isinstance(v.get('timbre'),str):
            raise ValueError('Invalid synthesis voice')
        if v['timbre']=='custom':
            if set(v)!={'timbre','gain_db','pan','profile'}:raise ValueError('Custom voice needs explicit profile')
            design=profile(v['profile'])
            previous=identities.setdefault(design['id'],design)
            if previous!=design:raise ValueError('Same instrument ID cannot mean two different profiles')
        elif set(v)!={'timbre','gain_db','pan'} or v['timbre'] not in TIMBRES:
            raise ValueError('Unknown synthesis voice')
        for key,lo,hi in (('gain_db',-36,0),('pan',-1,1)):
            if not number(v[key],lo,hi):raise ValueError('Invalid voice gain or pan')
    if not number(spec['peak_dbfs'],-18,-1):raise ValueError('Invalid peak ceiling')
    return spec

def voice_parameters(voice,pitch):
    freq=frequency(pitch)
    if voice['timbre']=='custom':
        p=voice['profile']
        if not p['pitch_low']<=pitch<=p['pitch_high']:raise ValueError('Note outside instrument playable range')
        freq*=2**(p['tuning_cents']/1200)
        partials=p['partials'];attack=p['attack_fraction'];release=p['release_fraction'];decay=p['decay']
    else:
        coeff,attack,release,decay=TIMBRES[voice['timbre']]
        partials=[(i+1,a) for i,a in enumerate(coeff)]
    harmonics=[(k,a) for k,a in partials if freq*k<RATE/2]
    if not harmonics:raise ValueError('No instrument partial below Nyquist')
    return freq,harmonics,attack,release,decay

def score(raw):
    if not isinstance(raw,bytes) or not 40<=len(raw)<=32768:raise ValueError('Unsupported MIDI byte extent')
    if raw[8:10]==b'\x00\x01':return inspect_arrangement(raw)
    timed=inspect_timed(raw)
    return {'bpm':timed['bpm'],'parts':[{'name':'Melody','program':0,'notes':[[start,length,pitch,80] for start,length,pitch in timed['notes']]}]}
def schedule(raw,spec):
    spec=checked(spec);data=score(raw)
    if len(data['parts'])!=len(spec['voices']):raise ValueError('Specify exactly one voice per MIDI part')
    constraints=spec.get('spectral_constraints',{})
    if set(constraints)-{p['name'] for p in data['parts']}:raise ValueError('Unknown part in spectral constraints')
    for part,voice in zip(data['parts'],spec['voices']):
        rule=constraints.get(part['name'])
        if rule and (voice['timbre']!='custom' or not spectral_satisfied(voice['profile'],rule,max(n[2] for n in part['notes']))):
            raise ValueError('Explicit spectral constraint not met: '+part['name'])

    scale=RATE*round(60000000/data['bpm'])/(480*1000000)
    if 'stem' in spec and spec['stem'] not in {p['name'] for p in data['parts']}:raise ValueError('Unknown exact MIDI stem name')
    scheduled=[];end=work=0
    for part,voice in zip(data['parts'],spec['voices']):
        for start,length,pitch,velocity in part['notes']:
            a,b=round(start*scale),round((start+length)*scale)
            if b<=a or b>RATE*MAX_SECONDS:raise ValueError('Note or duration outside render bound')
            voice_parameters(voice,pitch)
            end=max(end,b);work+=b-a
            if work>MAX_WORK:raise ValueError('Total synthesis work exceeds bound')
            scheduled.append((a,b,pitch,velocity,voice,part['name']))
    if not scheduled:raise ValueError('No renderable notes')
    return scheduled,end,data
def render(raw,spec,*,cancelled=None):
    jobs,frames,data=schedule(raw,spec)
    left=array('d',[0])*frames;right=array('d',[0])*frames
    for start,end,pitch,velocity,voice,part_name in jobs:
        if 'stem' in spec and part_name!=spec['stem']:continue
        n=end-start
        freq,harmonics,attack,release,decay=voice_parameters(voice,pitch)
        norm=sum(a for _,a in harmonics)
        angle=(voice['pan']+1)*math.pi/4
        amp=velocity/127*10**(voice['gain_db']/20)/norm
        gl,gr=amp*math.cos(angle),amp*math.sin(angle)
        phase=2*math.pi*freq/RATE
        rise=max(1,round(n*attack));fall=max(1,round(n*release))
        for i in range(n):
            if cancelled and i%8192==0 and cancelled():raise ValueError('Instrument synthesis cancelled; completed score phrases retained')
            env=min(1,i/rise,(n-1-i)/fall)*math.exp(-decay*i/max(1,n-1))
            sample=env*sum(a*math.sin(phase*k*i) for k,a in harmonics)
            left[start+i]+=sample*gl;right[start+i]+=sample*gr
    peak=max(max(abs(v) for v in left),max(abs(v) for v in right))
    if not math.isfinite(peak) or peak<=0:raise ValueError('Empty or nonfinite synthesis')
    # A single attenuation preserves relative mix; never boost quiet scores.
    if spec.get('shared_mix'):
        # Same conservative peak bound for every stem and complete mix, derived
        # from all simultaneous velocity/gain contributions. Independent renders
        # retain full score duration, absolute sample alignment and common gain.
        events=[]
        for start,end,_,velocity,voice,_ in jobs:
            bound=velocity/127*10**(voice['gain_db']/20)
            events.extend(((start,bound),(end,-bound)))
        active=maximum=0.
        for _,delta in sorted(events,key=lambda row:(row[0],row[1])):
            active+=delta;maximum=max(maximum,active)
        peak=max(peak,maximum)
    scale=min(1,10**(spec['peak_dbfs']/20)/peak)*32767
    samples=array('h',(round(x*scale) for pair in zip(left,right) for x in pair))
    if not any(samples):raise ValueError('Rendered signal below PCM resolution')
    payload=encode(samples,RATE,2);wav(payload,max_chunks=16)
    with wave.open(io.BytesIO(payload),'rb') as f:
        if (f.getframerate(),f.getnchannels(),f.getsampwidth(),f.getnframes())!=(RATE,2,2,frames):raise ValueError('WAV header mismatch')
        decoded=array('h');decoded.frombytes(f.readframes(frames))
        if sys.byteorder!='little':decoded.byteswap()
        if decoded!=samples:raise ValueError('WAV PCM roundtrip failed')
    designs=[]
    for part,voice in zip(data['parts'],spec['voices']):
        if voice['timbre']=='custom':
            p=voice['profile']
            designs.append({'part':part['name'],'id':p['id'],'profile_sha256':hashlib.sha256(
                json.dumps(p,sort_keys=True,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()})
    return payload,{'instrument_profiles':designs,'stem':spec.get('stem'),
        'shared_mix':spec.get('shared_mix',False),'spectral_constraints_verified':spec.get('spectral_constraints',{}),'source_sha256':hashlib.sha256(raw).hexdigest(),'sample_rate':RATE,'channels':2,'frames':frames,
        'duration_seconds':frames/RATE,'parts':len(data['parts']),'notes':len(jobs),'rendered_notes':sum(1 for j in jobs if 'stem' not in spec or j[-1]==spec['stem']),
        'peak_pcm':max(abs(v) for v in samples),'shared_gain':scale/32767,
        'method':'deterministic band-limited additive synthesis with envelope and equal-power pan',
        'listening_verified':False,'real_instrument_quality_verified':False}
def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.wav',extra=EXTRA)
    _,_,path=validate(root,plan);jobs,frames,data=schedule(guard.exact(path,plan['guards'][1],32768),spec)
    return plan,dict(spec,parts=[p['name'] for p in data['parts']],notes=len(jobs),duration_seconds=frames/RATE,
                     scope='Reviewed preset or custom synthetic instrument profiles; optionally synchronized full-length stems. Not sampled recordings or automatic composition.')
def validate(root,plan):return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.wav',extra=EXTRA)
def execute(root,plan):
    spec,dst,path=validate(root,plan);payload,report=render(guard.exact(path,plan['guards'][1],32768),spec)
    sha=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'schema':'janus-instrumental-synthesis-result-v1','status':'synthesized_pcm_verified','output':plan['output'],'sha256':sha,'source_unchanged':True,**report}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:
        if sys.platform!='win32':
            import resource
            resource.setrlimit(resource.RLIMIT_AS,(512*1024*1024,)*2);resource.setrlimit(resource.RLIMIT_CPU,(60,60))
        print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Invalid reviewed MIDI, synthesis voice, duration or output'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
