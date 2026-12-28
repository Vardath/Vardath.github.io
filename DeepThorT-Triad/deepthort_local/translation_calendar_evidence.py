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
    return json.loads(Path(__file__).with_name('translation_weekdays.json').read_text('utf8'))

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
    pair=receipt.get('pair','')
    if pair in ('indic-specialist','multilingual'):
        evidence=receipt.get('source_language_candidates')
        return evidence[0] if isinstance(evidence,(tuple,list)) and len(evidence)==1 else None
    token=pair.partition('-')[0]
    return token if token in _data() or token in ALIASES else None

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
        scan(r'at\s+half\s+past\s+(?P<h>'+hour+r')','past half')
        scan(r'at\s+(?P<h>'+hour+r')\s+(?P<m>'+minute+r')','exact')
        scan(r"at\s+(?P<h>"+hour+r")\s+o['’]clock",'exact')
    return [{'form':form,'clock_modulo_12':clock} for _,_,form,clock in sorted(hits)]

# Only explicit date-preposition forms in languages with clear full-day
# tokens justify detecting an omitted weekday. Never infer that a bare
# calendar-looking token is a date (Monday can be a person's name).
EXPLICIT_DAY_CUES={'en':r'on|by|before|after|until|since|next|last',
                   "fr":r"le|au|avant|après|depuis|jusqu[’']au",
                   'de':r'am|bis|vor|nach|seit|jeden|nächsten|letzten',
                   'nb':r'på|før|etter|innen|neste',
                   'da':r'på|før|efter|inden|næste',
                   'sv':r'på|före|efter|innan|nästa'}
def explicit_days(source,code,hits):
    cue=EXPLICIT_DAY_CUES.get(code)
    if not cue:return []
    text=_normalize(source)
    return [x for x in hits if re.search(r'(?<!\w)(?:'+cue+r')\s+(?:(?:next|last|nächsten|letzten)\s+)?'+re.escape(x['form'])+r'(?!\w)',text)]

def calendar_evidence(source,language,receipt):
    from .translation_multilingual import CODES
    code=ALIASES.get(source_code(receipt),source_code(receipt))
    target=CODES.get(language)
    if not code or not target:return None
    hits=mentions(source,code)
    clocks=clock_mentions(source,code)
    restrictive=code=='de' and bool(re.search(r'(?<!\w)erst\s+(?:nachdem|wenn|nach)\b',_normalize(source)))
    if not (hits or clocks or restrictive):return None
    return {'source_weekday_lexical_candidates':hits,'explicit_weekdays':explicit_days(source,code,hits),'source_clock_candidates':clocks,'restrictive_temporal_qualifier':restrictive,'target_language_code':target}

def review_hint(source,language,receipt):
    e=calendar_evidence(source,language,receipt)
    if not e:return ''
    return ('Independent offline temporal evidence (lexical candidates, not a translation): '
            +json.dumps(e,ensure_ascii=False)+'. '
            'Check weekday context and preserve explicit weekdays, restrictions (only after/not until), and each clock value. Clock values are modulo twelve, not an assertion about AM/PM. Do not infer a time from a name or unrelated number. ')

def conflict(source,draft,language,receipt):
    e=calendar_evidence(source,language,receipt)
    if not e:return False
    target=e['target_language_code']
    hits=mentions(draft,target)
    a={x['weekday'] for x in e['source_weekday_lexical_candidates']}
    b={x['weekday'] for x in hits}
    if a and b and a!=b:return True
    if target in EXPLICIT_DAY_CUES and {x['weekday'] for x in e['explicit_weekdays']}-b:return True
    ac={x['clock_modulo_12'] for x in e['source_clock_candidates']}
    bc={x['clock_modulo_12'] for x in clock_mentions(draft,target)}
    return bool(ac and bc and ac!=bc)
