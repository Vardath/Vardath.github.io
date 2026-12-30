"""Offline, source-form dictionary candidates for deciphered languages.
Data only, immutable public archives. No source text sent to the Internet.
The dictionary is not a translator; inflections, alternate senses and
missing entries remain explicit. Never use it to decipher an unknown script.
"""
from __future__ import annotations
from collections import defaultdict
from hashlib import sha256
from html import unescape
from pathlib import Path
from tempfile import NamedTemporaryFile
import json,os,re,unicodedata,urllib.request
from .source_security import linked

MANIFEST=json.loads(Path(__file__).with_name('lexicon_manifest.json').read_text(encoding='utf8'))
PACKS=MANIFEST['files']
ROOT=Path(__file__).resolve().parents[1]/'models'/'classical-lexicon'
ALIASES={'ancient egyptian':'ancient egyptian','middle egyptian':'ancient egyptian','late egyptian':'ancient egyptian','biblical hebrew':'hebrew','ancient hebrew':'hebrew','biblical aramaic':'aramaic','vedic sanskrit':'sanskrit','rigveda':'sanskrit','ṛgveda':'sanskrit','pāli':'pali','dhammapada':'pali','koine greek':'ancient greek','classical greek':'ancient greek',"ge'ez":'geez','geʽez':'geez','syriac':'classical syriac'}
def language(question):
    if not re.search(r'\b(?:translat(?:e|ion|ing)|literal rendering|word meanings|glosses|transliterate)\b',question,re.I):return None
    if re.search(r'\b(?:what (?:would|will) happen if|what if|if I were to|could I|can I|Voynich|Rongorongo|Rongaronga|undeciphered)\b',question,re.I):return None
    aliases={**{k:k for k in PACKS},**ALIASES}
    # A named destination must not be mistaken for the source language.
    question=re.sub(r'\b(?:into|to)\s+(?:'+ '|'.join(re.escape(x) for x in sorted(aliases,key=len,reverse=True))+r')(?!\w)','',question,flags=re.I)
    # Match longer explicit language names first; target language may be
    # mentioned too. English is never a dictionary pack here.
    for name in sorted(aliases,key=len,reverse=True):
        if re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',question,re.I):return aliases[name]
    return None

def valid(path,kind):
    spec=PACKS[kind]
    if not path.is_file() or linked(path) or path.stat().st_size!=spec['bytes']:return False
    with path.open('rb') as handle:
        h=sha256()
        for b in iter(lambda:handle.read(1024*1024),b''):h.update(b)
    return h.hexdigest()==spec['sha256']

def acquire(kind,root=ROOT):
    if kind not in PACKS:raise ValueError('Unknown dictionary pack')
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    if linked(root) or linked(root.parent):raise ValueError('Linked lexicon cache refused')
    path=root/(kind.replace(' ','-')+'.tsv')
    if valid(path,kind):return path
    if path.exists() or path.is_symlink():raise ValueError('Existing dictionary failed integrity check')
    spec=PACKS[kind];tmp=None
    try:
        with NamedTemporaryFile(dir=root,prefix='dictionary-',suffix='.part',delete=False) as out:
            tmp=Path(out.name); h=sha256(); count=0
            with urllib.request.urlopen(urllib.request.Request(spec['url'],headers={'User-Agent':'Cobble offline lexicon'}),timeout=45) as r:
                for block in iter(lambda:r.read(1024*1024),b''):
                    count+=len(block)
                    if count>spec['bytes']:raise ValueError('Dictionary exceeds pinned release size')
                    h.update(block);out.write(block)
        if count!=spec['bytes'] or h.hexdigest()!=spec['sha256']:raise ValueError('Dictionary release digest mismatch')
        if path.exists():
            if not valid(path,kind):raise ValueError('Unexpected dictionary cache collision')
        else:os.replace(tmp,path)
        return path
    finally:
        if tmp and tmp.exists():tmp.unlink()

# UniMorph's pinned, data-only Wiktionary paradigms: CC BY-SA 3.0.
# They supply possible form/lemma combinations, not contextual grammatical analyses.
MORPH_PACKS={
    'old english':('ang','825a9e35208fd8fcbc340bd8129d69012386e048',7034720,'e1568ebdf73db88cf3adc1f9d976524d458ef0c9fc69fbef926d0af9dfe8d580'),
    'latin':('lat','050924c9f013e6aba4d7c87be243a1d79b6c5b10',40357629,'7aed5a2fd17c29474e85e315d42654d1794a3d3efc956b387714ca601a608a2b'),
    'gothic':('got','d3aa0b4386646cd6c7c24eb36796726d234ab418',14287321,'90983d0a16f46b34dc1056d29637d5aeabbb54d744ab37be8edfe22d5bc5b42b'),
}
def morphology_pack(kind,root=ROOT,*,download=True):
    code,rev,size,digest=MORPH_PACKS[kind]
    root=Path(root)
    path=root/(code+'-unimorph.tsv')
    def verified(p):
        if not p.is_file() or linked(p) or p.stat().st_size!=size:return False
        h=sha256()
        with p.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        return h.hexdigest()==digest
    if not download:return path if verified(path) else None
    root.mkdir(parents=True,exist_ok=True)
    if linked(root) or linked(root.parent):raise ValueError('Linked morphology cache refused')
    if verified(path):return path
    if path.exists() or path.is_symlink():raise ValueError('Existing morphology failed integrity check')
    tmp=None
    try:
        url=f'https://raw.githubusercontent.com/unimorph/{code}/{rev}/{code}'
        with NamedTemporaryFile(dir=root,prefix='morphology-',suffix='.part',delete=False) as out:
            tmp=Path(out.name);h=sha256();count=0
            with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Cobble offline morphology'}),timeout=45) as inp:
                for block in iter(lambda:inp.read(1024*1024),b''):
                    count+=len(block)
                    if count>size:raise ValueError('Morphology exceeds pinned size')
                    h.update(block);out.write(block)
        if count!=size or h.hexdigest()!=digest:raise ValueError('Morphology release digest mismatch')
        if path.exists():
            if not verified(path):raise ValueError('Morphology cache collision')
        else:os.replace(tmp,path)
        return path
    finally:
        if tmp and tmp.exists():tmp.unlink()

def morphology_lookup(source,path,kind,max_words=80):
    tokens=words(source)[:max_words]
    def key(s):
        n=normalized(s.replace('ä','æ').replace('Ä','Æ') if kind=='old english' else s,True)
        # Historical English editions vary in vowel and thorn spelling.
        # These are deliberately marked relaxed, never exact forms.
        return n.replace('ä','æ').replace('ð','þ') if kind=='old english' else n
    exact={normalized(w) for w in tokens};relaxed={key(w) for w in tokens}
    found=defaultdict(set);alternate=defaultdict(set)
    with Path(path).open(encoding='utf8') as f:
        for line in f:
            cols=line.rstrip('\n').split('\t')
            if len(cols)<3:continue
            lemma,form,features=cols[:3]
            n=normalized(form);r=key(form)
            record=(lemma[:100],features[:160])
            if n in exact:found[n].add(record)
            elif r in relaxed:alternate[r].add(record)
    rows=[]
    for token in tokens:
        values=found[normalized(token)];mode='exact form'
        if not values:
            values=alternate[key(token)];mode='orthography-folded candidate'
        if values:
            rows.append({'form':token,'match':mode,'candidate_count':len(values),
                         'possibilities':[list(x) for x in sorted(values)[:5]]})
    return rows

def normalized(text,fold=False):
    text=unicodedata.normalize('NFC',text).casefold()
    return ''.join(c for c in unicodedata.normalize('NFD',text) if unicodedata.category(c)!='Mn') if fold else text

def words(source):
    # Include attached combining marks and internal apostrophes.
    word=''; result=[]
    for c in source:
        if c.isalpha() or (word and (unicodedata.category(c).startswith('M') or c in "'’")):word+=c
        elif word:result.append(word.rstrip("'’"));word=''
    if word:result.append(word.rstrip("'’"))
    return list(dict.fromkeys(result))

def gloss(raw):
    # Never display/render executable HTML. Preserve boundaries between
    # dictionary alternatives and remove all tags/attributes.
    raw=re.sub(r'</(?:li|ol|ul|div|p)>|<br\s*/?>','; ',raw,flags=re.I)
    raw=unescape(re.sub(r'<[^>]+>','',raw))
    return ' '.join(raw.split()).strip('; ')

def lookup(source,path,kind,max_words=80):
    tokens=words(source)
    if not tokens:return []
    tokens=tokens[:max_words]
    exact={normalized(w) for w in tokens}
    relaxed={normalized(w,True) for w in tokens} if kind in {'latin','ancient greek','old english','gothic','middle english','old norse','sanskrit','pali','hebrew','aramaic','classical syriac'} else set()
    entries=defaultdict(list); folded=defaultdict(list)
    with Path(path).open(encoding='utf8') as file:
        for line in file:
            key,sep,raw=line.rstrip('\n').partition('\t')
            if not sep:continue
            variants=key.split('|')
            if not variants or len(variants)>100000:continue
            matches={normalized(x) for x in variants}&exact
            fallback=({normalized(x,True) for x in variants}&relaxed)-matches if relaxed else set()
            if not matches and not fallback:continue
            definition=gloss(raw)
            if not definition:continue
            # Prefer meaningful entries to stand-alone romanization cross-references.
            # The original lemma is retained with each alternative.
            item=(variants[0][:100],definition[:220])
            for match in matches:
                if item not in entries[match] and len(entries[match])<12:entries[match].append(item)
            for match in fallback:
                if item not in folded[match] and len(folded[match])<12:folded[match].append(item)
    rows=[]
    for token in tokens:
        found=entries[normalized(token)]
        mode='exact form/alias'
        if not found and relaxed:
            found=folded[normalized(token,True)];mode='accent-folded, ambiguous'
        found=sorted(found,key=lambda x:(x[1].startswith('romanization'),len(x[1])))
        # Candidate senses may be ambiguous, rather than the actual context.
        rows.append({'form':token,'match':mode if found else 'no entry found',
                     'candidates':[{'lemma_or_headword':h,'meaning_options':g} for h,g in found[:3]]})
    return rows

def evidence(question,records,root=ROOT,*,download=True):
    kind=language(question)
    if not kind or kind not in PACKS:return []
    path=acquire(kind,root) if download else Path(root)/(kind.replace(' ','-')+'.tsv')
    if not valid(path,kind):return []
    return [{'filename':r['name'],'language':PACKS[kind]['language'],'credit':MANIFEST['license']+'; '+MANIFEST['source'],
             'dictionary_only':True,'terms':lookup(r['content'],path,kind)}
            for r in records if r.get('content')]
