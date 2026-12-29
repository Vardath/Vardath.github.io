"""Conservative source-bound Sanskrit Devanagari → IAST reading aid.

This is an orthographic operation, NOT a translation or a word segmenter.
The mapping follows conventional IAST vowel/consonant values; the Library
of Congress Sanskrit chart and IAST teaching materials document the values.
Unknown or accented signs are rejected rather than silently discarded.
"""
from __future__ import annotations
import unicodedata

_VOWELS=dict(zip('अआइईउऊऋॠऌॡएऐओऔ',
                 ('a','ā','i','ī','u','ū','ṛ','ṝ','ḷ','ḹ','e','ai','o','au'),strict=True))
_MARKS=dict(zip('ािीुूृॄॢॣेैोौ',
                ('ā','i','ī','u','ū','ṛ','ṝ','ḷ','ḹ','e','ai','o','au'),strict=True))
_CONSONANTS=dict(zip('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ',
                     ('k','kh','g','gh','ṅ','c','ch','j','jh','ñ','ṭ','ṭh','ḍ','ḍh','ṇ',
                      't','th','d','dh','n','p','ph','b','bh','m','y','r','l','v','ś','ṣ','s','h','ḷ'),strict=True))
_SIGNS={'ं':'ṃ','ः':'ḥ','ँ':'m̐','ऽ':"'",'।':'|','॥':'||'}
_SIGNS.update({chr(0x966+i):str(i) for i in range(10)})


def devanagari_iast(source:str)->str:
    """Romanize a plain Sanskrit source; preserve layout and punctuation.

    No schwa deletion (Sanskrit, not modern Hindi phonetics), sandhi
    expansion, conjectural restoration or sacred-text interpretation.
    """
    if not isinstance(source,str) or not source.strip() or len(source)>6500:
        raise ValueError('Expected a bounded nonempty Sanskrit source')
    text=unicodedata.normalize('NFC',source)
    if not any(ch in _VOWELS or ch in _CONSONANTS for ch in text):
        raise ValueError('No readable Devanagari text')
    parts=[];pending=False
    for ch in text:
        if ch in _MARKS or ch=='्':
            if not pending:raise ValueError('Vowel or virāma without a preceding consonant')
            if ch!='्':parts.append(_MARKS[ch])
            pending=False;continue
        if pending:
            parts.append('a');pending=False
        if ch in _CONSONANTS:parts.append(_CONSONANTS[ch]);pending=True
        elif ch in _VOWELS:parts.append(_VOWELS[ch])
        elif ch in _SIGNS:parts.append(_SIGNS[ch])
        elif ch.isspace() or unicodedata.category(ch)[0] in ('P','N') and not 0x900<=ord(ch)<=0x97f:
            parts.append(ch)
        else:raise ValueError('Unsupported or ambiguous script sign; no transliteration asserted')
    if pending:parts.append('a')
    return ''.join(parts)

# Scholarly graphemic (not reconstructed pronunciation) representation.
# Hebrew points may be ambiguous; shewa is retained as ə and qamats as ā.
_HEBREW=dict(zip('אבגדהוזחטיכךלמםנןסעפףצץקרשת',
    ('ʾ','b','g','d','h','w','z','ḥ','ṭ','y','k','k','l','m','m','n','n','s','ʿ','p','p','ṣ','ṣ','q','r','š','t'),strict=True))
_HEBREW_VOWELS={'\u05b0':'ə','\u05b1':'ĕ','\u05b2':'ă','\u05b3':'ŏ',
    '\u05b4':'i','\u05b5':'ē','\u05b6':'e','\u05b7':'a','\u05b8':'ā',
    '\u05b9':'ō','\u05ba':'ō','\u05bb':'u','\u05c7':'o'}
def hebrew_graphemic(source:str)->str:
    """Romanize written Hebrew/Aramaic letters and visible pointing.

    Not a phonetic reconstruction: don't infer unmarked vowels, distinguish
    shewa/Qamats ambiguities, or pronounce the divine name by conjecture.
    """
    if not isinstance(source,str) or not source.strip() or len(source)>6500:
        raise ValueError('Expected a bounded nonempty Hebrew-script source')
    text=unicodedata.normalize('NFD',source)
    if not any(ch in _HEBREW for ch in text):
        raise ValueError('No Hebrew-script letters')
    parts=[]; i=0
    while i<len(text):
        ch=text[i];i+=1
        if ch in _HEBREW:
            marks=[]
            while i<len(text) and unicodedata.combining(text[i]):
                marks.append(text[i]);i+=1
            if any(m not in _HEBREW_VOWELS and not 0x591<=ord(m)<=0x5af and m not in '\u05bc\u05bd\u05bf\u05c1\u05c2\u05c4\u05c5' for m in marks):
                raise ValueError('Unknown Hebrew-script mark')
            consonant=_HEBREW[ch]
            if ch=='ש' and '\u05c2' in marks:consonant='ś'
            vowel=''.join(_HEBREW_VOWELS[m] for m in marks if m in _HEBREW_VOWELS)
            if ch=='ו' and '\u05bc' in marks and not vowel:parts.append('ū');continue
            if ch=='ו' and vowel=='ō':parts.append('ō');continue
            # Dagesh and rafe are not sufficient to infer gemination in all
            # cases, so use a written mark rather than invent doubling.
            if '\u05bc' in marks:consonant+='·'
            if '\u05bf' in marks:consonant+='̱'
            parts.append(consonant+vowel)
        elif ch=='־':parts.append('-')
        elif ch=='׃':parts.append(':')
        elif ch.isspace() or unicodedata.category(ch)[0] in ('P','N') and not 0x590<=ord(ch)<=0x5ff:parts.append(ch)
        else:raise ValueError('Unsupported Hebrew-script sign')
    return ''.join(parts)
