"""Offline calendar lexical evidence, never a translator or an automatic edit.

Full forms are derived from DateParser 1.5.1's locale data (BSD-3-Clause;
see accompanying license) with conservative exclusions and inflected forms.
A weekday token may also be a name or another word. Absence of a token is
not proof of an omission. Use as a diagnostic for source-grounded review.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import json,unicodedata,re

ALIASES={'no':'nb','fil':'tl','iw':'he','in':'id'}
NONSEGMENTED={'zh','ja','th','lo'}

@lru_cache(maxsize=1)
def _data():
    table=json.loads(Path(__file__).with_name('translation_weekdays.json').read_text('utf8'))
    # Georgian weekday base names: Unicode CLDR Georgian locale (48).
    # Independently derived common dative and deadline inflections.
    # Sunday კვირა can also mean 'week'; do not flag ambiguous tokens.
    georgian=('ორშაბათი','სამშაბათი','ოთხშაბათი','ხუთშაბათი','პარასკევი','შაბათი')
    table['ka']={day: [word,word[:-1]+'ს',word[:-1]+'ამდე',word[:-1]+'იდან']
                 for day,word in zip(('monday','tuesday','wednesday','thursday','friday','saturday'),georgian)}
    # Polish inflected weekday forms omitted from the base locale table.
    # The Polish Academy of Sciences WSJP entries document these cases:
    # https://wsjp.pl/haslo/podglad/8162/sroda and related weekday entries.
    for day, forms in {
        'monday':['poniedziałku','poniedziałkiem'],
        'tuesday':['wtorku','wtorkiem'],
        'wednesday':['środą','środy','środzie'],
        'thursday':['czwartku','czwartkiem'],
        'friday':['piątku','piątkiem'],
        'saturday':['soboty','sobotą','sobocie'],
        'sunday':['niedzieli','niedzielą'],
    }.items():
        table['pl'][day].extend(forms)
    return table

def _normalize(s):
    return unicodedata.normalize('NFC',s).casefold()

def _letter(c):
    return bool(c) and (c.isalpha() or unicodedata.category(c).startswith('M'))

def mentions(text,code):
    code=ALIASES.get(code,code)
    if not isinstance(text,str) or not code or len(text)>2600:return []
    data=_data().get(code,{})
    value=_normalize(text)
    matches=[]
    for day,forms in data.items():
        for form in forms:
            word=_normalize(form)
            start=0
            while (i:=value.find(word,start))>=0:
                j=i+len(word);start=j
                if code not in NONSEGMENTED and (_letter(value[i-1] if i else '') or _letter(value[j:j+1])):continue
                matches.append((i,j,day,word))
    # Longest complete expression at each position wins; discard overlaps
    # and contradictory meanings rather than introducing artificial facts.
    selected=[]
    for i,j,day,word in sorted(set(matches),key=lambda x:(x[0],-(x[1]-x[0]),x[2])):
        if any(i<row[1] and row[0]<j for row in selected):continue
        if any(pos==i and end==j and d!=day for pos,end,d,_ in matches):continue
        selected.append((i,j,day,word))
    return [{'form':word,'weekday':day} for _,_,day,word in selected]

def source_code(receipt):
    if not isinstance(receipt,dict):return None
    explicit=receipt.get('source_language')
    candidates=receipt.get('source_language_candidates') or ()
    if explicit and isinstance(explicit,str) and not isinstance(candidates,str):
        if not candidates or set(candidates)=={explicit}:return explicit
        return None
    pair=receipt.get('pair','')
    if pair in ('indic-specialist','multilingual','hymt3','translategemma'):
        evidence=receipt.get('source_language_candidates')
        return evidence[0] if isinstance(evidence,(tuple,list)) and len(evidence)==1 else None
    token=pair.partition('-')[0]
    return token if token in _data() or token in ALIASES or token in ('af','is') else None

# Explicit clock expressions: hours are modulo twelve, because an
# unqualified clock time does not establish AM/PM. Reject bare numbers.
CLOCK_WORDS={
    'en':'one two three four five six seven eight nine ten eleven twelve',
    'de':'eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf',
    'nb':'ett to tre fire fem seks sju åtte ni ti elleve tolv',
    'da':'et to tre fire fem seks syv otte ni ti elleve tolv',
    'sv':'ett två tre fyra fem sex sju åtta nio tio elva tolv',
}
MINUTE_WORDS={
    'en':{'oh five':5,'five':5,'ten':10,'fifteen':15,'twenty':20,'twenty-five':25,'thirty':30,'forty':40,'forty-five':45,'fifty':50,'fifty-five':55},
    'de':{'fünf':5,'zehn':10,'fünfzehn':15,'zwanzig':20,'fünfundzwanzig':25,'dreißig':30,'vierzig':40,'fünfundvierzig':45,'fünfzig':50,'fünfundfünfzig':55},
}
# Written English time expressions with explicit day parts. A span is
# normalized only when it is unambiguous, e.g. quarter to 8 in the evening.
# Do not change quoted or metalinguistic material, dates, or durations.
_EN_HOUR={word:i for i,word in enumerate(CLOCK_WORDS['en'].split(),1)}
_EN_MINUTE={**MINUTE_WORDS['en'],'quarter':15,'a quarter':15}
_EN_HOUR_PATTERN=r'(?:'+ '|'.join(_EN_HOUR)+r'|[0-9]{1,2})'
_EN_MINUTE_PATTERN=r'(?:'+ '|'.join(sorted(_EN_MINUTE,key=len,reverse=True))+r'|[0-9]{1,2})'
_EN_CLOCK=re.compile(
    r'(?<!\w)(?P<cue>at|by)\s+(?:(?P<offset>half|'+_EN_MINUTE_PATTERN+
    r')\s+(?P<relative>past|to)\s+(?P<rh>'+_EN_HOUR_PATTERN+
    r')|(?P<h>'+_EN_HOUR_PATTERN+r')(?:(?::(?P<digits>[0-9]{2}))|(?:\s+(?P<minutes>'+
    _EN_MINUTE_PATTERN+r"))|(?:\s+o[’']clock))?)"
    r'\s+(?P<period>in the (?:morning|afternoon|evening)|a\.?m\.?|p\.?m\.?)(?!\w)',re.I)

def explicit_english_clocks(text):
    if not isinstance(text,str) or len(text)>2600:return []
    def num(token,table):
        return int(token) if token.isdigit() else table.get(token)
    hits=[]
    for m in _EN_CLOCK.finditer(text):
        g={k:v.casefold() if v else v for k,v in m.groupdict().items()}
        h=num(g['rh'] or g['h'],_EN_HOUR)
        if not h or h>12:continue
        if g['relative']:
            if g['offset']=='half' and g['relative']=='to':continue
            minute=30 if g['offset']=='half' else num(g['offset'],_EN_MINUTE)
            if minute is None or not 1<=minute<=59:continue
            if g['relative']=='to':
                h=(h-1)%12 or 12
                minute=60-minute
        else:minute=num(g['digits'] or g['minutes'] or '0',_EN_MINUTE)
        if minute is None or not 0<=minute<=59:continue
        period=g['period'].replace('.','')
        # Avoid ambiguous daypart around midnight/noon in colloquial prose.
        if h==12 and period.startswith('in the'):continue
        pm=period in ('pm','in the afternoon','in the evening')
        hour=h%12+(12 if pm else 0)
        hits.append({'form':m.group(),'clock_modulo_12':f'{h}:{minute:02d}',
                     'clock_24h':f'{hour:02d}:{minute:02d}',
                     'start':m.start(),'end':m.end(),'cue':m.group('cue')})
    return hits

def normalize_specialist_source(source,source_code,target_code):
    # Use only on the recurrent low-resource routes, where ordinary time
    # wording repeatedly caused meaning loss. Keep the exact original for
    # review and provenance. The normalized copy is an inference input only.
    if not isinstance(source,str) or len(source)>2600:
        return source
    if target_code=='en' and source_code=='th':
        return _normalize_thai_clocks(source)
    if target_code=='en' and source_code in ('af','lt','sw'):
        return _normalize_relative_clocks(source,source_code)
    if source_code!='en' or target_code not in ('km','ka'):
        return source
    if re.search(r"""["“”«»`]|(?<!\w)'[^']+'(?!\w)""",source) or re.search(
        r'\b(?:quote|quoted|phrase|expression|spelled|wording|literal|verbatim)\b',source,re.I):
        return source
    for hit in reversed(explicit_english_clocks(source)):
        if not re.search(r'in the (?:morning|afternoon|evening)$',hit['form'],re.I):continue
        # Do not normalize an already numeric 24h expression.
        source=source[:hit['start']]+hit['cue']+' '+hit['clock_24h']+source[hit['end']:]
    return source

def numeric_24h_clocks(text,code):
    if not isinstance(text,str) or len(text)>2600:return set()
    # No clock inference from a bare number. Khmer clock marker and Georgian
    # hour inflections delimit numeric time; English uses an explicit at/by.
    patterns={
        'en':r'(?<!\w)(?:at|by)\s+(?P<h>[0-9]{1,2}):(?P<m>[0-9]{2})(?![\w:])',
        'km':r'ម៉ោង[\s\u200b]*(?P<h>\d{1,2}):(?P<m>\d{2})(?![\d:])',
        'ka':r'(?<![\d:])(?P<h>\d{1,2}):(?P<m>\d{2})\s*(?:საათ(?:ზე|ამდე|იდან)|ს)(?!\w)',
    }
    result=set()
    for m in re.finditer(patterns.get(code,r'(?!)'),text,re.I):
        hour,minute=int(m['h']),int(m['m'])
        if 0<=hour<=23 and 0<=minute<=59 and (hour==0 or hour>12):
            result.add(f'{hour:02d}:{minute:02d}')
    return result

def normalized_source_identity(source,source_code,target_code):
    from hashlib import sha256
    normalized=normalize_specialist_source(source,source_code,target_code)
    return {'normalized_source_sha256':sha256(normalized.encode('utf8')).hexdigest()} if normalized!=source else {}

def clock_mentions(text,code):
    code=ALIASES.get(code,code)
    if code not in CLOCK_WORDS or not isinstance(text,str) or len(text)>2600:return []
    words={word:i for i,word in enumerate(CLOCK_WORDS[code].split(),1)}
    if code=='de':words.update({'ein':1,'eine':1})
    if code=='nb':words.update({'syv':7,'en':1})
    if code=='sv':words['en']=1
    hour=r'(?:'+ '|'.join(sorted(words,key=len,reverse=True))+r'|[0-9]{1,2})'
    minute=r'(?:'+ '|'.join(sorted(MINUTE_WORDS.get(code,{}),key=len,reverse=True))+r'|[0-9]{1,2})' if code in MINUTE_WORDS else r'[0-9]{1,2}'
    cue={'en':'at','de':'um','nb':'klokka|klokken|kl','da':'klokken|kl','sv':'klockan|kl'}[code]
    def number(v,lookup):return int(v) if v.isdigit() else lookup.get(v)
    hits=[]
    def scan(pattern,rule):
        for m in re.finditer(r'(?<!\w)'+pattern+r'(?!\w)',_normalize(text)):
            g=m.groupdict();h=number(g['h'],words)
            if h is None or not 0<=h<=23:continue
            if rule=='next half':h=(h-1)%12;mi=30
            elif rule=='past half':mi=30
            elif rule=='quarter past':mi=15
            elif rule=='quarter to':h=(h-1)%12;mi=45
            else:mi=number(g.get('m') or '0',MINUTE_WORDS.get(code,{}))
            if mi is None or not 0<=mi<=59:continue
            if any(m.start()<b and a<m.end() for a,b,*_ in hits):continue
            hits.append((m.start(),m.end(),m.group(),f'{h%12 or 12}:{mi:02d}'))
    # A colon is a strong clock cue only when preceded by an explicit
    # time preposition; avoid interpreting arbitrary ratios or identifiers.
    scan(r'(?:'+cue+r')\.?\s+(?P<h>[0-9]{1,2})[:.](?P<m>[0-9]{2})','exact')
    if code in ('de','nb','da','sv'):
        # In these languages half [hour] means half an hour BEFORE it.
        scan(r'(?:'+cue+r')\.?\s+halb\s+(?P<h>'+hour+r')' if code=='de' else r'(?:'+cue+r')\.?\s+hal[vf]\s+(?P<h>'+hour+r')','next half')
    if code=='de':
        scan(r'um\s+(?P<h>'+hour+r')\s+uhr\s+(?P<m>'+minute+r')','exact')
        scan(r'um\s+(?P<h>'+hour+r')\s+uhr','exact')
    if code=='en':
        scan(r'at\s+(?:a\s+)?quarter\s+past\s+(?P<h>'+hour+r')','quarter past')
        scan(r'at\s+(?:a\s+)?quarter\s+to\s+(?P<h>'+hour+r')','quarter to')
        scan(r'at\s+(?P<m>'+minute+r')\s+past\s+(?P<h>'+hour+r')','exact')
        scan(r'at\s+half\s+past\s+(?P<h>'+hour+r')','past half')
        scan(r'at\s+(?P<h>'+hour+r')\s+(?P<m>'+minute+r')','exact')
        scan(r"at\s+(?P<h>"+hour+r")\s+o['’]clock",'exact')
    if code=='en':
        for exact in explicit_english_clocks(text):
            hits=[row for row in hits if not (exact['start']<row[1] and row[0]<exact['end'])]
            hits.append((exact['start'],exact['end'],exact['form'],exact['clock_modulo_12']))
    return [{'form':form,'clock_modulo_12':clock} for _,_,form,clock in sorted(hits)]

# Source-bound clock relations, separate from bare calendar tokens.
# Afrikaans clock compounds: Stellenbosch University Language Centre,
# Afrikaans Module Guide (2022), p. 15; Icelandic clock grammar: University
# of Iceland, Ég fíla íslensku, Klukkan (2025). These are original bounded
# parsers, not reproduced dictionary entries. A number spaced from "uur"
# without a time cue may be a duration and is deliberately excluded.
_AF_CLOCK_WORDS={w:i for i,w in enumerate(
    'een twee drie vier vyf ses sewe agt nege tien elf twaalf dertien veertien vyftien sestien sewentien agtien negentien twintig'.split(),1)}
_AF_CLOCK_WORDS.update({'een-en-twintig':21,'twee-en-twintig':22,'drie-en-twintig':23,'vier-en-twintig':24})
_IS_CLOCK_WORDS={w:i for i,w in enumerate(
    'eitt tvö þrjú fjögur fimm sex sjö átta níu tíu ellefu tólf þrettán fjórtán fimmtán sextán sautján átján nítján tuttugu'.split(),1)}
_IS_CLOCK_WORDS.update({'tuttugu og eitt':21,'tuttugu og tvö':22,'tuttugu og þrjú':23,'tuttugu og fjögur':24})
# Vytautas Magnus University, SEAGULL Lithuanian A2.13 Laikas;
# Dambriūnas, Klimas & Schmalstieg, Beginner's Lithuanian, time chapter.
_LT_CLOCK_WORDS={w:i for i,w in enumerate('pirmos dviejų trijų keturių penkių šešių septynių aštuonių devynių dešimties vienuolikos dvylikos'.split(),1)}
_LT_CLOCK_WORDS.update({w:i for i,w in enumerate('pirmos antros trečios ketvirtos penktos šeštos septintos aštuntos devintos dešimtos vienuoliktos dvyliktos'.split(),1)})
_EN_CLOCK_WORDS={w:i for i,w in enumerate(CLOCK_WORDS['en'].split(),1)}
_CLOCK_REL={'af':{'voor':'before','ná':'after','na':'after','om':'at'},
            'is':{'fyrir':'before','eftir':'after','um':'at',None:'at'},
            'lt':{'prieš':'before','po':'after','iki':'until'},
            'en':{'before':'before','after':'after','at':'at','by':'by','until':'until',
                  'no later than':'by','no earlier than':'after'}}
_TH_CLOCK_WORDS={w:i for i,w in enumerate('หนึ่ง สอง สาม สี่ ห้า หก เจ็ด แปด เก้า สิบ สิบเอ็ด สิบสอง'.split(),1)}
_TH_CLOCK_WORDS['เอ็ด']=1
def _thai_clock_relations(text):
    # Thai marks daypart as part of the clock expression, not an
    # independent modifier. Recognize only explicit, unambiguous forms
    # and a bounded set of adjacent temporal relation markers.
    hours=r'(?:'+ '|'.join(sorted(_TH_CLOCK_WORDS,key=len,reverse=True))+r'|[0-9๐-๙]{1,2})'
    pattern=(r'(?P<rel>ก่อน|หลัง|เวลา)?\s*(?:'
             r'บ่าย\s*(?P<af>'+hours+r')\s*โมง|'
             r'(?P<am>'+hours+r')\s*โมงเช้า|'
             r'(?P<ev>'+hours+r')\s*โมงเย็น|'
             r'ตี\s*(?P<early>'+hours+r')|'
             r'(?P<night>'+hours+r')\s*ทุ่ม)(?P<half>ครึ่ง)?')
    results=[]
    for match in re.finditer(pattern,text):
        g=match.groupdict()
        field=next((k for k in ('af','am','ev','early','night') if g[k]),None)
        token=g[field]
        hour=int(token) if token.isdecimal() else _TH_CLOCK_WORDS[token]
        bounds={'af':(1,4,12),'am':(6,11,0),'ev':(4,6,12),'early':(1,5,0),'night':(1,5,18)}
        low,high,offset=bounds[field]
        if not low<=hour<=high:continue
        # A bare ตี followed by a numeral may mean striking N objects.
        # Admit the early-morning construction only with a time cue.
        if field=='early' and not g['rel']:continue
        h=hour+offset;minute=30 if g['half'] else 0
        results.append({'form':match.group().strip(),'relation':{'ก่อน':'before','หลัง':'after','เวลา':'at',None:'at'}[g['rel']],
                        'clock_modulo_12':f'{h%12 or 12}:{minute:02d}','clock_24h':f'{h:02d}:{minute:02d}'})
    return results

def _normalize_thai_clocks(source):
    """Use unambiguous numeric clock notation for the inference copy only.

    Thai usually has no inter-word spaces, but spaces can separate clauses.
    Only normalize an explicit relation at such a boundary. Keep ambiguous
    expressions, quoted text and incomplete minute expressions untouched.
    See NIU SEAsite Thai Time System and W3C Thai Layout Requirements.
    """
    if re.search(r"""["“”„«»`]|(?<!\w)'[^']+'(?!\w)""",source):return source
    if re.search(r'คำพูด|คำว่า|ข้อความ|วลี|สะกด|หมายถึง|แปลว่า|ตัวอย่าง|อ้างอิง',source):return source
    replacements=[]
    for hit in _thai_clock_relations(source):
        form=hit['form']
        relation=re.match(r'(ก่อน|หลัง|เวลา)\s*',form)
        if not relation or form[relation.end():].startswith('ตี'):continue
        matches=list(re.finditer(re.escape(form),source))
        if len(matches)!=1:continue
        m=matches[0]
        # A fused word such as วันก่อน could be the previous day.
        if m.start() and not (source[m.start()-1].isspace() or
                              source[m.start()-1] in '.!?;,:。！？'):continue
        tail=source[m.end():]
        if re.match(r'\s*(?:[0-9๐-๙]|นาที|นาฬิกา|ครึ่ง|'+
                    '|'.join(sorted(_TH_CLOCK_WORDS,key=len,reverse=True))+r')',tail):continue
        prefix=relation.group(1)
        value=(prefix if prefix=='เวลา' else prefix+'เวลา')+' '+hit['clock_24h']+' น.'
        if tail and not tail[0].isspace() and tail[0].isalnum():value+=' '
        replacements.append((m.start(),m.end(),value))
    for a,b,value in sorted(set(replacements),reverse=True):
        source=source[:a]+value+source[b:]
    return source

# University of Kansas Kiswahili, Lesson 17, gives the conventional
# sunrise/sunset-relative clock, with explicit hour/daypart combinations.
# https://kiswahili.ku.edu/sites/kiswahili/files/documents/lessons/lesson_17.pdf
_SW_HOURS={word:i for i,word in enumerate(
    ("moja","mbili","tatu","nne","tano","sita","saba","nane","tisa","kumi","kumi na moja","kumi na mbili"),1)}
_SW_DAYPART={"asubuhi":range(1,6),"mchana":range(6,10),"jioni":range(10,13),
             "usiku":range(1,10),"alfajiri":range(10,13)}
def _swahili_clock_relations(text):
    hours="|".join(sorted(_SW_HOURS,key=len,reverse=True))
    pattern=(r"(?<!\w)(?:(?P<rel>kabla ya|baada ya|hadi|mpaka)\s+)?saa\s+"
             r"(?P<h>"+hours+r")(?:\s+kamili|\s+na\s+(?P<half>nusu))?"
             r"\s+(?P<period>"+"|".join(_SW_DAYPART)+r")(?!\w)")
    results=[]
    for match in re.finditer(pattern,_normalize(text)):
        h=_SW_HOURS[match["h"]];period=match["period"]
        if h not in _SW_DAYPART[period]:continue
        hour=(h+6)%12
        if period in ("mchana","jioni") or period=="usiku" and h<6:hour+=12
        minute=30 if match["half"] else 0
        relation={None:"at","kabla ya":"before","baada ya":"after","hadi":"until","mpaka":"until"}[match["rel"]]
        results.append({"form":match.group(),"relation":relation,
                        "clock_modulo_12":f"{hour%12 or 12}:{minute:02d}",
                        "clock_24h":f"{hour:02d}:{minute:02d}"})
    return results

def clock_relation_mentions(text,code):
    """Decode explicit whole clock phrases without assuming a daypart."""
    if not isinstance(text,str) or len(text)>2600:return []
    if code=='th':return _thai_clock_relations(text)
    if code=='sw':return _swahili_clock_relations(text)
    table={'af':_AF_CLOCK_WORDS,'is':_IS_CLOCK_WORDS,'lt':_LT_CLOCK_WORDS,'en':_EN_CLOCK_WORDS}.get(code)
    if table is None:return []
    hours=r'(?:'+ '|'.join(map(re.escape,sorted(table,key=len,reverse=True)))+r'|[0-9]{1,2})'
    if code=='af':
        # Afrikaans half N is thirty minutes before N (Unicode CLDR af;
        # South African Department of Basic Education 2012 SAL P1, 1.21).
        # Quarter-hour forms follow the same source-bound clock grammar.
        # South African Department of Basic Education, Grade 3 Mathematics
        # Afrikaans Test (2013), Q5; Grade 2 learner workbook p.35.
        pattern=r'(?P<rel>voor|ná|na|om)\s+(?:half[ -]?(?P<half>'+hours+r')|kwart\s+(?P<quarterrel>oor|voor)\s+(?P<quarter>'+hours+r')|(?P<h>'+hours+r')-?uur|(?P<n>[0-9]{1,2}):(?P<m>[0-9]{2}))'
    elif code=='lt':
        # Explicit half-hour constructions govern a genitive clock numeral.
        # Keep the narrow directional pattern separate from generic fractions.
        pattern=r'(?P<rel>prieš|po|iki)\s+pus(?:ę|ės)\s+(?P<half>'+ '|'.join(map(re.escape,sorted(table,key=len,reverse=True)))+r')'
    elif code=='is':
        pattern=r'(?:(?P<rel>fyrir|eftir|um)\s+)?(?:klukkan|kl\.)\s*(?:(?P<n>[0-9]{1,2}):(?P<m>[0-9]{2})|(?P<h>'+hours+r'))'
        # A standalone "klukkan þrjú" is at three; "klukkan er þrjú" is
        # a clock reading, not a temporal argument. The latter won't match.
    else:
        pattern=r'(?P<rel>no later than|no earlier than|before|after|at|by|until)\s+(?:(?P<special>midnight|noon)|half(?:\s+|[-‑])(?:(?P<halfrel>past|to)(?:\s+|[-‑]))?(?P<half>'+hours+r')|(?:a\s+)?quarter\s+(?P<quarterrel>past|to)\s+(?P<quarter>'+hours+r')|(?P<n>[0-9]{1,2}):(?P<m>[0-9]{2})|(?P<h>'+hours+r')\s+o[’\']clock|(?P<bare>'+hours+r')(?=\s*(?:[.!?,;]|$|a\.?m\.?|p\.?m\.?|in the (?:morning|afternoon|evening)|at night)))(?:\s+(?P<period>a\.?m\.?|p\.?m\.?|in the (?:morning|afternoon|evening)|at night))?'
    results=[]
    for m in re.finditer(r'(?<!\w)'+pattern+r'(?![\w:]|\s+(?:og|en)\s+)',_normalize(text)):
        g=m.groupdict()
        token=g.get('h') or g.get('n') or g.get('bare') or g.get('half') or g.get('quarter')
        special=g.get('special')
        h=(0 if special=='midnight' else 12) if special else int(token) if token.isdigit() else table[token]
        minute=int(g.get('m') or 0)
        if g.get('half'):
            if not 1<=h<=12:continue
            if code in ('af','lt') or g.get('halfrel')=='to':h=(h-1)%12 or 12
            minute=30
        if g.get('quarter'):
            if not 1<=h<=12:continue
            if g.get('quarterrel') in ('voor','to'):
                h=(h-1)%12 or 12
                minute=45
            else:
                minute=15
        if not 0<=h<=24 or not 0<=minute<=59 or (h==24 and minute):continue
        # English at/before eight can also refer to age; only compare when
        # the other language explicitly marks a clock phrase.
        period=(g.get('period') or '').replace('.','')
        hour24=None
        if special or h==0 or h>12:hour24=h%24
        elif code=='en' and g.get('n') and len(g['n'])==2 and g['n'].startswith('0') and not period:hour24=h
        elif period in ('am','pm') or (period.startswith('in the') and h!=12):
            hour24=(h%12)+(12 if period in ('pm','in the afternoon','in the evening') else 0)
        results.append({'form':m.group(),'relation':_CLOCK_REL[code][g.get('rel')],
                        'clock_modulo_12':f'{h%12 or 12}:{minute:02d}',
                        'clock_24h':f'{hour24:02d}:{minute:02d}' if hour24 is not None else None})
    return results

def _normalize_relative_clocks(source,code):
    """Disambiguate explicit clock relations for inference, never edit the original.

    No AM/PM is invented for Afrikaans or Lithuanian. Swahili's explicitly
    qualified sunrise-relative hours are mapped to a 24-hour clock. Abstain
    on quotations, names of expressions, or phrases without an explicit
    temporal relation.
    """
    if re.search(r"""["“”„«»`]|(?<!\w)'[^']+'(?!\w)""",source):return source
    meta={'af':r'\b(?:woord|woorde|uitdrukking|aanhaling|letterlik|beteken|gespel)\b',
          'lt':r'\b(?:žodis|žodžiai|frazė|citata|reiškia|pažodžiui|rašoma)\b',
          'sw':r'\b(?:neno|maneno|kauli|nukuu|maana|humaanisha|inamaanisha|huandikwa)\b'}
    if re.search(meta[code],source,re.I):return source
    if re.search(r'\b(?:quote|quoted|phrase|expression|spelled|wording|literal|verbatim)\b',source,re.I):return source
    relations={'af':r'(?:voor|ná|na|om)\s+','lt':r'(?:prieš|po|iki)\s+',
               'sw':r'(?:kabla ya|baada ya|hadi|mpaka)\s+'}
    # Require the full phrase to occur exactly once and not be part of an
    # identifier. Shared parser must have recognized an unambiguous clock.
    replacements=[]
    for hit in clock_relation_mentions(source,code):
        form=hit['form']
        if code=='af' and not re.search(r'\b(?:half|kwart)|uur$',form):continue
        if code=='lt' and not re.search(r'\bpus[ęės]',form):continue
        if code=='sw' and not hit['clock_24h']:continue
        matches=list(re.finditer(r'(?<!\w)'+re.escape(form)+r'(?!\w)',source,re.I))
        if len(matches)!=1:continue
        m=matches[0]
        relation=re.match(relations[code],m.group(),re.I)
        if not relation:continue
        # Do not reinterpret fractional phrases followed by an explicit
        # unit or non-clock ordinal. Match the complete source clock phrase.
        tail=source[m.end():]
        if code=='lt' and re.match(r'\s+(?:metų|dienų|mėnesių|kilogramų|valandų)\b',tail,re.I):continue
        clock=hit['clock_24h'] or hit['clock_modulo_12'] if code in ('af','sw') else hit['clock_modulo_12']
        if code=='sw':
            # Keep the explicit source daypart alongside the Western clock
            # notation. Without it a model may emit an ambiguous 10:00 or
            # 12:00, or lose a meaningful morning/evening qualifier.
            period=re.search(r'\b(?:asubuhi|mchana|jioni|usiku|alfajiri)$',form)
            if not period:continue
            clock+=' '+period.group()
        replacements.append((m.start(),m.end(),relation.group()+clock))
    for a,b,value in sorted(set(replacements),reverse=True):
        source=source[:a]+value+source[b:]
    return source

def compact_clock_hint(source,code):
    """Prioritize independently parsed clock values before long reference hints.

    Only use the same conservative normalization as specialist inference.
    Original wording remains authoritative; no AM/PM is guessed.
    """
    if code not in ('af','lt','sw','th') or not isinstance(source,str):return ''
    normalized=normalize_specialist_source(source,code,'en')
    if normalized==source:return ''
    return ('Source-only clock notation (same source, explicit temporal expressions '
            'normalized; not a candidate translation): '+json.dumps(normalized,ensure_ascii=False)+
            '. Preserve the stated temporal relation and clock value. Do not invent AM/PM. ')


def clock_relation_conflicts(source,draft,language,receipt):
    """Reject explicit contradictory clock values/relations, not paraphrases."""
    code=source_code(receipt)
    if code not in ('af','is','th','lt','sw') or language.casefold()!='english':return []
    a,b=clock_relation_mentions(source,code),clock_relation_mentions(draft,'en')
    if not a or len(a)!=len(b) or len(a)>8:return []
    # Match by source relation and clock value rather than sentence position:
    # translations can legitimately reorder clauses. Allow compatible deadline
    # paraphrases, and only diagnose when no complete matching is possible.
    incompatible={'before':{'at','after'},'after':{'at','before'},'at':{'before','after'}}
    if code=='af' and len(a)==1 and re.search(r'\bmoet\b',source,re.I) and not re.search(r'\b(?:nie|geen)\b[^.!?]{0,35}\bvoor\b',source,re.I):
        # A mandatory positive task with an explicit voor deadline excludes
        # the endpoint. Keep ordinary conversational arrival paraphrases
        # compatible and do not apply to prohibitions (not before = until).
        incompatible['before'].add('by')
    def equivalent(x,y):
        return (x['clock_modulo_12']==y['clock_modulo_12'] and
                not (x['clock_24h'] and x['clock_24h']!=y['clock_24h'] and (y['clock_24h'] or code in ('th','sw'))) and
                y['relation'] not in incompatible.get(x['relation'],set()))
    def match(i,remaining):
        if i==len(a):return True
        return any(match(i+1,remaining-{j}) for j in remaining if equivalent(a[i],b[j]))
    if match(0,set(range(len(b)))):return []
    return ['Explicit source clock constraints '+json.dumps(a,ensure_ascii=False)+
            ' do not match the target clock constraints '+json.dumps(b,ensure_ascii=False)+
            '. Preserve each actual value and temporal relation; check the source before accepting.']

# Only explicit date-preposition forms in languages with clear full-day
# tokens justify detecting an omitted weekday. Never infer that a bare
# calendar-looking token is a date (Monday can be a person's name).
EXPLICIT_DAY_CUES={'en':r'on|by|before|after|until|since|next|last',
                   "fr":r"le|au|avant|après|depuis|jusqu[’']au",
                   'de':r'am|bis|vor|nach|seit|jeden|nächsten|letzten',
                   'nb':r'på|før|etter|innen|neste',
                   'da':r'på|før|efter|inden|næste',
                   'sv':r'på|före|efter|innan|nästa',
                   'pl':r'przed|po|do|od|w|we'}
def explicit_days(source,code,hits):
    cue=EXPLICIT_DAY_CUES.get(code)
    if not cue:return []
    text=_normalize(source)
    return [x for x in hits if re.search(r'(?<!\w)(?:'+cue+r')\s+(?:(?:next|last|nächsten|letzten)\s+)?'+re.escape(x['form'])+r'(?!\w)',text)]


# Source-bound restrictive quantity markers. A bare "だけ" can mean
# extent (as much as), and Chinese "只" can be a classifier. Require a
# specific quantifier construction or unmistakable restrictive verb.
_JA_NUMBER=r'[0-9０-９一二三四五六七八九十百千何数]+'
_JA_COUNTER=r'(?:ページ|頁|個|つ|枚|本|冊|人|件|回|行|箇所|台|匹|時間|分|日|文字|語|項目|部分|種類|章|段落|杯|袋|箱)'
_RESTRICTED_SOURCE={
    'ja':r'(?:'+_JA_NUMBER+_JA_COUNTER+r'(?:の[^。！？、]{1,14})?だけ)(?!でなく|でもなく|ではなく|である|だが|ど)|(?<!できる)(?<!出来る)だけ(?:を|が)(?![も])',
    'zh':r'(?:(?:仅仅?|只)(?:需要|允许|能|可(?:以)?|检查|使用|取出|阅读|确认|保留|查看|剩下|剩余))',
}
_RESTRICTED_TARGET={
    'en':r"\b(?:only|just|solely|exclusively|merely|alone|nothing but|nothing else|no more than|no other|no need to|limit(?:ed)? to|restrict(?:ed)? to)\b",
    'fr':r"\b(?:seulement|uniquement|exclusivement|simplement|juste|rien que|pas plus de|limité(?:e|es|s)? à|restreint(?:e|es|s)? à)\b|\b(?:ne|n[’'])[^.!?]{0,140}\bqu(?:e\b|[’'])",
    'de':r"\b(?:nur|lediglich|bloß|allein|ausschließlich|nicht mehr als|keine weiteren|beschränkt auf|begrenzt auf)\b",
}
def restrictive_quantity(source,code):
    pattern=_RESTRICTED_SOURCE.get(code)
    if not pattern:return []
    return [m.group() for m in re.finditer(pattern,_normalize(source))]


_THRESHOLD_SOURCE={
    'ja':{
        'inclusive_lower':r'[0-9０-９一二三四五六七八九十百千]+(?:度|メートル|キロ|人|個|冊|歳|分|時間)以上',
        'inclusive_upper':r'[0-9０-９一二三四五六七八九十百千]+(?:度|メートル|キロ|人|個|冊|歳|分|時間)以下',
        'exclusive_upper':r'[0-9０-９一二三四五六七八九十百千]+(?:度|メートル|キロ|人|個|冊|歳|分|時間)未満',
    },
    'en':{'inclusive_lower':r'\bat least\s+(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b',
          'inclusive_upper':r'\bat most\s+(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b'},
    'de':{'inclusive_lower':r'\bmindestens\s+(?:[0-9]+|ein(?:e|en|er|em)?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn)\b',
          'inclusive_upper':r'\bhöchstens\s+(?:[0-9]+|ein(?:e|en|er|em)?|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn)\b'},
}
_THRESHOLD_OPPOSITES={
    'en':{'inclusive_lower':r'\b(?:more than|greater than|above|over)\s+(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b',
          'inclusive_upper':r'\b(?:less than|fewer than|under|below)\s+(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b',
          'exclusive_upper':r'\b(?:at most|no more than|up to)\s+(?:[0-9]+|one|two|three|four|five|six|seven|eight|nine|ten)\b'},
    'fr':{'inclusive_lower':r'\b(?:plus de|supérieur à)\s+\d+\b',
          'inclusive_upper':r'\b(?:moins de|inférieur à)\s+\d+\b',
          'exclusive_upper':r"\b(?:au plus|jusqu[’']à)\s+\d+\b"},
    'de':{'inclusive_lower':r'\b(?:mehr als|über)\s+\d+\b',
          'inclusive_upper':r'\b(?:weniger als|unter)\s+\d+\b',
          'exclusive_upper':r'\b(?:höchstens|bis zu)\s+\d+\b'},
}
def _threshold_number(text):
    # Conservative, bounded decoder of actual observed number tokens.
    text=unicodedata.normalize('NFKC',text)
    if (m:=re.search(r'[0-9]+',text)):return int(m.group())
    if (m:=re.search(r'[一二三四五六七八九十百千]+',text)):
        digits={x:i for i,x in enumerate('一二三四五六七八九',1)}
        scales={'十':10,'百':100,'千':1000};total=0;pending=0
        for c in m.group():
            if c in digits:pending=digits[c]
            else:total+=(pending or 1)*scales[c];pending=0
        return total+pending
    for code in ('en','de'):
        for i,word in enumerate(CLOCK_WORDS[code].split(),1):
            if re.search(r'(?<!\w)'+word+r'(?!\w)',text):return i
    if re.search(r'\bein(?:e|en|er|em)?\b',text):return 1
    return None

def threshold_candidates(source,code):
    return [{'expression':m.group(),'relation':name,'number':_threshold_number(m.group())}
            for name,pattern in _THRESHOLD_SOURCE.get(code,{}).items()
            for m in re.finditer(pattern,_normalize(source))]

# Explicit relative-week expressions contain a specific time reference.
# Conservative full forms (not an inference from vague "upcoming").
_RELATIVE_WEEK = {
    'zh': {'next':r'(?:下周|下星期|下个星期|下個星期|下禮拜|下礼拜)', 'previous':r'(?:上周|上星期|上个星期|上個星期|上禮拜|上礼拜)'},
    'ja': {'next':r'来週', 'previous':r'先週'},
    'en': {'next':r'\b(?:next week|the following week)\b', 'previous':r'\b(?:last week|the previous week)\b'},
    'fr': {'next':r'\b(?:la semaine prochaine|la semaine suivante)\b', 'previous':r'\b(?:la semaine dernière|la semaine précédente)\b'},
}
def relative_week_mentions(text,code):
    if not isinstance(text,str) or len(text)>2600:return []
    return [label for label,pattern in _RELATIVE_WEEK.get(code,{}).items() if re.search(pattern,_normalize(text))]

def relative_weekday_mentions(text,code):
    """Specific relative weekdays, distinct from an unspecified week."""
    if not isinstance(text,str) or len(text)>2600:return set()
    source=_normalize(text)
    hits=set()
    for day,forms in _data().get(code,{}).items():
        for form in forms:
            word=re.escape(_normalize(form))
            if code=='zh':
                # 下周一 / 下星期一, rather than a bare week reference.
                patterns={'next':r'下'+word,'previous':r'上'+word}
            elif code=='ja':
                patterns={'next':r'来週(?:の)?'+word,'previous':r'先週(?:の)?'+word}
            elif code=='en':
                patterns={'next':r'(?<!\w)(?:next|the following)\s+'+word+r'(?!\w)',
                          'previous':r'(?<!\w)(?:last|the previous)\s+'+word+r'(?!\w)'}
            elif code=='fr':
                patterns={'next':r'(?<!\w)'+word+r'\s+(?:prochain|suivant)(?!\w)',
                          'previous':r'(?<!\w)'+word+r'\s+(?:dernier|précédent)(?!\w)'}
            else:continue
            for direction,pattern in patterns.items():
                if re.search(pattern,source):hits.add((direction,day))
    return hits

# The source must expressly limit when an action is possible. Plain "after"
# is deliberately not a restriction. These patterns are advisory review cues,
# not replacements to insert in the translations.
_TEMPORAL_RESTRICT={
    'fi':r"(?<!\w)vasta\s+(?:huomenna|tänään|eilen|myöhemmin|ensi\s+viikolla|maanantaina|tiistaina|keskiviikkona|torstaina|perjantaina|lauantaina|sunnuntaina)(?!\w)",
    'en':r"(?<!\w)(?:only\s+(?:after|once|when)|not\s+until)(?!\w)",
    'de':r"(?<!\w)erst\s+(?:nachdem|wenn|nach)\b",
    'da':r"(?<!\w)først\s+(?:klokken|kl\.?|når|efter)\b",
    'nb':r"(?<!\w)først\s+(?:klokken|klokka|kl\.?|når|etter)\b",
    'sv':r"(?<!\w)först\s+(?:klockan|kl\.?|när|efter)\b",
    'fr':r"(?<!\w)(?:seulement|uniquement)\s+(?:après|lorsque|quand)\b",
}
_TEMPORAL_TARGET={
    'en':r"\b(?:only\s+(?:after|once|when|then|at|tomorrow|today|yesterday|later|next\s+week|(?:mon|tues|wednes|thurs|fri|satur|sun)day)|(?:tomorrow|today|yesterday|later|next\s+week|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\s+only|not\s+until|no\s+earlier\s+than|not\b[^.!?]{0,100}\b(?:until|before)|cannot\b[^.!?]{0,100}\buntil)\b",
    'ja':r"(?:初めて|はじめて|ようやく|やっと|(?:て|で)から(?:でなければ|でないと|じゃないと|でなければならない|のみ)|(?:た|の)後(?:で|に)?(?:のみ|だけ|に限)|までは?[^。！？]{0,50}(?:ない|なかった|ません|ませんでした|ず)|以前(?:は|に)?[^。！？]{0,50}(?:ない|なかった|ません|ず))",
    'fr':r"\b(?:seulement|uniquement)\s+(?:après|lorsque|quand|alors)\b|\b(?:ne|n[’'])[^.!?]{0,100}\b(?:qu[’']après|qu[’']une fois|que lorsque|pas avant)\b",
}
_DEICTIC_PERIOD={
    'en':r"\bthat\s+(?:morning|afternoon|evening|night|day)\b",
    'fr':r"\b(?:ce\s+matin|cet\s+après-midi|ce\s+soir|cette\s+nuit|ce\s+jour)[-‑– ]là\b",
}
_PRESENT_PERIOD={
    'en':r"\bthis\s+(?:morning|afternoon|evening|night|day)\b",
    'fr':r"\b(?:ce\s+matin|cet\s+après-midi|ce\s+soir|cette\s+nuit|ce\s+jour)\b(?![-‑– ]là)",
}

def calendar_evidence(source,language,receipt):
    from .translation_multilingual import CODES
    code=ALIASES.get(source_code(receipt),source_code(receipt))
    target=CODES.get(language)
    if not code or not target:return None
    hits=mentions(source,code)
    clocks=clock_mentions(source,code)
    clock_relations=clock_relation_mentions(source,code) if code in ('af','is','th','lt','sw') else []
    full_clocks=[{k:x[k] for k in ('form','clock_24h')} for x in explicit_english_clocks(source)] if code=='en' else []
    restrictive=bool(code in _TEMPORAL_RESTRICT and re.search(_TEMPORAL_RESTRICT[code],_normalize(source)))
    deictic_period=bool(code in _DEICTIC_PERIOD and re.search(_DEICTIC_PERIOD[code],_normalize(source)))
    restricted=restrictive_quantity(source,code)
    thresholds=threshold_candidates(source,code)
    weeks=relative_week_mentions(source,code)
    relative_days=relative_weekday_mentions(source,code)
    if not (hits or clocks or clock_relations or restrictive or restricted or thresholds or weeks or relative_days or deictic_period):return None
    return {'source_weekday_lexical_candidates':hits,'explicit_weekdays':explicit_days(source,code,hits),'source_clock_candidates':clocks,'source_clock_relations':clock_relations,'explicit_24h_clock_candidates':full_clocks,'restrictive_temporal_qualifier':restrictive,'nonpresent_deictic_period':deictic_period,'restrictive_quantity_expressions':restricted,'quantitative_threshold_candidates':thresholds,'target_language_code':target,'explicit_relative_weeks':weeks,'explicit_relative_weekdays':sorted(relative_days)}

def roundtrip_fact_diagnostics(source,receipt):
    """Exact-source English diagnostic for low-resource translation candidates.

    The reverse translation can itself be wrong. Only compare explicit
    nontrivial cardinals, explicit weekdays and unambiguous compass adjectives, and only when
    the real receipt belongs to this complete source. This reports a
    discrepancy, not a certified mistranslation or an automatic edit.
    """
    from hashlib import sha256
    if (not isinstance(source,str) or not isinstance(receipt,dict) or source_code(receipt)!='en'
            or receipt.get('pair') not in ('hymt3','translategemma','multilingual','indic-specialist')
            or receipt.get('source_sha256')!=sha256(source.encode('utf8')).hexdigest()
            or not isinstance(receipt.get('roundtrip'),str)
            or len(receipt['roundtrip'])>2600):
        return {}
    en=receipt['roundtrip']
    values={word:i for i,word in enumerate(
        'two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(),2)}
    def cardinals(text):
        # Do not independently tokenize composite numbers or currency,
        # decimal, dates, ordinals, IDs and unit conversions as simple facts.
        hits=[]
        for m in re.finditer(r'(?<![\w.,:/-])(?:[2-9]|1[0-9]|'+ '|'.join(values)+r')(?![\w.,:/-])',_normalize(text)):
            token=m.group()
            # English "twenty three", "five hundred" are not small counts.
            before=_normalize(text[max(0,m.start()-15):m.start()])
            after=_normalize(text[m.end():m.end()+15])
            if re.search(r'(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand)\s*$',before) or re.match(r'\s+(?:hundred|thousand|million|billion)\b',after):continue
            value=int(token) if token.isdigit() else values[token]
            hits.append({'form':token,'value':value})
        return hits
    def directions(text):
        return [{'form':m.group(),'direction':m.group().removesuffix('ern')}
                for m in re.finditer(r'\b(?:north|south|east|west)ern\b',_normalize(text))]
    diagnostics={}
    a,b=cardinals(source),cardinals(en)
    if a and b and {x['value'] for x in a}!={x['value'] for x in b}:
        diagnostics['cardinal_candidates']={'source':a,'reverse_diagnostic':b}
    a,b=directions(source),directions(en)
    if a and b and {x['direction'] for x in a}!={x['direction'] for x in b}:
        diagnostics['compass_adjectives']={'source':a,'reverse_diagnostic':b}
    # Reverse translation is not proof: two independently explicit but
    # conflicting weekdays demand review. Bare names are not temporal facts.
    a=explicit_days(source,'en',mentions(source,'en'))
    b=explicit_days(en,'en',mentions(en,'en'))
    if a and b and {x['weekday'] for x in a}!={x['weekday'] for x in b}:
        diagnostics['explicit_weekdays']={'source':a,'reverse_diagnostic':b}
    a,b=clock_mentions(source,'en'),clock_mentions(en,'en')
    if a and b and {x['clock_modulo_12'] for x in a}!={x['clock_modulo_12'] for x in b}:
        diagnostics['explicit_clock_values']={'source':a,'reverse_diagnostic':b}
    a={x['clock_24h'] for x in explicit_english_clocks(source)}|numeric_24h_clocks(source,'en')
    b={x['clock_24h'] for x in explicit_english_clocks(en)}|numeric_24h_clocks(en,'en')
    if a and b and a!=b:
        diagnostics['explicit_24h_clock_values']={'source':sorted(a),'reverse_diagnostic':sorted(b)}
    # The two texts are both in English, so when a personal subject pronoun
    # is explicitly female or male in each (and not mixed), an opposite
    # pronoun is evidence to recheck the forward translation. An omitted
    # pronoun or a mixed set of people is not treated as contradiction.
    def personal_subjects(text):
        return set(re.findall(r'\b(?:he|she)\b',_normalize(text)))
    ga,gb=personal_subjects(source),personal_subjects(en)
    if len(ga)==len(gb)==1 and ga!=gb:
        diagnostics['explicit_personal_subject_pronouns']={'source':sorted(ga),'reverse_diagnostic':sorted(gb)}
    # Explicit incompatible lexical senses anchored to source context. This
    # is a review signal even for one changed material fact, not a word
    # substitution, and never treats a synonymous reverse as failure.
    # Exclude passages containing both alternatives, where mere word
    # presence cannot establish which thing or action belongs to which role.
    contrasts=(
        ('drying_vs_wetting',r"\b(?:dried|drying|dry)\b",r"\b(?:wet|wetted|wetting|moisten(?:ed|ing)?)\b"),
        ('net_vs_pole',r"\b(?:fishing\s+)?nets?\b",r"\b(?:fishing\s+)?(?:poles?|rods?)\b"),
        ('basket_vs_pole',r"\bbaskets?\b",r"\b(?:bamboo\s+)?poles?\b"),
        ('basket_vs_rice_sack',r"\bbaskets?\b",r"\b(?:bags?|sacks?)\s+of\s+rice\b"),
        ('orange_fruit_vs_apple',r"\b(?:an|one)\s+orange(?=\s*(?:[,.!?;:]|$|\b(?:and|or|from|for|each|before|after|at|on|in|with)\b))|\boranges\b",r"\bapples?\b"),
    )
    for label,left,right in contrasts:
        a,b=_normalize(source),_normalize(en)
        # Orange alone can denote the colour; the source pattern above
        # requires a fruit-compatible count or a plural noun.
        for first,second in ((left,right),(right,left)):
            sa,rb=re.search(first,a),re.search(second,b)
            if sa and rb and not re.search(second,a) and not re.search(first,b):
                diagnostics[label]={'source':sa.group(),'reverse_diagnostic':rb.group()}
                break
    return diagnostics


def review_hint(source,language,receipt):
    e=calendar_evidence(source,language,receipt)
    facts=roundtrip_fact_diagnostics(source,receipt)
    hint=''
    if facts:
        hint=('Independent source-versus-reverse diagnostic (reverse translation may be wrong): '+json.dumps(facts,ensure_ascii=False)+'. Recheck each discrepancy directly against the exact source and target before accepting the unchanged machine draft; distinguish a reverse error from a forward error. Do not infer facts or replace words mechanically. ')
    if not e:return hint
    return hint+('Independent offline temporal evidence (lexical candidates, not a translation): '
            +json.dumps(e,ensure_ascii=False)+'. '
            'Check weekday context and preserve explicit weekdays and relative weeks, restrictions (only after/not until; explicit restrictive quantity or action means only that amount or action; Japanese だけを restricts the direct object, not the destination, time, instrument or recipient), numeric thresholds (inclusive boundaries are not strict comparisons), and each clock value. Clock values are modulo twelve unless explicit_24h_clock_candidates or source_clock_relations contains an explicit clock_24h value; preserve its 24-hour value and distinguish a duration from a clock time. Do not infer a time from a name or unrelated number. ')

def conflict(source,draft,language,receipt):
    if clock_relation_conflicts(source,draft,language,receipt):return True
    # An unchanged draft with a concrete reverse discrepancy warrants a
    # focused review/alternate route, not silent acceptance. An edited draft
    # cannot be assessed using the old draft's reverse translation.
    if isinstance(receipt,dict) and isinstance(receipt.get('draft'),str) and draft.strip()==receipt['draft'].strip() and roundtrip_fact_diagnostics(source,receipt):return True
    e=calendar_evidence(source,language,receipt)
    if not e:return False
    target=e['target_language_code']
    # Require an independent retry if an explicit time restriction is
    # absent, or if a non-present deictic period has become distinctly present.
    if e['restrictive_temporal_qualifier'] and target in _TEMPORAL_TARGET and not re.search(_TEMPORAL_TARGET[target],_normalize(draft)):
        return True
    if e['nonpresent_deictic_period'] and target in _PRESENT_PERIOD and re.search(_PRESENT_PERIOD[target],_normalize(draft)) and not re.search(_DEICTIC_PERIOD[target],_normalize(draft)):
        return True
    if target in _RELATIVE_WEEK:
        source_relative=set(map(tuple,e['explicit_relative_weekdays']))
        target_relative=relative_weekday_mentions(draft,target)
        if source_relative-target_relative:return True
        # A source-specific next/last weekday can be expressed without a
        # separate word for week. An unspecified week cannot become a day.
        covered=set(relative_week_mentions(draft,target))|{direction for direction,day in source_relative & target_relative}
        if set(e['explicit_relative_weeks'])-covered:return True
    if e['restrictive_quantity_expressions'] and target in _RESTRICTED_TARGET and not re.search(_RESTRICTED_TARGET[target],_normalize(draft)):
        return True
    # For a single Japanese object-focus restriction, English 'only to',
    # 'only at', etc. attaches the restriction to a different phrase.
    # An equivalent object restriction elsewhere is still allowed. The
    # flag requests source-grounded review, it does not rewrite the output.
    if (target=='en' and source_code(receipt)=='ja' and
            len(e['restrictive_quantity_expressions'])==1 and
            e['restrictive_quantity_expressions'][0].endswith('を')):
        markers=list(re.finditer(_RESTRICTED_TARGET['en'],_normalize(draft)))
        if len(markers)==1 and markers[0].group() in ('only','solely','exclusively','just'):
            if re.match(r'\s+(?:to|at|in|on|for|with|from|by|during|before|after)\b',
                        _normalize(draft)[markers[0].end():]):
                return True
    # Do not treat absence of a particular threshold phrase as a definitive
    # omission; translations may use equivalent syntax or symbols. Flag an
    # explicit opposite comparison only when a single threshold exists.
    thresholds=e['quantitative_threshold_candidates']
    if len(thresholds)==1 and (opposite:=_THRESHOLD_OPPOSITES.get(target,{}).get(thresholds[0]['relation'])) and thresholds[0]['number'] is not None and any(_threshold_number(m.group())==thresholds[0]['number'] for m in re.finditer(opposite,_normalize(draft))):
        if not re.search(r'\b(?:or equal to|or more|or less|or fewer|or above|or below|and above|and below|ou égal|oder gleich|oder mehr|oder weniger)\b',_normalize(draft)):
            return True
    hits=mentions(draft,target)
    a={x['weekday'] for x in e['source_weekday_lexical_candidates']}
    b={x['weekday'] for x in hits}
    if a and b and a!=b:return True
    if target in EXPLICIT_DAY_CUES and {x['weekday'] for x in e['explicit_weekdays']}-b:return True
    ac={x['clock_modulo_12'] for x in e['source_clock_candidates']}
    bc={x['clock_modulo_12'] for x in clock_mentions(draft,target)}
    if ac and bc and ac!=bc:return True
    if source_code(receipt)=='en':
        a={x['clock_24h'] for x in e['explicit_24h_clock_candidates']}|numeric_24h_clocks(source,'en')
        b=numeric_24h_clocks(draft,target)
        # An explicit target 24h value that conflicts is negative evidence.
        # Unparsed/ambiguous target time is not itself proof of omission.
        if len(a)==len(b)==len(ac)==1 and b-a:return True
    return False
