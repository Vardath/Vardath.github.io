"""GlotLID v4 language identification; never translation or verification.

The model is a pinned data-only local classifier. Scores are heuristic
routing evidence, not calibrated confidence. Preserve ambiguity and check
substantial sentences for different languages before choosing a route.
"""
from __future__ import annotations
from functools import lru_cache
from importlib.metadata import version,PackageNotFoundError
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler
import hashlib,json,math,re,shutil,tempfile
from deepthort_local.source_security import linked

ROOT=Path(__file__).resolve().parent.parent
REPO='cis-lmu/glotlid'
REVISION='239893c93463dda1119e118891efe60ccf0062bf'
PACK='language-identifier-v4'
FILES={
 'model_v4.bin':(781300773,'8885cf6216d3da75aa684fd9f829737f54dc6f26ad865fd1eca85cdbc1358e3c'),
 'LICENSE':(13050,'0f817bb60691dd6b649d9602a9fe2134a99c43cc20815a3b73c66d8f76f99ccd'),
 'README.md':(19542,'1961d59ba3b7dfa124990e45ef3445e91c7a9f0ff65aea05254c73c5dbf20c57'),
}
TOTAL_BYTES=sum(v[0] for v in FILES.values())
VERSION='0.9.2'
CODES=json.loads(Path(__file__).with_name('translation_lid_codes.json').read_text('utf8'))

def root_default():return ROOT/'models'/'translation-specialists'

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    return h.hexdigest()

def runtime_ready():
    try:return (version('fasttext-wheel')==VERSION and version('py3langid')=='0.4.0'
                and int(version('numpy').split('.',1)[0])>=2)
    except (PackageNotFoundError,ValueError):return False

def verify(base,*,full=True):
    base=Path(base);p=base/PACK
    if linked(base) or linked(p) or not p.is_dir() or p.resolve().parent!=base.resolve():raise ValueError('Missing language identifier')
    if set(x.name for x in p.iterdir())!=set(FILES):raise ValueError('Unexpected language identifier file set')
    for name,(size,h) in FILES.items():
        f=p/name
        if linked(f) or not f.is_file() or f.stat().st_size!=size or (full and digest(f)!=h):raise ValueError('Language identifier file differs: '+name)
    return p

def _allowed(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.username or u.password or u.port not in (None,443):return False
    if u.hostname=='huggingface.co':
        return any(u.path in ('/'+REPO+'/resolve/'+REVISION+'/'+n,'/api/resolve-cache/models/'+REPO+'/'+REVISION+'/'+n) for n in FILES)
    # Hugging Face serves large pinned model data through its own content
    # store. Never accept another host; bytes must match the fixed digest.
    if u.hostname in ('us.aws.cdn.hf.co','cas-bridge.xethub.hf.co','cdn-lfs.huggingface.co'):
        return u.path=='/xet-bridge-us/6531bff2a1162a3f8795eaeb/7487a5f2f8e65498f66295a16189436d6f5c6ad8878f0429f632cafc31140132'
    return False

class PublisherOnly(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not _allowed(newurl):raise ValueError('Unapproved language-identifier redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def acquire(base,*,reserve_bytes):
    base=Path(base);base.mkdir(parents=True,exist_ok=True)
    if linked(base) or linked(base.parent):raise ValueError('Unsafe language identifier location')
    dest=base/PACK
    if dest.exists() or dest.is_symlink():return verify(base)
    if shutil.disk_usage(base).free<reserve_bytes+TOTAL_BYTES:raise ValueError('Insufficient language identifier storage')
    with tempfile.TemporaryDirectory(prefix='.language-identifier-',dir=base) as tmp:
        staged=Path(tmp)/PACK;staged.mkdir()
        opener=build_opener(PublisherOnly())
        for name,(size,h) in FILES.items():
            url='https://huggingface.co/'+REPO+'/resolve/'+REVISION+'/'+name
            receipt=hashlib.sha256();total=0
            with opener.open(Request(url,headers={'User-Agent':'Cobble local language identifier'}),timeout=120) as r,(staged/name).open('xb') as f:
                if not _allowed(r.geturl()):raise ValueError('Unapproved language identifier destination')
                for block in iter(lambda:r.read(8*1024*1024),b''):
                    total+=len(block)
                    if total>size:raise ValueError('Language identifier source exceeds reviewed size')
                    receipt.update(block);f.write(block)
            if total!=size or receipt.hexdigest()!=h:raise ValueError('Language identifier source mismatch: '+name)
        verify(Path(tmp))
        if dest.exists() or dest.is_symlink():raise ValueError('Language identifier appeared during acquisition')
        staged.rename(dest)
    return verify(base)

def canonical(code):
    # ISO 639-3 (with explicitly supported common generic model aliases).
    return CODES.get(code,code)

@lru_cache(maxsize=1)
def _load(base,stamp):
    p=verify(base)
    if not runtime_ready():raise ValueError('Pinned language identifier runtime missing')
    import fasttext
    return fasttext.load_model(str(p/'model_v4.bin'))

def _model(base):
    p=verify(base,full=False);f=p/'model_v4.bin';s=f.stat()
    return _load(str(Path(base)),(s.st_mtime_ns,s.st_size,s.st_ino))

def rank(text,base=None):
    """None means unavailable; an empty tuple means no usable evidence."""
    base=root_default() if base is None else Path(base)
    if not (base/PACK).exists():return None
    model=_model(base)
    if not isinstance(text,str) or not 1<=len(text)<=420 or sum(c.isalpha() for c in text)<20:return ()
    # Use raw binding rather than wrapper's incompatible numpy copy=False
    # conversion. FastText accepts a line ending; collapse only whitespace.
    rows=model.f.predict(' '.join(text.split())+'\n',8,0.0,'strict')
    merged={}
    for score,label in rows:
        m=re.fullmatch(r'__label__([a-z]{3})_[A-Za-z]{4}',label)
        if not m or not math.isfinite(score):continue
        code=canonical(m.group(1))
        merged[code]=merged.get(code,0.0)+float(score)
    return tuple(sorted(merged.items(),key=lambda row:-row[1]))

def classify(rows,legacy=None):
    if not rows:return None
    code,score=rows[0]
    if code in ('zxx','und'):return None
    margin=score-(rows[1][1] if len(rows)>1 else 0.)
    if score>=.85 and margin>=.45:return code
    if code==legacy and score>=.82 and margin>=.35:return code
    return None

def assess(source,legacy):
    """Return (state, ISO route). Never treat absence as a contradiction."""
    try:
        rows=rank(source)
        if rows is None:return 'unavailable',None
        code=classify(rows,legacy(source))
        parts=set()
        for part in re.split(r'[.!?。！？।]+\s*|\n+',source):
            if sum(c.isalpha() for c in part)<20:continue
            alternative=classify(rank(part),legacy(part))
            if alternative:parts.add(alternative)
        if len(parts)>1 or (code and parts and code not in parts):return 'mixed',None
        if not code:return 'uncertain',None
        return 'identified',code
    except (OSError,ValueError,ImportError,RuntimeError,TypeError):
        # Installed-but-invalid model is not silently accepted as successful
        # language evidence. A normal approved install can repair it.
        return 'invalid',None

def verify_runtime(base):
    if not runtime_ready():raise ValueError('Pinned FastText wheel missing')
    model=_model(base)
    if len(model.get_labels())!=2581:raise ValueError('Language identifier labels differ')
    for code,s in (('ceb','Kanunay siyang maglakaw ngadto sa merkado sa buntag aron mopalit og isda.'),('tl','Naglalakad siya papunta sa palengke tuwing umaga upang bumili ng isda.'),('sw','Kesho asubuhi tutarudisha vitabu vitatu kwenye maktaba kabla ya darasa.')):
        if classify(rank(s,base))!=code:raise ValueError('Language identifier offline smoke failed: '+code)
    return True
