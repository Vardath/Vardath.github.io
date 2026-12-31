"""Local GiellaLT dictionaries: immutable source archives, attributable explicit entries."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import hashlib,json,os,re,shutil,sqlite3,tarfile,tempfile,time,urllib.request,urllib.error,zlib
import xml.etree.ElementTree as ET
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,linked,key,words
from .translation_reference_freedict import _code
from .translation_reference_apertium import _lang

MANIFEST=Path(__file__).with_name('translation_reference_giella_manifest.json')
SCHEMA=1
XML_LANG='{http://www.w3.org/XML/1998/namespace}lang'
@lru_cache(maxsize=1)
def sources():
    result={}
    for p in sorted(MANIFEST.parent.glob('translation_reference_giella_manifest*.json')):
        for row in json.loads(p.read_text('utf8')):
            name=row['name']
            if name in result or not re.fullmatch(r'dict-[a-z]{3}-[a-z]{3}(?:-x-[a-z]+)?',name) or not re.fullmatch(r'[0-9a-f]{40}',row['revision']) or not re.fullmatch(r'[0-9a-f]{64}',row['sha256']) or row['bytes']<1:raise ValueError('Invalid GiellaLT source identity')
            if row['license'] not in ('CC BY 3.0','CC BY 4.0') or not row['files'] or 'LICENSE' not in row['notices']:raise ValueError('Missing GiellaLT source licence')
            for path,spec in row['files'].items():
                if not re.fullmatch(r'(?:(?:src|inc|conv|export)/)?[^/\\\\]+\.xml',path) or not re.fullmatch(r'[0-9a-f]{64}',spec['sha256']) or spec['entries']<1:raise ValueError('Invalid GiellaLT XML manifest')
            result[name]=row
    return result

def _paths(root,name):
    base=Path(root)/'giella'/name;return base/'source.tar.gz',base/'reference.sqlite'
def _identity(spec):return json.dumps({'schema':SCHEMA,'source':spec},sort_keys=True)
def _url(spec):return f"https://codeload.github.com/giellalt/{spec['name']}/tar.gz/{spec['revision']}"
def acquire(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];target,_=_paths(root,name);base=_safe_root(_safe_root(_safe_root(root)/'giella')/name)
    if _verified(target,spec):return target
    if target.exists() or linked(target):raise ValueError('Different GiellaLT archive')
    if shutil.disk_usage(base).free<reserve_bytes+spec['bytes']:raise OSError('GiellaLT storage reserve')
    part=None
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            part=Path(f.name);n=0;url=_url(spec)
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={'User-Agent':'Cobble language reference'}),timeout=120) as r:
                if r.geturl()!=url:raise ValueError('Unexpected GiellaLT URL')
                for b in iter(lambda:r.read(1024*1024),b''):
                    n+=len(b)
                    if n>spec['bytes']:raise ValueError('Oversize GiellaLT archive')
                    f.write(b)
        if not _verified(part,spec):raise ValueError('GiellaLT digest mismatch')
        os.replace(part,target);part=None;return target
    finally:
        if part:part.unlink(missing_ok=True)

def _open(name,root):
    _,p=_paths(root,name);db=None
    if not p.is_file() or linked(p) or linked(p.parent):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
        if dict(db.execute('SELECT k,v FROM metadata'))=={'identity':_identity(sources()[name]),'complete':'1'}:return db
    except (sqlite3.Error,ValueError,OSError):pass
    if db:db.close()
    return None

def _tag(e):return e.tag.rsplit('}',1)[-1]
def _text(e):return ' '.join(''.join(e.itertext()).split())
def _lc(x):return _lang(_code(x)) if x else ''
def _entries(raw,spec):
    if b'<!ENTITY' in raw:raise ValueError('XML entity declarations refused')
    doc=ET.fromstring(raw);a,b=spec['name'].split('-')[1:3]
    declared=_lc(doc.get(XML_LANG))
    variant='-x-' in spec['name']
    for e in doc.iter():
        if _tag(e)!='e':continue
        heads=[_text(x) for x in e.iter() if _tag(x)=='l' and _text(x)]
        forms=[_text(x) for x in e.iter() if _tag(x)=='wordform' and _text(x)]
        pos=[x.get('pos') for x in e.iter() if _tag(x)=='l' and x.get('pos')]
        senses=[]
        for group in e.iter():
            if _tag(group)!='tg':continue
            target=_lc(group.get(XML_LANG) or group.get('lang')) or (b if b!='mul' else '')
            if not re.fullmatch(r'[a-z]{3}',target) or (b!='mul' and target!=b):continue
            for t in group.iter():
                if _tag(t)=='t' and _text(t):senses.append({'target':target,'text':_text(t),'attributes':dict(t.attrib)})
        eligible=(not variant or bool(spec.get('author_dictionary'))) and not (declared and declared!=a)
        summary={'headwords':heads,'forms':forms,'pos':pos,'senses':senses,'entry_attributes':dict(e.attrib),'source_declared_language':declared,'source_variant':spec['name'] if variant else ''}
        yield e,summary,eligible

def build(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];src,dest=_paths(root,name)
    if not _verified(src,spec):raise ValueError('GiellaLT source unavailable')
    if dest.exists() or linked(dest):return verify(name,root)
    if shutil.disk_usage(dest.parent).free<reserve_bytes:raise OSError('GiellaLT index storage reserve')
    # Each concurrent/interrupted build owns its own temporary filename.
    with tempfile.NamedTemporaryFile(prefix='giella-index-',suffix='.sqlite.part',dir=dest.parent,delete=False) as f:
        stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT); CREATE TABLE entry(id INTEGER PRIMARY KEY,file TEXT,xml BLOB,summary TEXT); CREATE TABLE form(norm TEXT,target TEXT,id INTEGER,PRIMARY KEY(norm,target,id)) WITHOUT ROWID;")
            db.execute('INSERT INTO metadata VALUES (?,?)',('identity',_identity(spec)))
            n=0
            with tarfile.open(src,'r:gz') as archive:
                members={m.name.split('/',1)[-1]:m for m in archive.getmembers() if m.isfile()}
                for p,meta in spec['notices'].items():
                    data=archive.extractfile(members[p]).read()
                    if len(data)!=meta['bytes'] or hashlib.sha256(data).hexdigest()!=meta['sha256']:raise ValueError('GiellaLT licence mismatch')
                for p,meta in spec['files'].items():
                    data=archive.extractfile(members[p]).read()
                    if len(data)!=meta['bytes'] or hashlib.sha256(data).hexdigest()!=meta['sha256']:raise ValueError('GiellaLT dictionary mismatch')
                    count=0
                    for e,v,eligible in _entries(data,spec):
                        count+=1;n+=1
                        cur=db.execute('INSERT INTO entry(file,xml,summary) VALUES (?,?,?)',(p,zlib.compress(ET.tostring(e,encoding='utf8')),json.dumps(v,ensure_ascii=False,separators=(',',':'))))
                        if eligible:
                            keys={(key(f),s['target'],cur.lastrowid) for f in v['headwords']+v['forms'] if 0<len(f)<=240 for s in v['senses']}
                            db.executemany('INSERT OR IGNORE INTO form VALUES (?,?,?)',keys)
                        if n%5000==0 and shutil.disk_usage(dest.parent).free<reserve_bytes:raise OSError('GiellaLT index storage reserve')
                    if count!=meta['entries']:raise ValueError('Incomplete GiellaLT dictionary index')
            db.execute('INSERT INTO metadata VALUES (?,?)',('complete','1'))
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('GiellaLT index corrupted')
        if dest.exists() or linked(dest):raise ValueError('GiellaLT destination collision')
        os.replace(stage,dest);return verify(name,root)
    finally:stage.unlink(missing_ok=True)

def verify(name,root=ROOT):
    spec=sources()[name];src,_=_paths(root,name);db=_open(name,root)
    if not _verified(src,spec) or db is None:raise ValueError('GiellaLT incomplete')
    with closing(db):
        n=db.execute('SELECT COUNT(*) FROM entry').fetchone()[0]
        if n!=sum(v['entries'] for v in spec['files'].values()) or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('GiellaLT index integrity')
        return {'entries':n,'form_links':db.execute('SELECT COUNT(*) FROM form').fetchone()[0]}
def verify_all(root=ROOT):return {name:verify(name,root) for name in sources()}
def install_all(root=ROOT,reserve_bytes=1024**3,progress=None):
    result={}
    for name in sources():
        for attempt in range(5):
            try:acquire(name,root,reserve_bytes);break
            except urllib.error.HTTPError as exc:
                if exc.code not in (408,429,500,502,503,504) or attempt==4:raise
            except (urllib.error.URLError,TimeoutError,ConnectionResetError):
                if attempt==4:raise
            time.sleep(2**attempt)
        result[name]=build(name,root,reserve_bytes)
        if progress:progress(name,result[name]['entries'])
    return result
def ready(root=ROOT):
    for name in sources():
        src,_=_paths(root,name);db=_open(name,root)
        if db:db.close()
        if not src.is_file() or linked(src) or db is None:return False
    return bool(sources())
def coverage(root=ROOT):
    result=[]
    for name,spec in sources().items():
        db=_open(name,root)
        if db:db.close()
        result.append({'name':name,'entries':sum(v['entries'] for v in spec['files'].values()),'installed':db is not None,'license':spec['license']})
    return result

def lookup_many(source,target,forms,root=ROOT,limit=4):
    a,b=_lc(source),_lc(target);out={}
    for name,spec in sources().items():
        if ('-x-' in name and not spec.get('author_dictionary')) or name.split('-')[1]!=a or name.split('-')[2] not in (b,'mul'):continue
        db=_open(name,root)
        if db is None:continue
        with closing(db):
            for f in list(dict.fromkeys(forms))[:60]:
                if not isinstance(f,str) or not 0<len(f)<=240:continue
                candidates=[]
                for body, in db.execute('SELECT e.summary FROM form f JOIN entry e ON e.id=f.id WHERE f.norm=? AND f.target=? LIMIT ?',(key(f),b,max(1,min(limit,10)))):
                    v=json.loads(body);candidates.extend(x['text'] for x in v['senses'] if x['target']==b)
                if candidates:out.setdefault(f,[]).append({'candidates':list(dict.fromkeys(candidates)),'source':_url(spec),'revision':spec['revision'],'license':spec['license'],**({'source_author':spec['author_dictionary']} if spec.get('author_dictionary') else {})})
    return out
def english_lookup(source,form,root=ROOT,limit=8):
    """Expose explicit English glosses to ordinary dictionary queries."""
    if not isinstance(form,str) or not 0<len(form)<=240 or limit<=0:return []
    rows=lookup_many(source,'en',[form],root,limit).get(form,[])
    return [{'head':form,'data':{'senses':[{'glosses':v['candidates']}]},
             'definition_language':'en','source':v['source'],'revision':v['revision'],'license':v['license']}
            for v in rows][:limit]

def translation_hint(source,target,text,root=ROOT,max_chars=550):
    if not source or not target or max_chars<150:return ''
    rows=lookup_many(source,target,sorted(set(words(text)[:40]),key=lambda term:(-len(term),term)),root)
    data={k:[{'glosses':v['candidates'][:4],**({'author':v['source_author']} if v.get('source_author') else {})} for v in vals[:2]] for k,vals in rows.items()}
    prefix=' Local GiellaLT source-specific possible glosses (not sentence translations): '
    while data:
        s=prefix+json.dumps(data,ensure_ascii=False,separators=(',',':'))+'. '
        if len(s)<=max_chars:return s
        data.pop(next(reversed(data)))
    return ''
