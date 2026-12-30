"""Pinned Apertium rule/dictionary source packs, separate GPL data; no source code execution."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import hashlib,json,os,re,shutil,sqlite3,tarfile,tempfile,time,urllib.request,urllib.error,zlib
import xml.etree.ElementTree as ET
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,linked,key,words
from .translation_reference_freedict import _code

MANIFEST=Path(__file__).with_name('translation_reference_apertium_manifest.json')
SCHEMA=1
# Older published packages use two-letter codes in dictionary filenames.
ALIASES={'af':'afr','nl':'nld','ar':'ara','mt':'mlt','an':'arg','ca':'cat','es':'spa','be':'bel','ru':'rus','br':'bre','fr':'fra','bg':'bul','mk':'mkd','en':'eng','eo':'epo','it':'ita','oc':'oci','pt':'por','ro':'ron','sc':'srd','tr':'tur','cy':'cym','da':'dan','nn':'nno','nb':'nob','no':'nor','sv':'swe','eu':'eus','gl':'glg','sh':'hbs','is':'isl','sl':'slv','hi':'hin','ur':'urd','id':'ind','ms':'zlm','kk':'kaz','tt':'tat','se':'sme','pl':'pol','uk':'ukr'}
@lru_cache(maxsize=1)
def sources():
    out={}
    for path in sorted(MANIFEST.parent.glob('translation_reference_apertium_manifest*.json')):
        for row in json.loads(path.read_text('utf8')):
            name=row['name']
            if not re.fullmatch(r'apertium-[a-z]{2,3}(?:-[a-z]{2,3})?',name) or name in out or not re.fullmatch(r'[a-f0-9]{40}',row['revision']) or not re.fullmatch(r'[a-f0-9]{64}',row['sha256']) or row['bytes']<1:raise ValueError('Invalid Apertium source identity')
            if row['license'] not in ('GPL-2.0 source notice','GPL-3.0 source notice') or not row['notices']:raise ValueError('Unverified Apertium licence')
            for filename,spec in row['dictionaries'].items():
                if not re.fullmatch(r'[A-Za-z0-9._-]+\.(?:dix|dix\.xml|metadix)',filename) or not re.fullmatch(r'[0-9a-f]{64}',spec['sha256']) or spec['entries']<0:raise ValueError('Invalid Apertium dictionary identity')
            out[name]=row
    return out

def _paths(root,name):
    p=Path(root)/'apertium'/name
    return p/'source.tar.gz',p/'reference.sqlite'
def _identity(spec):return json.dumps({'schema':SCHEMA,'source':spec},sort_keys=True)
def _url(spec):return f"https://codeload.github.com/apertium/{spec['name']}/tar.gz/{spec['revision']}"
def acquire(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];target,_=_paths(root,name);base=_safe_root(_safe_root(_safe_root(root)/'apertium')/name)
    if _verified(target,spec):return target
    if target.exists() or linked(target):raise ValueError('Different Apertium source archive')
    if shutil.disk_usage(base).free<reserve_bytes+spec['bytes']:raise OSError('Apertium storage reserve')
    part=None
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            part=Path(f.name);n=0;url=_url(spec)
            req=urllib.request.Request(url,headers={'User-Agent':'Cobble offline reference'})
            with urllib.request.build_opener(_NoRedirect()).open(req,timeout=120) as response:
                if response.geturl()!=url:raise ValueError('Unexpected Apertium source')
                for b in iter(lambda:response.read(1024*1024),b''):
                    n+=len(b)
                    if n>spec['bytes']:raise ValueError('Oversize Apertium archive')
                    f.write(b)
        if not _verified(part,spec):raise ValueError('Apertium source digest mismatch')
        os.replace(part,target);part=None;return target
    finally:
        if part:part.unlink(missing_ok=True)

def _open(name,root):
    _,p=_paths(root,name)
    if linked(p) or linked(p.parent) or not p.is_file():return None
    db=None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
        if dict(db.execute('SELECT k,v FROM metadata'))=={'identity':_identity(sources()[name]),'complete':'1'}:return db
    except (ValueError,OSError,sqlite3.Error):pass
    if db:db.close()
    return None

def _lang(code):return ALIASES.get(code,code)
def _file_pair(filename,spec):
    # Only actual main lexical pair dictionaries. Post-generation, polysemy,
    # transliteration and test dictionaries are retained but not offered as
    # plain direct bilingual glosses. Variant-specific entries retain labels.
    p=re.fullmatch(r'apertium-[a-z]{2,3}(?:-[a-z]{2,3})?\.([a-z]{2,3})-([a-z]{2,3})\.(?:dix|dix\.xml|metadix)',filename)
    if not p:return None
    a,b=map(_lang,p.groups())
    if [a,b] in spec['pairs'] or [b,a] in spec['pairs']:return (a,b)
    # Generic Norwegian is not asserted equal to a specific written standard.
    return None

def _file_language(filename,spec):
    p=re.fullmatch(r'apertium-[a-z]{2,3}(?:-[a-z]{2,3})?\.([a-z]{2,3})\.(?:dix|dix\.xml|metadix|lexc)',filename)
    if not p:return None
    code=_lang(p.group(1))
    return code if any(code in pair for pair in spec['pairs']) else None

def _lexc_rows(data):
    # Extract only simple explicit headword/lexical-side spellings. General
    # finite-state rules and complex morphophonology remain in the source.
    group=''
    for line in data.decode('utf-8',errors='strict').splitlines():
        line=line.strip()
        if line.startswith('LEXICON '):group=line[8:].strip().split()[0] if line[8:].strip() else '';continue
        if not group or not line or line.startswith('!'):continue
        body=line.split('!',1)[0].strip()
        m=re.fullmatch(r'([^\s;]+)\s+([A-Za-z0-9_.-]+)\s*;.*',body)
        if not m:continue
        form=m.group(1).split(':',1)[0]
        if not form or form in ('0','#') or any(x in form for x in ('%','<','>','{','}','@','"')) or not any(c.isalpha() for c in form):continue
        yield form,group,m.group(2),line[:500]

def _lex(node):
    if node is None:return ''
    parts=[node.text or '']
    for c in node:
        if c.tag=='b':parts.append(' ')
        elif c.tag in ('j','a'):parts.append('+' if c.tag=='j' else '~')
        elif c.tag not in ('s','g'):parts.append(_lex(c))
        elif c.tag=='g':parts.append(_lex(c))
        parts.append(c.tail or '')
    return ' '.join(''.join(parts).split())
def _reading(node):
    return {'form':_lex(node),'tags':[x.get('n') for x in node.iter('s') if x.get('n')]} if node is not None else {'form':'','tags':[]}

def build(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];src,dest=_paths(root,name)
    if not _verified(src,spec):raise ValueError('Apertium source unavailable')
    if dest.exists():return verify(name,root)
    stage=dest.with_suffix('.part')
    if linked(stage) or linked(dest):raise ValueError('Conflicting Apertium index')
    if stage.exists():
        with closing(sqlite3.connect(stage.resolve().as_uri()+'?mode=ro',uri=True)) as probe:
            if dict(probe.execute('SELECT k,v FROM metadata')).get('identity')!=_identity(spec):raise ValueError('Different Apertium staging identity')
        stage.unlink()
    n=0
    try:
        with closing(sqlite3.connect(stage)) as db,db,tarfile.open(src,'r:gz') as tar:
            db.executescript('''CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE entry(id INTEGER PRIMARY KEY,file TEXT NOT NULL,xml BLOB NOT NULL,left_form TEXT,right_form TEXT,source_lang TEXT,target_lang TEXT,senses TEXT NOT NULL);
            CREATE TABLE lookup(lang TEXT NOT NULL,target TEXT NOT NULL,norm TEXT NOT NULL,id INTEGER NOT NULL,direction TEXT NOT NULL,PRIMARY KEY(lang,target,norm,id,direction)) WITHOUT ROWID;
            CREATE TABLE notice(name TEXT PRIMARY KEY,data BLOB NOT NULL);
            CREATE TABLE grammar(name TEXT PRIMARY KEY,bytes INTEGER NOT NULL);
            CREATE TABLE mono(lang TEXT NOT NULL,norm TEXT NOT NULL,id INTEGER NOT NULL,PRIMARY KEY(lang,norm,id)) WITHOUT ROWID;
            CREATE TABLE lexc(lang TEXT NOT NULL,norm TEXT NOT NULL,file TEXT NOT NULL,lexicon TEXT NOT NULL,continuation TEXT NOT NULL,source_line TEXT NOT NULL,PRIMARY KEY(lang,norm,file,source_line)) WITHOUT ROWID;''')
            db.execute('INSERT INTO metadata VALUES(?,?)',('identity',_identity(spec)))
            head=name+'-'+spec['revision']+'/'
            for filename,notice in spec['notices'].items():
                m=tar.getmember(head+filename);data=tar.extractfile(m).read()
                if len(data)!=notice['bytes'] or hashlib.sha256(data).hexdigest()!=notice['sha256']:raise ValueError('Apertium licence identity')
                db.execute('INSERT INTO notice VALUES(?,?)',(filename,data))
            for filename,sz in spec['grammar_files'].items():
                m=tar.getmember(head+filename)
                if m.size!=sz or not m.isfile():raise ValueError('Apertium grammar source identity')
                db.execute('INSERT INTO grammar VALUES(?,?)',(filename,sz))
                code=_file_language(filename,spec)
                if code and filename.endswith('.lexc'):
                    raw=tar.extractfile(m).read()
                    db.executemany('INSERT OR IGNORE INTO lexc VALUES(?,?,?,?,?,?)',((code,key(form),filename,group,cont,line) for form,group,cont,line in _lexc_rows(raw)))
            for filename,item in spec['dictionaries'].items():
                m=tar.getmember(head+filename);raw=tar.extractfile(m).read()
                if len(raw)!=item['bytes'] or hashlib.sha256(raw).hexdigest()!=item['sha256'] or b'<!ENTITY' in raw:raise ValueError('Apertium dictionary identity')
                xml=ET.fromstring(raw);entries=xml.findall('./section/e')
                if len(entries)!=item['entries']:raise ValueError('Apertium dictionary entry count mismatch')
                pair=_file_pair(filename,spec);a,b=pair or ('','');mono=_file_language(filename,spec)
                for e in entries:
                    n+=1;l=_reading(e.find('p/l'));r=_reading(e.find('p/r'));ident=_reading(e.find('i'))
                    attrs=dict(e.attrib); rawentry=ET.tostring(e,encoding='utf8')
                    data={'left':l,'right':r,'lemma':e.get('lm') or ident['form'],'identity':ident,'attributes':attrs,'paradigm':e.find('par').get('n') if e.find('par') is not None else None}
                    db.execute('INSERT INTO entry VALUES(?,?,?,?,?,?,?,?)',(n,filename,zlib.compress(rawentry),l['form'],r['form'],a,b,json.dumps(data,ensure_ascii=False)))
                    if mono and data['lemma']:
                        db.execute('INSERT OR IGNORE INTO mono VALUES(?,?,?)',(mono,key(data['lemma']),n))
                    # LR/RL directions are explicit; variant/alternative-only
                    # entries are indexed as evidence but not selected automatically.
                    if a and b and l['form'] and r['form'] and not any(x in attrs for x in ('alt','vl','vr','v','slr','srl')):
                        direction=attrs.get('r','')
                        if direction in ('','LR'):db.execute('INSERT OR IGNORE INTO lookup VALUES(?,?,?,?,?)',(a,b,key(l['form']),n,'LR'))
                        if direction in ('','RL'):db.execute('INSERT OR IGNORE INTO lookup VALUES(?,?,?,?,?)',(b,a,key(r['form']),n,'RL'))
                    if n%10000==0:
                        db.commit()
                        if shutil.disk_usage(dest.parent).free<reserve_bytes:raise OSError('Apertium index storage reserve')
            if n!=sum(x['entries'] for x in spec['dictionaries'].values()):raise ValueError('Incomplete Apertium dictionary index')
            db.execute('INSERT INTO metadata VALUES(?,?)',('complete','1'));db.commit()
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Apertium index integrity')
        os.replace(stage,dest);return verify(name,root)
    finally:stage.unlink(missing_ok=True)

def verify(name,root=ROOT):
    spec=sources()[name];src,_=_paths(root,name);db=_open(name,root)
    if not _verified(src,spec) or db is None:raise ValueError('Apertium source or index incomplete')
    with closing(db):
        entries=db.execute('SELECT COUNT(*) FROM entry').fetchone()[0]
        if entries!=sum(x['entries'] for x in spec['dictionaries'].values()) or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Apertium index count/integrity')
        return {'entries':entries,'indexed_directions':db.execute('SELECT COUNT(*) FROM lookup').fetchone()[0],'grammar_files':db.execute('SELECT COUNT(*) FROM grammar').fetchone()[0],'lemma_links':db.execute('SELECT COUNT(*) FROM mono').fetchone()[0],'lexc_links':db.execute('SELECT COUNT(*) FROM lexc').fetchone()[0]}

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
        src,_=_paths(root,name)
        if not src.is_file() or linked(src):return False
        db=_open(name,root)
        if db is None:return False
        db.close()
    return bool(sources())

def coverage(root=ROOT):
    out=[]
    for name,spec in sources().items():
        db=_open(name,root);item={'name':name,'pairs':spec['pairs'],'entries':sum(x['entries'] for x in spec['dictionaries'].values()),'grammar_files':len(spec['grammar_files']),'installed':db is not None,'license':spec['license']}
        if db:db.close()
        out.append(item)
    return out

def lexical_lookup(code,form,root=ROOT,limit=6):
    code=_lang(_code(code));rows=[]
    if not isinstance(form,str) or not 0<len(form)<=240:return rows
    for name,spec in sources().items():
        if spec['name']!='apertium-'+code:continue
        db=_open(name,root)
        if db is None:continue
        with closing(db):
            for file,data in db.execute('SELECT e.file,e.senses FROM mono m JOIN entry e ON m.id=e.id WHERE m.lang=? AND m.norm=? LIMIT ?',(code,key(form),limit)):
                v=json.loads(data);rows.append({'head':form,'data':{'grammar':[{'dictionary':file,'paradigm':v['paradigm'],'attributes':v['attributes'],'lexical_tags':v['right']['tags'] or v['identity']['tags']}],'forms':[{'form':v['lemma']}]},'source':_url(spec),'revision':spec['revision'],'license':spec['license']})
            for file,group,cont,line in db.execute('SELECT file,lexicon,continuation,source_line FROM lexc WHERE lang=? AND norm=? LIMIT ?',(code,key(form),limit)):
                rows.append({'head':form,'data':{'grammar':[{'dictionary':file,'lexicon':group,'continuation':cont,'source_line':line}],'forms':[{'form':form}]},'source':_url(spec),'revision':spec['revision'],'license':spec['license']})
    return rows[:limit]

def lookup_many(source,target,forms,root=ROOT,limit=4):
    a,b=_lang(_code(source)),_lang(_code(target));out={}
    if a==b:return out
    for name,spec in sources().items():
        if [a,b] not in spec['pairs'] and [b,a] not in spec['pairs']:continue
        db=_open(name,root)
        if db is None:continue
        with closing(db):
            for f in list(dict.fromkeys(forms))[:60]:
                if not isinstance(f,str) or not 0<len(f)<=240:continue
                rows=[]
                for data,direction in db.execute('SELECT e.senses,l.direction FROM lookup l JOIN entry e ON l.id=e.id WHERE l.lang=? AND l.target=? AND l.norm=? LIMIT ?',(a,b,key(f),max(1,min(12,limit)))):
                    v=json.loads(data); s=v['right'] if direction=='LR' else v['left']; rows.append(s)
                if rows:out.setdefault(f,[]).append({'candidates':rows,'revision':spec['revision'],'source':_url(spec),'license':spec['license']})
    return out

def translation_hint(source,target,text,root=ROOT,max_chars=650):
    if not source or not target or max_chars<150:return ''
    tokens=sorted(words(text)[:40],key=len,reverse=True); phrases=[]
    for chunk in re.split(r"[^\w\s'’]+",text[:1500]):
        seq=chunk.split()[:24];phrases.extend(' '.join(seq[i:i+n]) for n in (4,3,2) for i in range(max(0,len(seq)-n+1)))
    phrases=sorted(set(phrases),key=lambda p:(-len(p.split()),p))[:20]
    rows=lookup_many(source,target,phrases+tokens,root)
    if not rows:return ''
    data={k:[v['candidates'][:3] for v in vals[:2]] for k,vals in rows.items()}
    prefix=' Local Apertium direct dictionary candidates (context-dependent, not a sentence translation): '
    while data:
        out=prefix+json.dumps(data,ensure_ascii=False,separators=(',',':'))+'. '
        if len(out)<=max_chars:return out
        data.pop(next(reversed(data)))
    return ''


def grammar_hint(code,text,root=ROOT,max_chars=500):
    if not code or max_chars<100:return ''
    rows={}
    for word in list(dict.fromkeys(sorted(words(text)[:32],key=len,reverse=True))):
        result=lexical_lookup(code,word,root,3)
        if result:rows[word]=[r['data']['grammar'] for r in result]
        if len(rows)>=6:break
    prefix=' Local Apertium morphological dictionary evidence (quoted lexical/paradigm labels; not parsed sentence grammar): '
    while rows:
        value=prefix+json.dumps(rows,ensure_ascii=False,separators=(',',':'))+'. '
        if len(value)<=max_chars:return value
        rows.pop(next(reversed(rows)))
    return ''
