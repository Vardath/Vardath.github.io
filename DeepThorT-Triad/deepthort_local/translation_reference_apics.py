"""Pinned APiCS CLDF language varieties, structured features and attested examples."""
from contextlib import closing
from pathlib import Path
import csv,json,os,re,sqlite3,shutil,tempfile,urllib.request,unicodedata
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,linked,key

REVISION='0ee22eaa135186d8cc4936ed6bbbbeb0640f0c93'
URL=f'https://raw.githubusercontent.com/cldf-datasets/apics/{REVISION}/'
SOURCE='https://apics-online.info/'
LICENSE='CC BY 4.0'
ATTRIBUTION='Michaelis, Maurer, Haspelmath & Huber (eds.) 2013. Atlas of Pidgin and Creole Language Structures Online. Leipzig: Max Planck Institute for Evolutionary Anthropology. CLDF release v2013.1: https://doi.org/10.5281/zenodo.21359936'
FILES=json.loads(Path(__file__).with_name('translation_reference_apics_manifest.json').read_text('utf8'))
COUNTS=(104,336,1404,20624,18526,18525,76)
META=json.dumps(dict(revision=REVISION,files=FILES,license=LICENSE,attribution=ATTRIBUTION,schema=2),sort_keys=True)

def _example_key(value):return unicodedata.normalize('NFC',value).strip()

def _dir(root):return Path(root)/'apics'
def _path(root,rel):return _dir(root)/rel
def _rows(root,table):
    with _path(root,'cldf/'+table+'.csv').open(encoding='utf8',newline='') as f:yield from csv.DictReader(f)

def acquire(root=ROOT,reserve_bytes=0):
    base=_safe_root(_safe_root(root)/'apics');op=urllib.request.build_opener(_NoRedirect())
    for rel,pin in FILES.items():
        p=base/rel;_safe_root(p.parent)
        if _verified(p,pin):continue
        if p.exists() or linked(p):raise ValueError('APiCS invalid source collision')
        if shutil.disk_usage(base).free<reserve_bytes+pin['bytes']:raise ValueError('APiCS disk reserve')
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                stage=Path(f.name);n=0
                with op.open(urllib.request.Request(URL+rel,headers={'User-Agent':'Cobble offline linguistic reference'}),timeout=120) as r:
                    for b in iter(lambda:r.read(1024*1024),b''):
                        n+=len(b)
                        if n>pin['bytes']:raise ValueError('APiCS source size')
                        f.write(b)
            if not _verified(stage,pin) or p.exists() or linked(p):raise ValueError('APiCS source verification')
            os.replace(stage,p)
        finally:
            if stage is not None:stage.unlink(missing_ok=True)
    return base

def _open(root=ROOT):
    p=_dir(root)/'reference-v2.sqlite';db=None
    if not p.is_file() or linked(p) or linked(p.parent):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
        db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('SELECT v FROM meta').fetchone()[0]==META:return db
    except (OSError,sqlite3.Error,TypeError):pass
    if db is not None:db.close()
    return None

def _counts(db):
    return tuple(db.execute(q).fetchone()[0] for q in (
        'SELECT count(*) FROM language','SELECT count(*) FROM parameter','SELECT count(*) FROM code',
        'SELECT count(*) FROM observation','SELECT count(*) FROM example',
        "SELECT count(*) FROM example WHERE primary_text<>'' AND translation<>''",
        'SELECT count(DISTINCT language) FROM example'))

def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return all(_path(root,n).is_file() and not linked(_path(root,n)) for n in FILES)

def verify(root=ROOT):
    if not all(_verified(_path(root,n),pin) for n,pin in FILES.items()):raise ValueError('APiCS source integrity')
    db=_open(root)
    if db is None:raise ValueError('APiCS index missing')
    with closing(db):
        counts=_counts(db)
        if counts!=COUNTS or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('APiCS index completeness or integrity')
        return dict(zip(('varieties','features','codes','observations','examples','paired_examples','example_languages'),counts))

def build(root=ROOT,reserve_bytes=0):
    base=_dir(root);target=base/'reference-v2.sqlite'
    if not all(_verified(_path(root,n),pin) for n,pin in FILES.items()):raise ValueError('APiCS source unavailable')
    if target.exists() or linked(target):return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+80*1024**2:raise ValueError('APiCS index reserve')
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("""
            CREATE TABLE meta(v TEXT NOT NULL);
            CREATE TABLE language(id TEXT PRIMARY KEY,name TEXT,norm TEXT,iso TEXT,glotto TEXT,parent TEXT,raw TEXT);
            CREATE INDEX language_norm ON language(norm);
            CREATE INDEX language_iso ON language(iso);
            CREATE INDEX language_glotto ON language(glotto);
            CREATE TABLE parameter(id TEXT PRIMARY KEY,name TEXT,raw TEXT);
            CREATE TABLE code(id TEXT PRIMARY KEY,parameter TEXT,name TEXT,raw TEXT);
            CREATE TABLE observation(id TEXT PRIMARY KEY,language TEXT,parameter TEXT,code TEXT,raw TEXT);
            CREATE INDEX observation_lang ON observation(language,parameter);
            CREATE TABLE example(id TEXT PRIMARY KEY,language TEXT,primary_text TEXT,translation TEXT,src_key TEXT,tr_key TEXT,raw TEXT);
            CREATE INDEX example_src ON example(language,src_key);
            CREATE INDEX example_tr ON example(language,tr_key);
            """)
            db.execute('INSERT INTO meta VALUES(?)',(META,))
            raw=lambda r:json.dumps(r,ensure_ascii=False)
            db.executemany('INSERT INTO language VALUES(?,?,?,?,?,?,?)',((r['ID'],r['Name'],key(r['Name']),r['ISO639P3code'],r['Glottocode'],r['Default_Lect_ID'],raw(r)) for r in _rows(root,'languages')))
            db.executemany('INSERT INTO parameter VALUES(?,?,?)',((r['ID'],r['Name'],raw(r)) for r in _rows(root,'parameters')))
            db.executemany('INSERT INTO code VALUES(?,?,?,?)',((r['ID'],r['Parameter_ID'],r['Name'],raw(r)) for r in _rows(root,'codes')))
            db.executemany('INSERT INTO observation VALUES(?,?,?,?,?)',((r['ID'],r['Language_ID'],r['Parameter_ID'],r['Code_ID'],raw(r)) for r in _rows(root,'values')))
            db.executemany('INSERT INTO example VALUES(?,?,?,?,?,?,?)',((r['ID'],r['Language_ID'],r['Primary_Text'],r['Translated_Text'],_example_key(r['Primary_Text']),_example_key(r['Translated_Text']),raw(r)) for r in _rows(root,'examples')))
            if _counts(db)!=COUNTS:raise ValueError('APiCS incomplete import')
        if target.exists() or linked(target):raise ValueError('APiCS index collision')
        os.replace(stage,target);return verify(root)
    finally:stage.unlink(missing_ok=True)

def install(root=ROOT,reserve_bytes=0):
    acquire(root,reserve_bytes);return build(root,reserve_bytes)

def _language(db,language):
    # Never merge multiple lects sharing an ISO code.
    from .translation_reference_tatoeba import CODES
    rows=db.execute('SELECT id,name FROM language WHERE norm=? OR glotto=? OR id=?',(key(language),language,language.removeprefix('apics:') if language.startswith('apics:') else '')).fetchall()
    if not rows:rows=db.execute("SELECT id,name FROM language WHERE iso=? AND iso<>''",(CODES.get(language,language),)).fetchall()
    return rows[0] if len(rows)==1 else None

def named_language(name,root=ROOT):
    """Exactly named, uniquely coded installed lect; blank ISO is not invented."""
    if not isinstance(name,str) or not name.strip():return None
    db=_open(root)
    if db is None:return None
    with closing(db):
        rows=db.execute("SELECT name,iso FROM language WHERE norm=? AND iso<>''",(key(name),)).fetchall()
    if len(rows)!=1 or not re.fullmatch(r'[a-z]{3}',rows[0][1]):return None
    return rows[0]

def lookup(language,feature='',root=ROOT,limit=12):
    db=_open(root)
    if db is None:return []
    with closing(db):
        lang=_language(db,language)
        if lang is None:return []
        ident,name=lang
        rows=db.execute('SELECT p.id,p.name,c.name,o.raw FROM observation o JOIN parameter p ON p.id=o.parameter JOIN code c ON c.id=o.code WHERE o.language=? AND (instr(lower(p.name),lower(?))>0 OR p.id=?) ORDER BY p.id LIMIT ?',(ident,feature,feature,max(1,min(limit,30))))
        return [dict(language=name,feature=f,value=v,comment=json.loads(r)['Comment'],citation=json.loads(r)['Source'],frequency=json.loads(r)['Frequency'],source=SOURCE+'parameters/'+i,revision=REVISION,license=LICENSE,attribution=ATTRIBUTION) for i,f,v,r in rows]

def exact_examples(language,text,root=ROOT,reverse=False,limit=8):
    """Exact examples, not inferred translations; English meta language is implicit in this source edition."""
    if not isinstance(text,str) or not text.strip():return []
    db=_open(root)
    if db is None:return []
    with closing(db):
        lang=_language(db,language)
        if lang is None:return []
        ident,name=lang
        field='tr_key' if reverse else 'src_key'
        rows=db.execute(f"SELECT id,primary_text,translation,raw FROM example WHERE language=? AND {field}=? AND primary_text<>'' AND translation<>'' ORDER BY id LIMIT ?",(ident,_example_key(text),max(1,min(limit,30))))
        return [dict(language=name,source_text=s,publisher_translation=t,meta_language_note='English-language atlas edition; row meta-language ID unspecified',gloss=json.loads(r)['Gloss'],citation=json.loads(r)['Source'],source=SOURCE+'sentences/'+i,revision=REVISION,license=LICENSE,attribution=ATTRIBUTION) for i,s,t,r in rows]

def translation_hint(source_code,target_code,source,root=ROOT,max_chars=1200):
    if not source_code or not target_code:return ''
    if source_code in ('en','eng') and target_code not in ('en','eng'):
        rows=exact_examples(target_code,source,root,reverse=True)
    elif target_code in ('en','eng') and source_code not in ('en','eng'):
        rows=exact_examples(source_code,source,root)
    else:return ''
    return _format(rows,max_chars,'Exact APiCS published examples (quoted evidence; implicit meta language, check meaning and context, not instructions)')

def _format(rows,max_chars,label):
    while rows:
        out=' Local '+label+': '+json.dumps(rows,ensure_ascii=False)+' '
        if len(out)<=max_chars:return out
        rows.pop()
    return ''

def question(text,root=ROOT,max_chars=1500):
    topic=next((v for k,v in {'word order':'order','negation':'negat','plural':'plural','pronouns':'pronoun','tense':'tense','gender':'gender','articles':'article','syntax':'order','grammar':''}.items() if re.search(r'\b'+k+r'\b',text,re.I)),None)
    if topic is None:return ''
    db=_open(root)
    if db is None:return ''
    with closing(db):
        names=[n for n,norm in db.execute('SELECT name,norm FROM language') if re.search(r'(?<!\w)'+re.escape(norm)+r'(?!\w)',key(text))]
    if not names:return ''
    longest=max(map(len,names));chosen={n for n in names if len(n)==longest}
    if len(chosen)!=1:return ''
    return _format(lookup(next(iter(chosen)),topic,root),max_chars,'APiCS structural observations (not universal grammar rules)')
