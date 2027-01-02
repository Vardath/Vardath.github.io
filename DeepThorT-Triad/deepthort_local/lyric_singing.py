"""Local, explicitly synthetic sung English words on an exact musical score.

Pronunciation uses the pinned Carnegie Mellon Pronouncing Dictionary (0.6),
copyright 1998 Carnegie Mellon University, unrestricted research/commercial
use per the NLTK publisher metadata. Original additive resonator and consonant
DSP; no sampled human voice, cloning, external service or realism claim.
"""
from __future__ import annotations
import array,hashlib,math,os,re,tempfile,wave,zipfile
from pathlib import Path
from urllib.request import Request,urlopen
from .source_security import linked

URL='https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora/cmudict.zip'
SHA='d07cca47fd72ad32ea9d8ad1219f85301eeaf4568f8b6b73747506a71fb5afd6'
SIZE=896069
NOTICE='Pronunciation: CMU Pronouncing Dictionary (0.6), copyright 1998 Carnegie Mellon University, via NLTK data.'
VOWELS={'AA':(800,1150,2600),'AE':(690,1700,2550),'AH':(650,1250,2600),'AO':(570,850,2500),
        'AW':(780,1150,2600),'AY':(700,1450,2550),'EH':(550,1900,2650),'ER':(480,1350,1650),
        'EY':(500,1900,2600),'IH':(360,2000,2800),'IY':(290,2300,3000),'OW':(480,900,2450),
        'OY':(570,850,2500),'UH':(430,1100,2450),'UW':(300,850,2400)}
DIPHTHONGS={'AW':'UH','AY':'IY','EY':'IY','OW':'UW','OY':'IY'}
VOICED={'M':(250,1050,2200),'N':(250,1650,2500),'NG':(260,1650,2400),'L':(380,1200,2600),
        'R':(370,1300,1650),'W':(270,700,2400),'Y':(280,2250,2900)}
FRICATIVES={'F':(1200,False),'V':(1200,True),'TH':(1600,False),'DH':(1600,True),'S':(4600,False),
            'Z':(4600,True),'SH':(3000,False),'ZH':(3000,True),'HH':(1000,False)}
STOPS={'P':(1100,False),'B':(1100,True),'T':(4200,False),'D':(4200,True),'K':(2400,False),
       'G':(2400,True),'CH':(3300,False),'JH':(3300,True)}
PHONES=set(VOWELS)|set(VOICED)|set(FRICATIVES)|set(STOPS)
WORD=re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

def checked_archive(path):
    path=Path(path)
    if not path.is_file() or linked(path) or path.stat().st_size!=SIZE:
        raise ValueError('Pinned English pronunciation dictionary unavailable')
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=SHA:raise ValueError('Pronunciation dictionary changed')
    return data


def ensure_dictionary(state,cancelled):
    """Fixed verified public data dependency; never consume arbitrary links."""
    root=Path(state)/'pronunciation-assets';root.mkdir(parents=True,exist_ok=True)
    if linked(root):raise ValueError('Linked pronunciation directory')
    from .intelligence_mode_readiness import _file_guard
    lock=root/'dictionary.lock'
    if os.path.lexists(lock) and linked(lock):raise ValueError('Linked dictionary lock')
    with _file_guard(lock):
        path=root/'cmudict.zip'
        if path.exists():checked_archive(path);return path
        if cancelled():raise ValueError('Pronunciation acquisition cancelled')
        fd,tmp=tempfile.mkstemp(prefix='.cmudict-',dir=root)
        try:
            with os.fdopen(fd,'wb') as f,urlopen(Request(URL,headers={'User-Agent':'Cobble pronunciation asset'}),timeout=30) as r:
                size=0
                while block:=r.read(32768):
                    if cancelled():raise ValueError('Pronunciation acquisition cancelled')
                    size+=len(block)
                    if size>SIZE:raise ValueError('Unexpected dictionary download size')
                    f.write(block)
                f.flush();os.fsync(f.fileno())
            checked_archive(tmp);os.link(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
        return path


def read_lexicon(path):
    import io
    data=checked_archive(path);words={}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if set(z.namelist())!={'cmudict/','cmudict/cmudict','cmudict/README'} or z.getinfo('cmudict/cmudict').file_size!=3820830:
            raise ValueError('Unexpected dictionary member identity')
        # Parse the publisher's exact lines, without deserializing executable
        # data or extracting arbitrary archive paths.
        for line in z.read('cmudict/cmudict').decode('latin1').splitlines():
            pieces=line.split()
            if len(pieces)<3 or not pieces[1].isdigit():continue
            word=pieces[0].casefold()
            phones=tuple(pieces[2:])
            if WORD.fullmatch(word) and all(p.rstrip('012') in PHONES for p in phones):
                if word not in words:words[word]=phones
    if len(words)<100000:raise ValueError('Pronunciation dictionary incomplete')
    return words


def syllables(phones):
    """Conservative vowel-nucleus syllable division; keep every phone."""
    indices=[i for i,p in enumerate(phones) if p.rstrip('012') in VOWELS]
    if not indices:raise ValueError('Word has no verified vowel pronunciation')
    boundaries=[0]
    # Keep at least the final consonant of an internal cluster as onset.
    for a,b in zip(indices,indices[1:]):
        boundaries.append(b-1 if b-a>1 else b)
    boundaries.append(len(phones))
    return [phones[a:b] for a,b in zip(boundaries,boundaries[1:])]


def lyric_phrase_limits(row,bpm,ppq=480):
    """Return the same word and syllable bounds used by lyric validation."""
    seconds=row['frames']/22050
    ticks=row['ticks']
    breath=min(ppq,ticks//12)
    minimum=max(1,round(bpm*ppq*.14/60))
    return max(1,round(seconds*.35)),max(1,round(seconds*1.8)),(ticks-2*breath)//minimum


def verified_word_pronunciation(word,lexicon):
    """Prefer exact dictionary entries; derive regular possessives from a verified base."""
    key=word.casefold()
    exact=lexicon.get(key)
    if exact:return tuple(exact),'dictionary'
    if key.endswith("'s"):
        base=lexicon.get(key[:-2])
        if base and all(p.rstrip('012') in PHONES for p in base):
            last=base[-1].rstrip('012')
            if last in {'S','Z','SH','ZH','CH','JH'}:suffix=('IH0','Z')
            elif last in {'P','T','K','F','TH'}:suffix=('S',)
            else:suffix=('Z',)
            return tuple(base)+suffix,'dictionary-base-regular-possessive'
    raise ValueError('No verified English pronunciation for '+word)


def words_to_lyric(value):
    """Assemble model-selected separate words, never infer missing spaces or words."""
    if not isinstance(value,dict) or set(value)!={'words','melody'}:
        raise ValueError('Expected separate lyric words and melody')
    words=value['words']
    if not isinstance(words,list) or not 1<=len(words)<=100 or any(
        not isinstance(w,str) or len(w)>32 or not WORD.fullmatch(w) for w in words):
        raise ValueError('Each lyric word must be a separate English word')
    return {'line':' '.join(words),'melody':value['melody']}


def allocate_lyrics(value,lexicon,row,bpm,pitch_names,ppq=480):
    """The model writes lyrics and a melodic cell; a local timing tool meters syllables."""
    if not isinstance(value,dict) or set(value)!={'line','melody'}:
        raise ValueError('Expected lyric line and melody')
    line=value['line']
    if not isinstance(line,str) or not 1<=len(line)<=320 or '\x00' in line or re.search(r"[^A-Za-z' ,.!?;:\-]",line):
        raise ValueError('Write a short original English lyric line, words not phoneme labels')
    melody=value['melody']
    if not isinstance(melody,list) or not 4<=len(melody)<=8 or any(not isinstance(x,str) or x not in pitch_names or not 45<=pitch_names[x]<=84 for x in melody):
        raise ValueError('Use four to eight safe singable note names (MIDI 45–84)')
    if len(set(melody))<2:raise ValueError('Choose a varied vocal melody')
    tokens=WORD.findall(line);text=' '.join(tokens)
    low,high,syllable_limit=lyric_phrase_limits(row,bpm,ppq)
    if not low<=len(tokens)<=high:
        raise ValueError(f'Lyric has {len(tokens)} words; this phrase requires {low}–{high} words. Write a different meaningful line within that exact range.')
    units=[];pronunciation_sources=[]
    for word in tokens:
        phones,source=verified_word_pronunciation(word,lexicon)
        if source!='dictionary':pronunciation_sources.append({'word':word,'source':source})
        ss=syllables(phones)
        for i,unit in enumerate(ss):
            weight=3 if any(p.endswith('1') for p in unit) else 2
            units.append({'word':word,'syllable':i,'phones':list(unit),'weight':weight})
    if not units:raise ValueError('No sung content')
    # Deliberate accompaniment-only breath before and after. There is no
    # silence padding in the complete mix; accompaniment always continues.
    ticks=row['ticks'];lead=min(ppq,ticks//12);tail=min(ppq,ticks//12);available=ticks-lead-tail
    minimum=max(1,round(bpm*ppq*.14/60))
    if len(units)*minimum>available:raise ValueError(f'Lyric has {len(units)} syllables; this phrase fits at most {syllable_limit}. Use a shorter original line.')
    rest=available-len(units)*minimum;weights=sum(u['weight'] for u in units)
    spans=[minimum+rest*u['weight']//weights for u in units]
    order=sorted(range(len(units)),key=lambda i:(-(rest*units[i]['weight']%weights),i))
    for i in order[:available-sum(spans)]:spans[i]+=1
    start=lead;notes=[]
    for i,(u,length) in enumerate(zip(units,spans)):
        notes.append({'word':u['word'],'syllable':u['syllable'],'phones':u['phones'],
                      'start_tick':start,'duration_ticks':length,'pitch':pitch_names[melody[i%len(melody)]]})
        start+=length
    if start!=ticks-tail:raise ValueError('Vocal score timing mismatch')
    return {'line':line,'normalized_words':text,'notes':notes,'dictionary_sha256':SHA,**({'pronunciation_sources':pronunciation_sources} if pronunciation_sources else {}),'synthetic_lyric_voice':True,
            'neural_voice':False,'natural_singer_quality_verified':False}


def _phone_spans(phones,n,rate):
    # Assign short consonants and a sustained stressed vowel, enforcing
    # exact bounded syllable length. All phones stay audibly represented.
    weights=[]
    for p in phones:
        base=p.rstrip('012')
        if base in VOWELS:weights.append(9 if p.endswith('1') else 7)
        elif base in VOICED:weights.append(2)
        elif base in FRICATIVES:weights.append(2)
        else:weights.append(1)
    minimum=max(1,round(rate*.014))
    if n<len(phones)*minimum:raise ValueError('Syllable too short for phonetic rendering')
    left=n-len(phones)*minimum;total=sum(weights)
    spans=[minimum+left*w//total for w in weights]
    for i in sorted(range(len(phones)),key=lambda x:(-(left*weights[x]%total),x))[:n-sum(spans)]:spans[i]+=1
    return spans


def _resonances(freq,formants,rate):
    harmonics=[]
    for k in range(1,min(24,int((rate/2-1)//freq))+1):
        hz=k*freq
        strength=(.15+sum(g*math.exp(-.5*((hz-center)/bw)**2) for center,bw,g in zip(formants,(190,230,340),(1.,.65,.3))))/math.sqrt(k)
        harmonics.append((k,strength))
    normal=sum(a for _,a in harmonics)
    return [(k,a/normal) for k,a in harmonics]


def render_voice(score,row,bpm,rate,cancelled):
    """Render actual pitch-controlled phoneme audio into exact stereo PCM frames."""
    frame_count=row['frames'];output=array.array('h',[0])*(2*frame_count);positions=[]
    scale=rate*round(60000000/bpm)/(480*1000000)
    for note_index,note in enumerate(score['notes']):
        if cancelled():raise ValueError('Vocal synthesis cancelled')
        start=round(note['start_tick']*scale);end=round((note['start_tick']+note['duration_ticks'])*scale)
        if not 0<=start<end<=frame_count:raise ValueError('Vocal note not on phrase grid')
        freq=440*2**((note['pitch']-69)/12)
        spans=_phone_spans(note['phones'],end-start,rate);cursor=start;phase=0.;noise_state=(note_index+101)*7919;last_noise=0.
        for phone,length in zip(note['phones'],spans):
            token=phone.rstrip('012');formants=VOWELS.get(token) or VOICED.get(token)
            # Smooth vowel transitions; consonants synthesize deterministic
            # noise or voiced resonance rather than silently dropping words.
            coeff=_resonances(freq,formants,rate) if formants else ()
            coeff2=_resonances(freq,VOWELS[DIPHTHONGS[token]],rate) if token in DIPHTHONGS else coeff
            for i in range(length):
                pos=cursor+i
                if pos%4096==0 and cancelled():raise ValueError('Vocal synthesis cancelled')
                t=(pos-start)/rate;vibrato=18*min(1,t/.12)*math.sin(2*math.pi*5.2*t)
                phase=(phase+2*math.pi*freq*2**(vibrato/1200)/rate)%(2*math.pi)
                env=min(1,i/max(1,rate*.009),(length-1-i)/max(1,rate*.013))
                if coeff:
                    blend=max(0.,min(1.,(i/length-.35)/.65))
                    signal=sum((a+(b-a)*blend)*math.sin(k*phase) for (k,a),(_,b) in zip(coeff,coeff2))
                    if token in VOICED:signal*=.60
                else:
                    # Fixed seeded noise: high-pass for sibilance, bursts
                    # with a short voiced portion for stop consonants.
                    noise_state=(1664525*noise_state+1013904223)&0xffffffff
                    white=(noise_state/2147483648.-1.)
                    high=(white-last_noise)*.5;last_noise=white
                    center,voiced=(FRICATIVES if token in FRICATIVES else STOPS)[token]
                    color=min(1.,center/5000)
                    signal=(white*(1-color)+high*color)*(.35 if token in FRICATIVES else .25)
                    if token in STOPS:signal*=min(1.,i/max(1,length*.45))
                    if voiced:signal+=.22*math.sin(phase)
                # Expressive envelope at complete syllable boundaries.
                envelope=min(1,(pos-start)/max(1,rate*.012),(end-1-pos)/max(1,rate*.018))
                sample=round(max(-1,min(1,signal*env*envelope))*5800)
                output[2*pos]=sample;output[2*pos+1]=sample
            cursor+=length
        if cursor!=end:raise ValueError('Phonetic timing mismatch')
        positions.append({'word':note['word'],'syllable':note['syllable'],'pitch':note['pitch'],
                          'phones':note['phones'],'start_frame':start,'frames':end-start})
    if not any(output):raise ValueError('No actual voice signal')
    return output,{'voice_backend':'local English synthetic phonetic singing','notes':positions,
                   'frames':frame_count,'pronunciation_verified':True,'synthetic_lyric_voice':True,
                   'natural_voice_quality_verified':False,'listening_verified':False}


def write_wave(path,samples,rate):
    data=array.array('h',samples)
    if os.sys.byteorder!='little':data.byteswap()
    with wave.open(str(path),'wb') as out:
        out.setnchannels(2);out.setsampwidth(2);out.setframerate(rate);out.writeframes(data.tobytes())


def add_voice_to_mix(mix,voice,rate):
    with wave.open(str(mix),'rb') as f:
        if (f.getnframes()*2,f.getnchannels(),f.getsampwidth(),f.getframerate())!=(len(voice),2,2,rate):
            raise ValueError('Voice/mix alignment mismatch')
        original=array.array('h');original.frombytes(f.readframes(f.getnframes()))
        if os.sys.byteorder!='little':original.byteswap()
    sums=[a+b for a,b in zip(original,voice)]
    if max(abs(v) for v in sums)>32767:raise ValueError('Vocal mix would clip')
    write_wave(mix,array.array('h',sums),rate)
