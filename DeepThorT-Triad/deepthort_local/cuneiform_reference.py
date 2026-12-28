"""Reference-only lookup against the pinned CC0 Oracc Sign List.

Neither a match nor a model-proposed glyph verifies a visual reading or translation.
"""
from __future__ import annotations
import base64,gzip,hashlib,json,unicodedata
from functools import lru_cache
from pathlib import Path

SOURCE='https://github.com/oracc/osl/blob/9b5f358c29636a3c23c505e19a2f58dd2e9687ef/00lib/osl.asl'
INDEX_SHA256='3b9daae9747802d06dced747eaa4295781760d32d52ff0c2c7d38a86e515097d'
SOURCE_SHA256='b1555336f2595afb04d5da21aa78ce1d1f07421f34105ddc68629635fa852c0a'

def normal(text):
    return unicodedata.normalize('NFC',text).strip().casefold()

@lru_cache(maxsize=1)
def _index():
    blob=json.loads(Path(__file__).with_name('cuneiform_sign_index.json').read_text('utf8'))
    raw=gzip.decompress(base64.b64decode(blob['data'],validate=True))
    if hashlib.sha256(raw).hexdigest()!=INDEX_SHA256 or blob['sha256']!=INDEX_SHA256:raise ValueError('Reference data corrupted')
    data=json.loads(raw)
    if data['source']!=SOURCE or data['source_sha256']!=SOURCE_SHA256 or data['license']!='CC0-1.0':raise ValueError('Wrong reference provenance')
    lookup={}
    for name,oid,glyphs,readings in data['entries']:
        for kind,keys in [('sign_name',[name]),('unicode',glyphs),('reading',readings)]:
            for key in set(normal(k) for k in keys):
                if key:lookup.setdefault(key,[]).append((name,oid,glyphs,kind))
    return lookup

def match(label,limit=12):
    if not isinstance(label,str) or not 1<=len(label)<=100 or not 1<=limit<=30:raise ValueError('Invalid sign label or match limit')
    matches=_index().get(normal(label),[])
    # Preserve every distinct ambiguity; exact spelling is not visual verification.
    rows=[{'sign':name,'oid':oid,'unicode':glyphs,'matched_as':kind} for name,oid,glyphs,kind in matches[:limit]]
    return {'candidate':label,'matches':rows,'total_matches':len(matches),'truncated':len(matches)>limit,'visual_verified':False}

def annotate(observations):
    return {'source':SOURCE,'source_sha256':SOURCE_SHA256,'license':'CC0-1.0',
            'scope':'Reference matches only, not verified observations or translations.',
            'observations':[{'observation_index':i,'candidates':[match(v) for v in row['candidates']]} for i,row in enumerate(observations) if row['candidates']]}
