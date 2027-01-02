"""Exact-duration musical production from independently reviewed model sections.

Existing short arrangement and instrument engines remain untouched. Every
segment is an original model-authored score, not repeated audio or padded
silence. Integer beat/sample grids provide exact final duration.
"""
from __future__ import annotations
import array,hashlib,json,math,os,re,shutil,tempfile,wave
from copy import deepcopy
from pathlib import Path
from . import musical_arrangement as arrangement, instrumental_synthesis as synthesis
from .reasoning_council import sha
from .structured_source import strict_json

RATE=synthesis.RATE
PPQ=arrangement.PPQ
# Exact SMF microsecond tempos and integer sample-per-quarter grid.
TEMPOS=tuple(b for b in range(40,221) if 60_000_000%b==0 and RATE*60%b==0)
MAX_SECONDS=7200
MAX_SEGMENT_SECONDS=20
MAX_PARTS=4
SCHEMA='cobble-long-music-v1'
PITCH_NAMES={f'{name}{pitch//12-1}':pitch for pitch in range(24,97) for name in [('C','C#','D','D#','E','F','F#','G','G#','A','A#','B')[pitch%12]]}

def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)

def requested_song_seconds(brief):
    """Recognize explicit ordinary composition requests, not advice or media analysis."""
    if not isinstance(brief,str) or len(brief)>3200:return None
    from .chat_action_router import is_media_application_request
    if is_media_application_request(brief):return None
    s=re.sub(r'^\s*(?:@?(?:cobble|receptionist)\s*[,!:\-]\s*|i\s+(?:want|need)\s+you\s+to\s+)', '', brief.strip(), flags=re.I)
    if not re.search(r'^\s*(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?(?:write|compose|create|generate|produce|make)\b',s,re.I):return None
    if not re.search(r'\b(?:song|music|musical\s+(?:piece|composition)|instrumental|soundtrack|track)\b',s,re.I):return None
    if re.search(r'\b(?:video|movie|explain|tutorial|how to|code|program|application)\b',s,re.I):return None
    if re.match(r'^\s*(?:(?:can|could|would)\s+you\s+)?(?:please\s+)?(?:write|compose|create|generate|produce|make)\s+(?:me\s+)?(?:a[n]?\s+|the\s+)?(?:game|app|program|spreadsheet|document|book)\b',s,re.I):return None
    words={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,
           'eleven':11,'twelve':12,'fifteen':15,'twenty':20,'thirty':30,'forty':40,'sixty':60}
    found=re.findall(r'\b(\d+(?:\.\d+)?|'+ '|'.join(words)+r')\s*[- ]?\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\b',s,re.I)
    if len(found)!=1:return None
    raw,unit=found[0];n=words[raw.lower()] if raw.lower() in words else float(raw)
    seconds=n*(3600 if unit.lower().startswith('h') else 60 if unit.lower().startswith('m') else 1)
    if not math.isfinite(seconds) or seconds!=round(seconds) or not 1<=seconds<=MAX_SECONDS:
        raise ValueError('Choose an integral duration from one second to two hours')
    return int(seconds)

def available_tempos(seconds,brief=''):
    possible=[b for b in TEMPOS if seconds*b%60==0]
    explicit=re.findall(r'\b(\d{2,3})\s*BPM\b',brief,re.I)
    if explicit:
        if len(set(explicit))!=1 or int(explicit[0]) not in possible:
            raise ValueError('Requested tempo currently cannot use the exact-sample-grid composer; no substitution')
        return [int(explicit[0])]
    if not possible:raise ValueError('No exact local beat/sample grid fits duration')
    return possible

def grid(seconds,bpm):
    """Partition into bounded whole-beat phrases, exact final sample count."""
    if type(seconds) is not int or not 1<=seconds<=MAX_SECONDS or bpm not in available_tempos(seconds):
        raise ValueError('Invalid duration or exact tempo grid')
    total=seconds*bpm//60;frames_per_beat=RATE*60//bpm
    capacity=min(arrangement.MAX_TICKS//PPQ, MAX_SEGMENT_SECONDS*bpm//60)
    if capacity<1:raise ValueError('Segment capacity too small')
    # Prefer four-beat boundaries; keep a short final partial bar attached.
    cap=max(1,capacity//4*4)
    beats=[];left=total
    while left>cap:
        if left-cap<4 and left<=capacity:break
        beats.append(cap);left-=cap
    if left:beats.append(left)
    if sum(beats)!=total:raise ValueError('Broken music grid')
    cursor=0;rows=[]
    for i,count in enumerate(beats,1):
        frames=count*frames_per_beat
        if not 1<=count<=capacity or frames>RATE*MAX_SEGMENT_SECONDS:raise ValueError('Unbounded phrase')
        rows.append({'index':i,'beats':count,'ticks':count*PPQ,'start_frame':cursor,'frames':frames})
        cursor+=frames
    if cursor!=seconds*RATE:raise ValueError('Exact sample grid mismatch')
    return rows

def short_text(x,limit):
    return isinstance(x,str) and 1<=len(x.strip())<=limit and '\x00' not in x

def check_plan(plan,segments,*,flexible=False,expected_parts=None):
    if not isinstance(plan,dict) or set(plan)!={'title','theme','parts','sections'}:
        raise ValueError('Expected title, theme, stable parts and musical sections')
    if not short_text(plan['title'],100) or not short_text(plan['theme'],240):
        raise ValueError('Music theme or title missing')
    parts=plan['parts']
    if not isinstance(parts,list) or not 1<=len(parts)<=MAX_PARTS:raise ValueError('One to four scored instruments required')
    if expected_parts is not None and len(parts)!=expected_parts:raise ValueError('Keep exactly '+str(expected_parts)+' requested instruments')
    names=set();voices=[]
    for part in parts:
        if not isinstance(part,dict) or set(part)!={'name','program','voice'}:
            raise ValueError('Part must identify exact program and voice')
        name=part['name']
        if not isinstance(name,str) or not 1<=len(name)<=48 or any(not 32<=ord(c)<=126 for c in name) or name.casefold() in names:
            raise ValueError('Part names must be unique printable ASCII')
        if type(part['program']) is not int or not 0<=part['program']<=127:raise ValueError('Invalid MIDI program')
        names.add(name.casefold());voices.append(part['voice'])
    synthesis.checked({'midi':'section.mid','voices':voices,'peak_dbfs':-6,'shared_mix':True})
    sections=plan['sections'];wanted=min(8,len(segments),max(1,math.ceil(len(segments)/4)))
    minimum=min(len(segments),3 if len(segments)<36 else 4)
    if not isinstance(sections,list) or not (minimum<=len(sections)<=min(len(segments),8) if flexible else len(sections)==wanted):
        raise ValueError('Choose meaningful section count within timeline' if flexible else 'Wrong count of structural sections; use exactly '+str(wanted))
    seen=set()
    for row in sections:
        if not isinstance(row,dict) or set(row)!={'name','development','segments'} or not short_text(row['name'],60) or not short_text(row['development'],200):
            raise ValueError('Each musical section needs a named musical development')
        if type(row['segments']) is not int or row['segments']<1 or row['name'].casefold() in seen:
            raise ValueError('Invalid section span or repeated section name')
        seen.add(row['name'].casefold())
    if sum(row['segments'] for row in sections)!=len(segments):raise ValueError('Structural spans must cover every phrase once')
    return plan

def requested_part_count(brief):
    found=re.findall(r'\b(one|two|three|four|[1-4])\s+(?:distinct\s+)?(?:instruments?|instrumental parts?)\b',brief,re.I)
    values=[{'one':1,'two':2,'three':3,'four':4}.get(x.lower(),int(x) if x.isdigit() else 0) for x in found]
    return values[0] if values and len(set(values))==1 else None


def allocate_sections(instrumentation,value,rows,expected_parts=None):
    """Model selects structural weights; exact timeline arithmetic is a tool."""
    if not isinstance(value,dict) or set(value)!={'sections'} or not isinstance(value['sections'],list):
        raise ValueError('Expected musical section directions with weights')
    sections=value['sections'];n=len(sections);count=len(rows)
    if not min(count,3 if count<36 else 4)<=n<=min(count,8):raise ValueError('Choose an appropriate number of musical sections')
    for entry in sections:
        if not isinstance(entry,dict) or set(entry)!={'name','development','weight'} or type(entry['weight']) is not int or not 1<=entry['weight']<=10:
            raise ValueError('Each section needs name, development and relative weight 1–10')
    # Reserve one phrase per section; distribute the rest by largest
    # remainder. No unplanned silence or omitted timeline intervals.
    total=sum(x['weight'] for x in sections);remaining=count-n
    spans=[1+remaining*x['weight']//total for x in sections]
    order=sorted(range(n),key=lambda i:(-(remaining*sections[i]['weight']%total),i))
    for i in order[:count-sum(spans)]:spans[i]+=1
    plan={**instrumentation,'sections':[{'name':x['name'],'development':x['development'],'segments':span} for x,span in zip(sections,spans)]}
    return check_plan(plan,rows,flexible=True,expected_parts=expected_parts)


def segment_structure(plan,index):
    end=0
    for row in plan['sections']:
        end+=row['segments']
        if index<=end:return row
    raise ValueError('Missing music structure')

def checked_score(value,plan,bpm,row):
    if not isinstance(value,dict) or set(value)!={'parts'} or len(value['parts'])!=len(plan['parts']):
        raise ValueError('Score must contain the exact planned parts')
    scored=[]
    for supplied,part in zip(value['parts'],plan['parts']):
        if not isinstance(supplied,dict) or set(supplied)!={'name','notes'} or supplied['name']!=part['name']:
            raise ValueError('Changed instrument identity or order')
        scored.append({'name':part['name'],'program':part['program'],'notes':supplied['notes']})
    song=arrangement.checked({'bpm':bpm,'parts':scored})
    all_notes=[n for p in scored for n in p['notes']]
    if max(n[0]+n[1] for n in all_notes)!=row['ticks']:raise ValueError('Music must finish exactly on the final beat, not a shorter clip')
    if any(n[0]+n[1]>row['ticks'] for n in all_notes):raise ValueError('Note outside assigned phrase')
    # No long holes in the actual whole mix; deliberate short expressive rests allowed.
    covered=0;gap_limit=round(2*bpm*PPQ/60)
    for start,length,_,_ in sorted(all_notes):
        if start>covered+gap_limit:raise ValueError('Excessive uncomposed silence inside phrase')
        covered=max(covered,start+length)
    raw=arrangement.midi(song)
    if arrangement.inspect(raw)!=song:raise ValueError('Scored MIDI round trip failed')
    # Master the instrument balance with one fixed gain offset for the whole
    # song. A model choosing all voices at -36 dB should not produce an almost
    # inaudible recording; relative voice balance and velocities are unchanged.
    offset=-max(p['voice']['gain_db'] for p in plan['parts'])
    voices=[dict(p['voice'],gain_db=p['voice']['gain_db']+offset) for p in plan['parts']]
    spec={'midi':'section.mid','voices':voices,'peak_dbfs':-6,'shared_mix':True}
    jobs,frames,_=synthesis.schedule(raw,spec)
    if frames!=row['frames']:raise ValueError('Actual score does not cover exact phrase samples')
    return raw,spec,sha(canonical(song))

def score_from_slots(value,plan,bpm,row):
    """Model chooses actual notes on a reviewed eighth-note grid; host converts units."""
    if not isinstance(value,dict) or set(value)!={'parts'} or not isinstance(value['parts'],list):
        raise ValueError('Expected score parts')
    converted=[]
    for part in value['parts']:
        if not isinstance(part,dict) or set(part)!={'name','notes'} or not isinstance(part['notes'],list):
            raise ValueError('Score slots need named parts')
        notes=[]
        for n in part['notes']:
            if not isinstance(n,list) or len(n)!=4 or any(type(v) is not int for v in n):
                raise ValueError('Use actual [start_slot,length_slots,pitch,velocity]')
            a,b,p,v=n
            notes.append([a*(PPQ//2),b*(PPQ//2),p,v])
        converted.append({'name':part['name'],'notes':notes})
    return checked_score({'parts':converted},plan,bpm,row)


def score_from_cells(value,plan,bpm,row):
    """Expand model-written musical cells along its explicit bar-level progression.

    Timing is exact and deterministic; pitches, rhythm, dynamics and progression
    are choices in the model score. No audio stretching or silence padding.
    """
    if not isinstance(value,dict) or set(value)!={'parts','progression'}:
        raise ValueError('Expected named parts and bar progression')
    bars=math.ceil(row['beats']/4)
    order=value['progression']
    if not isinstance(order,str) or len(order)!=bars or any(x not in 'ABC' for x in order):
        raise ValueError(f'Progression must have exactly {bars} letters A, B or C')
    if bars>1 and len(set(order))<2:raise ValueError('Use contrasting musical cells in the progression')
    if not isinstance(value['parts'],list) or len(value['parts'])!=len(plan['parts']):
        raise ValueError('Keep all planned parts')
    converted=[]
    for part,planned in zip(value['parts'],plan['parts']):
        if not isinstance(part,dict) or set(part)!={'name','A','B','C','velocity','rhythm'} or part['name']!=planned['name']:
            raise ValueError('Use exact part name and three musical cells')
        if type(part['velocity']) is not int or not 45<=part['velocity']<=110:
            raise ValueError('Velocity must be 45 to 110')
        if part['rhythm'] not in ('quarters','eighths','held','syncopated'):
            raise ValueError('Choose a supported rhythm')
        cells={}
        for key in 'ABC':
            pitches=part[key]
            if not isinstance(pitches,list) or len(pitches)!=4 or any(not isinstance(n,str) or n not in PITCH_NAMES for n in pitches):
                raise ValueError('Each A/B/C cell has four musical note names, such as C4, D4, E4, G4')
            cells[key]=[PITCH_NAMES[n] for n in pitches]
        if len({tuple(a) for a in cells.values()})<2:
            raise ValueError('Write at least two musically different cells')
        notes=[]
        for bar,key in enumerate(order):
            for beat,pitch in enumerate(cells[key]):
                tick=(bar*4+beat)*PPQ
                if tick>=row['ticks']:break
                remaining=row['ticks']-tick
                velocity=max(1,min(127,part['velocity']+(4 if beat==0 else -2)))
                # Articulation patterns preserve timing; the final note ends
                # on the scheduled boundary instead of adding fake silence.
                if part['rhythm']=='eighths':
                    notes.extend([[tick,PPQ//2,pitch,velocity],[tick+PPQ//2,PPQ//2,pitch,max(1,velocity-8)]])
                elif part['rhythm']=='syncopated' and beat%2==1 and remaining>PPQ:
                    notes.append([tick+PPQ//2,PPQ//2,pitch,velocity])
                else:
                    length=PPQ if part['rhythm']=='held' or remaining==PPQ else 3*PPQ//4
                    notes.append([tick,length,pitch,velocity])
        converted.append({'name':part['name'],'notes':notes})
    return checked_score({'parts':converted},plan,bpm,row)


def phrase_review_summary(raw):
    """Measured notes, not a claim about aesthetic quality or instrument timbre."""
    data=arrangement.inspect(raw)
    return [{'part':p['name'],'note_count':len(p['notes']),
             'lowest_midi':min(n[2] for n in p['notes']),
             'highest_midi':max(n[2] for n in p['notes']),
             'mean_midi':round(sum(n[2] for n in p['notes'])/len(p['notes']),1)}
            for p in data['parts']]


def phrase_review_proposal(value,plan,tempo,row,group,previous_summary,*,variation=None,reason=None):
    """Independently review the actual score against its already approved form.

    Don't ask the reviewer to infer the section direction from the brief alone.
    The preceding verified score metrics give register and rhythmic context.
    This adds evidence to fresh reviews without invalidating saved stage identities.
    """
    raw,_,_=score_from_cells(value,plan,tempo,row)
    current=phrase_review_summary(raw)
    previous={p['part']:p for p in (previous_summary or ())}
    transitions=[]
    for part in current:
        before=previous.get(part['part'])
        if before is None:continue
        delta=round(part['mean_midi']-before['mean_midi'],1)
        direction='higher' if delta>0 else 'lower' if delta<0 else 'unchanged'
        transitions.append({'part':part['part'],'previous_mean_midi':before['mean_midi'],
                            'current_mean_midi':part['mean_midi'],'signed_change_semitones':delta,
                            'measured_direction':direction})
    result={'approved_section':{'name':group['name'],'development':group['development']},
            'approved_theme':plan['theme'],'phrase_index':row['index'],
            'measured_pitch_transitions':transitions,
            'previous_phrase_notes':previous_summary,'current_phrase_notes':current,
            'actual_score':value}
    if variation is not None:result['selected_variation']=variation
    if reason is not None:result['reason']=reason
    return result


def use_weighted_structure(root,phrase_count):
    """Large forms use model-chosen section weights, exact allocation by tool.

    Keep every earlier accepted direct plan and every in-progress weighted
    plan stable on restart. Do not ask the local model to solve long timeline
    arithmetic repeatedly when the tool can do it exactly.
    """
    root=Path(root)
    if (root/'Music song structure.json').exists():return False
    return (phrase_count>12 or (root/'Music instrumentation.json').exists()
            or (root/'Music allocated arrangement.json').exists())

class MusicStageExhausted(ValueError):
    """A model made repeated invalid/rejected proposals, not a storage failure."""
    def __init__(self,message,*,partial=None):
        super().__init__(message)
        self.partial=partial


def seed_variations(candidate,plan,bpm,row,used):
    """Develop a real model-written opening motif whose A/B/C cells repeated.

    The original A is retained for every instrument; B/C are checked musical
    transformations offered to the author for selection and independent review.
    No rejected source is considered approved, and no new canned motif is made.
    """
    if not isinstance(candidate,dict) or set(candidate)!={'parts','progression'}:
        raise ValueError('No exact model-authored seed to develop')
    bars=math.ceil(row['beats']/4)
    if len(candidate['parts'])!=len(plan['parts']) or len(candidate['progression'])!=bars or any(c not in 'ABC' for c in candidate['progression']):
        raise ValueError('Seed format or part count was not usable')
    for part,expected in zip(candidate['parts'],plan['parts']):
        if not isinstance(part,dict) or set(part)!={'name','A','B','C','velocity','rhythm'} or part['name']!=expected['name']:
            raise ValueError('Seed instrument identity changed')
        if any(not isinstance(part[c],list) or len(part[c])!=4 or any(n not in PITCH_NAMES for n in part[c]) for c in 'ABC'):
            raise ValueError('Seed has invalid actual notes')
    names={v:k for k,v in PITCH_NAMES.items()}
    options=[];seen=set(used)
    for shift,reverse,rhythm,label in ((2,True,None,'ascending response'),(-2,True,'held','descending answer'),
                                       (5,False,'syncopated','contrast and return'),(-5,False,'quarters','gentle response'),
                                       (1,True,'eighths','chromatic answer'),(-1,True,'held','lower chromatic answer')):
        value=deepcopy(candidate)
        for part in value['parts']:
            a=[PITCH_NAMES[n] for n in part['A']]
            if len({tuple(part[c]) for c in 'ABC'})==1:
                b=list(reversed(a)) if reverse else a
                b=[n+shift for n in b]
                c=list(reversed(a)) if len(set(a))>1 else [n-shift for n in a]
                if any(n not in names for n in b+c):break
                part['B']=[names[n] for n in b];part['C']=[names[n] for n in c]
            if rhythm is not None:part['rhythm']=rhythm
        else:
            try:_,_,fingerprint=score_from_cells(value,plan,bpm,row)
            except ValueError:continue
            if fingerprint in seen:continue
            seen.add(fingerprint);options.append({'id':str(len(options)+1),'development':label+' of model-authored opening motif','score':value})
            if len(options)==4:break
    if not options:raise ValueError('No checked opening variations from actual seed')
    return options


def variation_candidates(previous,theme,plan,bpm,row,used):
    """Expose different checked arrangements of actual model-authored motifs.

    These are composition tools, not a replacement model. Every option has a
    distinct, playable score; the author chooses and the independent reviewer
    sees the exact result prior to rendering.
    """
    bars=math.ceil(row['beats']/4)
    note_names={v:k for k,v in PITCH_NAMES.items()}
    modes=(
        ('ascending modulation',2,False,'quarters',1,4),
        ('descending response',-2,False,'held',2,-5),
        ('contrasting syncopation',0,True,'syncopated',1,0),
        ('bright motif return',5,False,'eighths',2,6),
        ('gentle lower-register answer',-5,False,'quarters',1,-8),
        ('inverted rhythmic answer',0,True,'eighths',2,-3),
        ('higher-register transition',7,False,'held',1,5),
        ('lower-register transition',-7,False,'syncopated',2,-4),
        ('chromatic ascending turn',1,False,'syncopated',1,0),
        ('chromatic descending turn',-1,False,'quarters',2,0),
    )
    # Include the initial motif to allow coherent returns rather than letting
    # successive transformations drift indefinitely from the song's theme.
    candidates=[]
    seen=set(used)
    for source_name,source in (('preceding phrase',previous),('opening motif',theme)):
        for label,shift,reverse,rhythm,rotate,delta in modes:
            variant=deepcopy(source)
            progression=source['progression']
            offset=rotate%len(progression)
            progression=progression[offset:]+progression[:offset]
            progression=(progression*((bars+len(progression)-1)//len(progression)))[:bars]
            if bars>1 and len(set(progression))<2:continue
            variant['progression']=progression
            for part in variant['parts']:
                for key in 'ABC':
                    pitches=[PITCH_NAMES[v]+shift for v in part[key]]
                    if reverse:pitches=list(reversed(pitches))
                    if any(p not in note_names for p in pitches):break
                    part[key]=[note_names[p] for p in pitches]
                else:
                    part['rhythm']=rhythm
                    part['velocity']=max(45,min(110,part['velocity']+delta))
                    continue
                break
            else:
                try:_,_,digest=score_from_cells(variant,plan,bpm,row)
                except ValueError:continue
                if digest in seen:continue
                seen.add(digest)
                candidates.append({'id':str(len(candidates)+1),'development':label+' of '+source_name,'score':variant})
                if len(candidates)==4:return candidates
    if not candidates:raise ValueError('No distinct playable musical variations remain in this context')
    return candidates


def hash_file(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for block in iter(lambda:f.read(1024**2),b''):h.update(block)
    return h.hexdigest()

def inspect_wave(path,expected,*,require_signal=True):
    """Stream real PCM and reject missing or silent mixes; fixed stereo sample grid."""
    peak=seen=active=quiet_run=longest_quiet=0
    with wave.open(str(path),'rb') as w:
        if (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())!=(RATE,2,2,expected):
            raise ValueError('WAV sample count/channel format differs from scheduled duration')
        while data:=w.readframes(8192):
            values=array.array('h');values.frombytes(data)
            if os.sys.byteorder!='little':values.byteswap()
            if not values:raise ValueError('Truncated WAV')
            peak=max(peak,max(abs(x) for x in values));seen+=len(values)//2
            active+=sum(abs(x)>=32 for x in values)
            if require_signal:
                for left,right in zip(values[::2],values[1::2]):
                    if max(abs(left),abs(right))>=32:quiet_run=0
                    else:
                        quiet_run+=1;longest_quiet=max(longest_quiet,quiet_run)
    if seen!=expected or (require_signal and (active<seen*.02 or longest_quiet>round(2.5*RATE))):
        raise ValueError('Missing or unintentionally silent PCM output')
    return {'sha256':hash_file(path),'frames':seen,'peak_pcm':peak,'active_samples':active,'longest_quiet_frames':longest_quiet}

def verify_stem_sum(folder,names,frames):
    """Check chunked sample-for-sample alignment and common-gain mix."""
    from contextlib import ExitStack
    with ExitStack() as stack:
        streams=[stack.enter_context(wave.open(str(Path(folder)/name),'rb')) for name in names]
        seen=0;maximum_error=0
        while seen<frames:
            n=min(8192,frames-seen)
            blocks=[]
            for stream in streams:
                a=array.array('h');a.frombytes(stream.readframes(n))
                if os.sys.byteorder!='little':a.byteswap()
                if len(a)!=2*n:raise ValueError('Truncated synchronized stem')
                blocks.append(a)
            for samples in zip(*blocks):maximum_error=max(maximum_error,abs(samples[0]-sum(samples[1:])))
            seen+=n
        if maximum_error>len(names)//2+1:raise ValueError('Mix differs from aligned common-gain stems')
        return maximum_error


def read_json(p):
    p=Path(p)
    if p.is_symlink() or p.stat().st_size>2*1024**2:raise ValueError('Unreviewed checkpoint')
    return strict_json(p.read_text(encoding='utf8'))

def render_phrase(base,row,raw,spec,score_sha,*,cancelled,stage,vocal=None,bpm=None):
    path=Path(base)/f"phrase-{row['index']:04d}"
    instrument_names=['mix.wav']+[f'stem-{i+1:02d}.wav' for i in range(len(spec['voices']))]
    names=instrument_names+([f'stem-{len(spec["voices"])+1:02d}.wav'] if vocal is not None else [])
    bound_spec=spec if vocal is None else {'instrument_spec':spec,'vocal_score':vocal}
    if path.exists():
        receipt=read_json(path/'receipt.json')
        if receipt.get('render_spec_sha256')!=sha(canonical(bound_spec)) or receipt['score_sha256']!=score_sha or receipt['grid']!=row or hash_file(path/'section.mid')!=hashlib.sha256(raw).hexdigest():
            raise ValueError('Saved phrase differs from the checked composition')
        if vocal is not None:
            if read_json(path/'vocal-score.json')!=vocal or receipt.get('vocal_midi_sha256')!=hash_file(path/'vocal.mid'):
                raise ValueError('Saved vocal composition changed')
        if receipt['audio']!={f:inspect_wave(path/f,row['frames'],require_signal=f=='mix.wav') for f in names} or receipt['max_stem_mix_error']!=verify_stem_sum(path,names,row['frames']):
            raise ValueError('Saved phrase audio changed')
        return receipt
    with tempfile.TemporaryDirectory(prefix='.phrase-',dir=base) as t:
        staged=Path(t)/'complete';staged.mkdir();(staged/'section.mid').write_bytes(raw)
        parts=arrangement.inspect(raw)['parts'];gains=[]
        for i,name in enumerate(instrument_names):
            if cancelled():raise ValueError('Music cancelled; completed phases retained')
            config=spec if i==0 else dict(spec,stem=parts[i-1]['name'])
            stage(f"Music phrase {row['index']}: render {name}")
            wav,evidence=synthesis.render(raw,config,cancelled=cancelled)
            if evidence['frames']!=row['frames']:raise ValueError('Synthesis length changed')
            (staged/name).write_bytes(wav);gains.append(evidence['shared_gain'])
        if len(set(gains))!=1:raise ValueError('Mix/stems lost common gain')
        voice_evidence=None
        if vocal is not None:
            from . import lyric_singing
            stage(f"Music phrase {row['index']}: render actual synthetic lyric voice")
            voice,voice_evidence=lyric_singing.render_voice(vocal,row,bpm,RATE,cancelled)
            lyric_singing.write_wave(staged/names[-1],voice,RATE)
            lyric_singing.add_voice_to_mix(staged/'mix.wav',voice,RATE)
            voice_name='Cobble synthetic lyric voice'
            while voice_name.casefold() in {p['name'].casefold() for p in parts}:voice_name+=' 2'
            score={'bpm':bpm,'parts':[{'name':voice_name,'program':52,
                      'notes':[[n['start_tick'],n['duration_ticks'],n['pitch'],84] for n in vocal['notes']]}]}
            voice_midi=arrangement.midi(score)
            if arrangement.inspect(voice_midi)!=score:raise ValueError('Vocal MIDI does not match lyrics melody')
            (staged/'vocal.mid').write_bytes(voice_midi)
            (staged/'vocal-score.json').write_text(canonical(vocal),encoding='utf8')
        audio={f:inspect_wave(staged/f,row['frames'],require_signal=f=='mix.wav') for f in names}
        receipt={'grid':row,'score_sha256':score_sha,'render_spec_sha256':sha(canonical(bound_spec)),'midi_sha256':hashlib.sha256(raw).hexdigest(),'audio':audio,'max_stem_mix_error':verify_stem_sum(staged,names,row['frames'])}
        if vocal is not None:
            receipt['vocal_midi_sha256']=hash_file(staged/'vocal.mid')
            receipt['vocal_score_sha256']=sha(canonical(vocal))
            receipt['voice_evidence']=voice_evidence
        (staged/'receipt.json').write_text(canonical(receipt),encoding='utf8')
        if cancelled() or path.exists():raise ValueError('Music cancelled or output appeared')
        staged.rename(path)
    return receipt

def assemble(base,segments,receipts,part_count,seconds,*,cancelled,stage):
    root=Path(base);dest=root/'complete'
    names=['mix.wav']+[f'stem-{i+1:02d}.wav' for i in range(part_count)]
    total=seconds*RATE
    if sum(s['frames'] for s in segments)!=total or len(segments)!=len(receipts):
        raise ValueError('Incomplete exact song timeline')
    if dest.exists():
        report=read_json(dest/'receipt.json')
        if report['phrase_receipts_sha256']!=sha(canonical(receipts)) or report['frames']!=total or report['audio']!={n:inspect_wave(dest/n,total,require_signal=n=='mix.wav') for n in names}:
            raise ValueError('Saved complete song changed')
        return report,dest
    # Stream measured frames instead of allocating full 20-minute arrays.
    if shutil.disk_usage(root).free < total*4*len(names)+512*1024**2:raise ValueError('Insufficient song assembly disk space')
    with tempfile.TemporaryDirectory(prefix='.song-',dir=root) as d:
        ready=Path(d)/'complete';ready.mkdir()
        for name in names:
            stage('Assemble '+name)
            with wave.open(str(ready/name),'wb') as out:
                out.setnchannels(2);out.setsampwidth(2);out.setframerate(RATE)
                for row,receipt in zip(segments,receipts):
                    if cancelled():raise ValueError('Music cancelled; verified phrases retained')
                    p=root/f"phrase-{row['index']:04d}"/name
                    if row!=receipt['grid'] or inspect_wave(p,row['frames'],require_signal=name=='mix.wav')!=receipt['audio'][name]:
                        raise ValueError('Phrase source changed')
                    with wave.open(str(p),'rb') as inp:
                        while chunk:=inp.readframes(8192):
                            if cancelled():raise ValueError('Music cancelled')
                            out.writeframesraw(chunk)
        report={'schema':SCHEMA,'target_seconds':seconds,'sample_rate':RATE,'frames':total,'duration_seconds':total/RATE,
                'audio':{n:inspect_wave(ready/n,total,require_signal=n=='mix.wav') for n in names},
                'segment_count':len(segments),'phrase_receipts_sha256':sha(canonical(receipts)),
                'actual_model_composition_quality_verified':False,'whole_release_verified':False}
        (ready/'receipt.json').write_text(canonical(report),encoding='utf8')
        if cancelled() or dest.exists():raise ValueError('Music cancelled or output appeared')
        ready.rename(dest)
    return report,dest


def write_once(path,value):
    path=Path(path);payload=canonical(value).encode('utf8')
    if path.exists():
        if path.is_symlink() or path.read_bytes()!=payload:raise ValueError('Saved song state changed')
        return
    fd,tmp=tempfile.mkstemp(prefix='.song-stage-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
        os.link(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def produce(state,request,client,council,*,review,cancelled,stage):
    """Ordinary-chat exact-duration composing; durable scope and review per phase."""
    seconds=requested_song_seconds(request['prompt'])
    if seconds is None or request.get('project') in ('',None,'(general)') or not request.get('chat_id'):
        raise ValueError('Select a project and a specific song duration')
    if request.get('attachments') not in (None,'[]',[]):
        raise ValueError('Long-form attachment ingestion requires a separately reviewed score')
    vocal_requested=bool(re.search(r'\b(?:singing|sung|vocals?|lyrics|singer)\b',request['prompt'],re.I) and not re.search(r'\b(?:no|without)\s+(?:vocals?|singing|lyrics)\b',request['prompt'],re.I))
    if vocal_requested and re.search(r'\b(?:natural|realistic|human|neural)\s+(?:singing|voice|vocals?|singer)\b',request['prompt'],re.I):
        raise ValueError('A natural singer needs a separately licensed verified vocal backend. No synthetic voice silently substituted.')
    lexicon=None
    if vocal_requested:
        from .lyric_singing import ensure_dictionary,read_lexicon
        stage('Verify local English pronunciation dictionary for synthetic lyric singing')
        lexicon=read_lexicon(ensure_dictionary(state,cancelled))
    from .media_exports import requested_formats,export,join_song_midi
    formats=requested_formats(request['prompt'],'audio')
    scope={'id':request['id'],'project':request['project'],'chat_id':request['chat_id'],
           'prompt_sha256':sha(request['prompt']),'seconds':seconds}
    root=Path(state)/'long-music'/('request-'+str(request['id'])+'-'+sha(canonical(scope))[:20])
    root.mkdir(parents=True,exist_ok=True)
    from .intelligence_mode_readiness import _file_guard
    from .source_security import linked
    if linked(root) or os.path.lexists(root/'.owner.lock') and linked(root/'.owner.lock'):
        raise ValueError('Linked song staging path rejected')
    def stop():
        if cancelled():raise ValueError('Music cancelled; verified stages retained')
    def accepted(name,prompt,validator,budget=2048,*,review_payload=None,review_focus=None,attempts=4):
        stop()
        path=root/(name+'.json')
        identity={'scope':scope,'prompt_sha256':sha(prompt),'name':name}
        if path.exists():
            saved=read_json(path)
            if saved['identity']!=identity or saved['candidate_sha256']!=sha(canonical(saved['candidate'])) or saved['review'].get('accepted') is not True:
                raise ValueError('Stored song approval does not match current stage')
            validator(saved['candidate'])
            return saved['candidate']
        feedback='';partial=None
        choice_match=re.search(r'\nCHOICES: (.+)\nOWNER BRIEF:',prompt) if prompt.startswith(('COBBLE_LONG_MUSIC_CHOICE\n','COBBLE_LONG_MUSIC_VARIATION\n')) else None
        offered=json.loads(choice_match[1]) if choice_match else []
        rejected_choices=set(); separated_lyric=False
        for attempt in range(attempts):
            v=None
            stop()
            narrowed=prompt
            if choice_match and rejected_choices:
                remaining=[x for x in offered if x['id'] not in rejected_choices]
                if not remaining:break
                # The constrained native schema reads these same remaining
                # IDs, so the model cannot keep choosing the rejected score.
                # Preserve the original stage identity and exact full-score
                # review; record revised prompt identity for each actual call.
                narrowed=prompt[:choice_match.start(1)]+canonical(remaining)+prompt[choice_match.end(1):]
            if separated_lyric:
                narrowed=narrowed.replace('COBBLE_LONG_MUSIC_LYRICS\n','COBBLE_LONG_MUSIC_LYRIC_WORDS\n',1)
                narrowed=narrowed.replace('Return compact JSON {line,melody}.','Return compact JSON {words,melody}. Each word is its own array item, never join words.')
            actual=narrowed+(f'\nPrevious proposal rejected: {feedback[:500]}. Correct this stage, preserve scope.' if attempt else '')
            try:
                response=council._run(client,role='JANUS_LONG_MUSIC_'+name.upper(),session='long-music-'+str(scope['id']),
                    evidence_sha=sha(canonical([identity,attempt,feedback])),prompt=actual,stage=stage,max_tokens=budget)
                from .chat_action_router import typed_model_json
                v=typed_model_json(response)
                if separated_lyric:
                    from .lyric_singing import words_to_lyric
                    v=words_to_lyric(v)
                validator(v)
                if choice_match and v.get('choice') in rejected_choices:
                    raise ValueError('Previously independently rejected score is not offered')
            except (ValueError,TypeError,KeyError) as e:
                feedback=str(e)
                if prompt.startswith('COBBLE_LONG_MUSIC_LYRICS\n') and feedback.startswith('No verified English pronunciation'):
                    separated_lyric=True
                if prompt.startswith('COBBLE_LONG_MUSIC_LYRICS\n') and isinstance(v,dict) and isinstance(v.get('line'),str):
                    feedback+=' Do not repeat this rejected line: '+json.dumps(v['line'][:240],ensure_ascii=False)
                if feedback=='Write at least two musically different cells' and isinstance(v,dict):partial=v
                continue
            from .specification_guard import SpecificationRejected
            try:verdict=review(review_payload(v) if review_payload else v,review_focus or name)
            except SpecificationRejected as e:
                feedback=str(e)
                if choice_match and isinstance(v,dict) and isinstance(v.get('choice'),str):rejected_choices.add(v['choice'])
                continue
            if isinstance(verdict,dict) and verdict.get('accepted') is True:
                stop();write_once(path,{'identity':identity,'candidate':v,'candidate_sha256':sha(canonical(v)),'review':verdict})
                return v
            feedback=verdict.get('reason','Independent reviewer rejected') if isinstance(verdict,dict) else 'No valid review'
            if choice_match and isinstance(v,dict) and isinstance(v.get('choice'),str):
                rejected_choices.add(v['choice'])
        raise MusicStageExhausted('Long music stage '+name+' did not pass: '+feedback[:300],partial=partial)
    with _file_guard(root/'.owner.lock'):
        write_once(root/'scope.json',scope)
        tempos=available_tempos(seconds,request['prompt'])
        def check_tempo(v):
            if not isinstance(v,dict) or set(v)!={'bpm'} or type(v['bpm']) is not int or v['bpm'] not in tempos:
                raise ValueError('Choose an exact offered tempo')
            return v
        tempo=accepted('Music tempo selection','COBBLE_LONG_MUSIC_TEMPO\nChoose a musical tempo from these exact-duration candidates. '
            'Return JSON {"bpm":integer}.\nTEMPOS: '+json.dumps(tempos)+'\nOWNER BRIEF: '+request['prompt'],check_tempo,128)['bpm']
        rows=grid(seconds,tempo);groups=min(8,len(rows),max(1,math.ceil(len(rows)/4)))
        expected_parts=requested_part_count(request['prompt'])
        try:
            if use_weighted_structure(root,len(rows)):
                raise MusicStageExhausted('Use exact tool-allocated musical structure')
            plan=accepted('Music song structure','COBBLE_LONG_MUSIC_STRUCTURE\nDesign a coherent original composition rather than a short loop. Plan a theme, 1–4 stable instrumental parts and exactly '
            +str(groups)+' contrasting musical sections with development, transitions and deliberate resolution. Assign positive phrase counts summing to '
            +str(len(rows))+'. Return JSON title,theme,parts[{name,program,voice:{timbre,gain_db,pan}}],sections[{name,development,segments}]. '
            'Choose names and MIDI programs for compatible instruments; voice timbre sine/organ/pluck/strings/bass, gain -36..0 dB, pan -1..1. '
            '\nTEMPO: '+str(tempo)+' BPM\nTOTAL PHRASES: '+str(len(rows))+'\nOWNER BRIEF: '+request['prompt'],
            lambda v:check_plan(v,rows,expected_parts=expected_parts))
        except MusicStageExhausted:
            # Small local models may miss the arithmetic or invent extra parts.
            # Give them separate compositional assignments and do exact
            # duration allocation using the local tool, not fake compliance.
            instrument_prompt=('COBBLE_LONG_MUSIC_INSTRUMENTATION\nDesign title, coherent musical theme, and the stable playable instruments only. '
               'Return JSON {title,theme,parts:[{name,program,voice:{timbre,gain_db,pan}}]}. '
               +('Use exactly '+str(expected_parts)+' instruments, no others. ' if expected_parts else 'Choose one to four instruments. ')+
               'Choose voices and MIDI programs for style: timbre sine/organ/pluck/strings/bass, gain -36..0 dB, pan -1..1.'
               '\nOWNER BRIEF: '+request['prompt'])
            def valid_instruments(v):
                if not isinstance(v,dict) or set(v)!={'title','theme','parts'} or not short_text(v['title'],100) or not short_text(v['theme'],240):
                    raise ValueError('Expected stable title, theme and instruments')
                # Reuse full instrument validation with a synthetic one-section
                # shape; the actual musical structure is still pending.
                check_plan({**v,'sections':[{'name':'pending','development':'pending','segments':1}]},
                           rows[:1],expected_parts=expected_parts)
                return v
            instruments=accepted('Music instrumentation',instrument_prompt,valid_instruments,1024)
            section_prompt=('COBBLE_LONG_MUSIC_SECTION_WEIGHTS\nDevelop this actual theme into an original musical progression with contrasting sections and an ending. '
                'Give each a name, specific musical development, and a relative weight 1–10 representing how much of the song it should occupy. '
                'Do not do time arithmetic; the host tool allocates exact durations. Choose '+str(min(len(rows),3 if len(rows)<36 else 4))+
                ' to '+str(min(len(rows),8))+' sections. Return JSON {sections:[{name,development,weight}]}.'
                '\nINSTRUMENTATION: '+canonical(instruments)+'\nOWNER BRIEF: '+request['prompt'])
            weighted=accepted('Music allocated arrangement',section_prompt,lambda v:allocate_sections(instruments,v,rows,expected_parts),1024,
                              review_payload=lambda v:allocate_sections(instruments,v,rows,expected_parts),review_focus='Music song structure')
            plan=allocate_sections(instruments,weighted,rows,expected_parts)
        receipts=[];previous_digest=None;previous_notes='';used=set();previous_value=None;theme_value=None;previous_summary=None
        lyric_scores=[];previous_lyric='';used_lyrics=set()
        for row in rows:
            stop();idx=row['index'];group=segment_structure(plan,idx)
            stage(f"Music phrase {idx}/{len(rows)}: composing {group['name']}")
            parts=[{'name':x['name'],'program':x['program']} for x in plan['parts']]
            bars=math.ceil(row['beats']/4)
            prompt=('COBBLE_LONG_MUSIC_CELLS\nCompose this phrase, not a short audio loop. Author three different four-beat melodic or harmonic cells A B C for each named part. '
                    'Each cell is exactly four musical note names (such as D4, F4, A4, G4). Write melodic intervals, not octave-only exercises; bass uses lower notes (typically octave 2 or 3). Different cells must have different pitches, including bass cells. Choose music in an appropriate key. Select velocity 45–110 and rhythm quarters/eighths/held/syncopated. '
                    'Choose a progression string of EXACTLY '+str(bars)+' letters A/B/C, one letter per bar, using contrasting cells. '
                    'Write a new phrase that develops the previous phrase and theme. Return compact JSON {parts:[{name,A,B,C,velocity,rhythm}],progression}. '
                    '\nPARTS: '+json.dumps(parts)+'\nBAR COUNT: '+str(bars)+'\nBPM: '+str(tempo)+'\nTHEME: '+plan['theme']+
                    '\nSECTION DEVELOPMENT: '+group['development']+'\nPREVIOUS PHRASE CONTEXT: '+previous_notes+
                    '\nOWNER STYLE AND REQUIREMENTS: '+request['prompt'])
            if idx>1:
                prompt+=f'\nTHIS IS PHRASE {idx} OF {len(rows)}. The earlier phrase is already composed. Write NEW melodic/harmonic cells; vary notes and/or rhythm while preserving its musical identity. The final bar should lead naturally toward the next phrase or resolve at the end.'
            def check_phrase(v):
                _,_,fingerprint=score_from_cells(v,plan,tempo,row)
                if fingerprint in used:raise ValueError('An earlier phrase has this identical complete arrangement; compose a variation')
                return v
            variation_name=f'Music phrase {idx} variation'
            selection_name=f'Music phrase {idx} selection'
            focus=f'Music phrase {idx} composition'
            try:
                if (root/(variation_name+'.json')).exists() or (root/(selection_name+'.json')).exists():
                    raise MusicStageExhausted('Use already approved variation')
                boundary=idx==1 or segment_structure(plan,idx-1)['name']!=group['name']
                value=accepted(focus,prompt,check_phrase,768,attempts=4 if boundary else 2,
                               review_payload=lambda v:phrase_review_proposal(v,plan,tempo,row,group,previous_summary))
            except MusicStageExhausted as failure:
                opening_seed=previous_value is None
                if opening_seed:
                    seed_path=root/'Music opening seed source.json'
                    if seed_path.exists():
                        saved=read_json(seed_path)
                        if saved['scope']!=scope or saved['candidate_sha256']!=sha(canonical(saved['candidate'])):
                            raise ValueError('Saved model-authored opening seed changed')
                        seed=saved['candidate']
                    else:
                        seed=failure.partial
                        if seed is None:raise
                        # This is explicitly rejected source evidence, not an
                        # approved score. The author selects checked variants
                        # and a separate reviewer approves the full result.
                        seed_variations(seed,plan,tempo,row,used)
                        write_once(seed_path,{'scope':scope,'candidate':seed,'candidate_sha256':sha(canonical(seed)),
                                               'approved_score':False})
                    options=seed_variations(seed,plan,tempo,row,used)
                else:
                    options=variation_candidates(previous_value,theme_value,plan,tempo,row,used)
                choices={v['id']:v for v in options}
                variation_prompt=('COBBLE_LONG_MUSIC_VARIATION\nChoose the actual musical variation that best develops this original theme and section. '
                    'These exact candidate musical scores were generated from earlier approved motifs, not copied audio. '
                    'Consider musical continuity, contrast, instrumentation and a meaningful direction toward the ending. '
                    'Return JSON {"choice":"id","reason":"specific musical reason in fewer than 12 words"}.\nCHOICES: '+canonical(options)+'\nOWNER BRIEF: '+request['prompt']+
                    '\nSECTION DEVELOPMENT: '+group['development']+'\nPHRASE: '+str(idx)+' of '+str(len(rows)))
                def validate_choice(v):
                    if not isinstance(v,dict) or set(v)!={'choice','reason'} or v['choice'] not in choices or not short_text(v['reason'],300):
                        raise ValueError('Select an offered musical variation with a reason')
                    check_phrase(choices[v['choice']]['score'])
                    return v
                def proposal(v):
                    chosen=choices[v['choice']]
                    return phrase_review_proposal(chosen['score'],plan,tempo,row,group,previous_summary,
                                                  variation=chosen['development'],reason=v['reason'])
                if (root/(variation_name+'.json')).exists():
                    # Accepted native evidence from earlier builds remains
                    # byte-bound; do not ask the models to regenerate it.
                    selected=accepted(variation_name,variation_prompt,validate_choice,512,review_payload=proposal,review_focus=focus)
                else:
                    # Return only the model's genuine choice. The independent
                    # reviewer must explain whether the actual resulting score
                    # is musically appropriate. Long free-text rationales
                    # repeatedly truncated otherwise valid structured selections.
                    choice_prompt=('COBBLE_LONG_MUSIC_CHOICE\n'+('Choose an exact opening development of the actual model-authored seed; do not use the rejected repetitive score. ' if opening_seed else 'Choose which exact composed variation best continues the theme and section. ')+
                        'Each candidate is a distinct actual score. Compare pitched motifs, progression, rhythm and direction. Return ONLY JSON {"choice":"id"}.'
                        '\nCHOICES: '+canonical(options)+'\nOWNER BRIEF: '+request['prompt']+
                        '\nSECTION DEVELOPMENT: '+group['development']+'\nPHRASE: '+str(idx)+' of '+str(len(rows)))
                    def check_selection(v):
                        if not isinstance(v,dict) or set(v)!={'choice'} or v['choice'] not in choices:raise ValueError('Choose an offered variation')
                        check_phrase(choices[v['choice']]['score']);return v
                    def selected_score(v):
                        chosen=choices[v['choice']]
                        return phrase_review_proposal(chosen['score'],plan,tempo,row,group,previous_summary,
                                                      variation=chosen['development'])
                    selected=accepted(selection_name,choice_prompt,check_selection,128,review_payload=selected_score,review_focus=focus)
                value=choices[selected['choice']]['score']
            raw,spec,score_sha=score_from_cells(value,plan,tempo,row)
            previous_digest=score_sha;used.add(score_sha)
            previous_value=value;previous_summary=phrase_review_summary(raw)
            if theme_value is None:theme_value=value
            # Supply the actual audible end of the last phrase, not the complete
            # preceding answer (which small models tend to copy verbatim).
            previous_notes=json.dumps([{'name':p['name'],'last_bar':p[value['progression'][-1]],'rhythm':p['rhythm']} for p in value['parts']],ensure_ascii=False,separators=(',',':'))
            vocal=None
            if vocal_requested:
                from .lyric_singing import allocate_lyrics,lyric_phrase_limits
                word_min,word_max,syllable_max=lyric_phrase_limits(row,tempo)
                lyric_prompt=('COBBLE_LONG_MUSIC_LYRICS\nWrite an original sung lyric line that continues this song, and choose a short singable melody. '
                    'Use common English words, not phonetic labels; use four to eight note names in MIDI range 45–84. '
                    'Do not repeat earlier lines unless this is a repeated refrain explicitly intended by the brief. '
                    'The host verifies English pronunciations, allocates exact syllable timing and synthesizes an original synthetic voice. '
                    'Return compact JSON {line,melody}. The line must contain '+str(word_min)+' to '+str(word_max)+' words and at most '+str(syllable_max)+' syllables. '
                    +('Use a brief, meaningful phrase, not a full sentence. ' if word_max<=4 else '')+
                    '\nPHRASE SECONDS: '+str(row['frames']/RATE)+'\nPHRASE: '+str(idx)+' of '+str(len(rows))+
                    '\nTHEME: '+plan['theme']+'\nSECTION: '+group['development']+'\nPREVIOUS WORDS: '+previous_lyric+
                    '\nOWNER BRIEF: '+request['prompt'])
                def checked_lyrics(v):
                    allocated=allocate_lyrics(v,lexicon,row,tempo,PITCH_NAMES)
                    if allocated['line'].casefold() in used_lyrics and not re.search(r'chorus|refrain',group['name'],re.I):
                        raise ValueError('Repeated lyric outside a chorus; write meaningful new words')
                    return allocated
                lyric=accepted(f'Music phrase {idx} lyrics',lyric_prompt,checked_lyrics,512,
                     review_payload=lambda v:{**v,'syllables':len(checked_lyrics(v)['notes']),'verified_pronunciation':True})
                vocal=checked_lyrics(lyric);lyric_scores.append(vocal);previous_lyric=vocal['line'];used_lyrics.add(previous_lyric.casefold())
            receipts.append(render_phrase(root,row,raw,spec,score_sha,cancelled=cancelled,stage=stage,vocal=vocal,bpm=tempo))
        result,path=assemble(root,rows,receipts,len(plan['parts'])+int(vocal_requested),seconds,cancelled=cancelled,stage=stage)
        from .music_structure_audit import build_audit
        stage('Audit actual scored musical form (relative pitch, rhythm and section transitions)')
        structure_audit=build_audit(root,plan,rows,receipts)
        write_once(path/'music-structure-audit.json',structure_audit)
        if vocal_requested:
            write_once(path/'lyrics-and-vocal-score.json',{'schema':'cobble-synthetic-lyrics-v1','phrases':lyric_scores,
                       'dictionary_notice':'Carnegie Mellon Pronouncing Dictionary (0.6), copyright 1998 Carnegie Mellon University via NLTK data.',
                       'natural_singer_quality_verified':False})
        outputs=[]
        for fmt in formats:
            stop()
            if fmt=='midi':
                output,_=join_song_midi(root,rows,receipts,seconds,tempo,cancelled=cancelled)
            elif fmt=='wav':
                output=path/'mix.wav'
            else:
                stage('Export requested '+fmt.upper()+' from actual completed score audio')
                output,_=export(path/'mix.wav',fmt,'audio',cancelled=cancelled)
            outputs.append(str(output))
        return (f"Created {plan['title']}: {result['duration_seconds']:.3f} seconds ({seconds} requested), "
                f"{len(rows)} scored phrases, {len(plan['parts'])+int(vocal_requested)} synchronized stems. "
                +('Actual synthetic English lyric voice; not a natural or cloned singer. Lyrics and score: '+str(path/'lyrics-and-vocal-score.json')+'. ' if vocal_requested else 'Instrumental composition. ')
                +f"Requested output(s): {', '.join(outputs)}. Actual playable stereo PCM mix: {path/'mix.wav'}. Stems: {path}. "
                f"Actual score structure audit: {path/'music-structure-audit.json'}. "
                "The exact frame count and signal were verified. Musical merit and any publication rights remain separate review.")
