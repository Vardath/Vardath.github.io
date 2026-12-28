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
