"""Offline calendar lexical evidence, never a translator or an automatic edit.

Full forms are derived from DateParser 1.5.1's locale data (BSD-3-Clause;
see accompanying license) with conservative exclusions and inflected forms.
A weekday token may also be a name or another word. Absence of a token is
not proof of an omission. Use as a diagnostic for source-grounded review.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
import json,unicodedata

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

def calendar_evidence(source,language,receipt):
    from .translation_multilingual import CODES
    code=source_code(receipt)
    target=CODES.get(language)
    if not code or not target:return None
    hits=mentions(source,code)
    return {'source_weekday_lexical_candidates':hits,'target_language_code':target} if hits else None

def review_hint(source,language,receipt):
    evidence=calendar_evidence(source,language,receipt)
    if not evidence:return ''
    return ('Independent offline calendar-word evidence (possible lexical matches, not a translation): '
            +json.dumps(evidence['source_weekday_lexical_candidates'],ensure_ascii=False)+'. '
            'Check whether these forms actually refer to weekdays in this source. Preserve the correct day and its single or recurring meaning; never convert a person’s name or a non-calendar word into a weekday. ')

def conflict(source,draft,language,receipt):
    evidence=calendar_evidence(source,language,receipt)
    if not evidence:return False
    target=mentions(draft,evidence['target_language_code'])
    if not target:return False # absence may be inflection, not proof
    a={x['weekday'] for x in evidence['source_weekday_lexical_candidates']}
    b={x['weekday'] for x in target}
    return bool(a!=b)
