"""Evidence-only comparison of user-supplied literal transcriptions."""
from collections import Counter
import re,unicodedata

def requested(question):
    return bool(re.search(r'\b(?:Rongorongo|Rongaronga|Voynich|undeciphered|unknown script|unidentified script)\b',question,re.I)
        and re.search(r'\b(?:compar(?:e|ison|ing)|patterns?|frequenc(?:y|ies)|analyse|analyze|analysis|transcrib(?:e|ing))\b',question,re.I))

def observations(records):
    rows=[]
    for row in records:
        # Image captions are unverified observations rather than glyph evidence.
        if row.get('kind')!='text':continue
        source=row.get('content','')
        if not isinstance(source,str) or not 1<=len(source)<=9000:continue
        # No normalization or substitution, and no sequences crossing spaces.
        groups=[tuple(c for c in word if not unicodedata.category(c).startswith('C')) for word in source.split()]
        chars=Counter(c for g in groups for c in g)
        pairs=Counter(''.join(g[i:i+2]) for g in groups for i in range(len(g)-1))
        triples=Counter(''.join(g[i:i+3]) for g in groups for i in range(len(g)-2))
        rows.append(dict(filename=row['name'],codepoints=sum(chars.values()),distinct_codepoints=len(chars),
            frequent_codepoints=chars.most_common(12),repeated_pairs=[x for x in pairs.most_common(10) if x[1]>1],
            repeated_triples=[x for x in triples.most_common(10) if x[1]>1]))
    return rows
