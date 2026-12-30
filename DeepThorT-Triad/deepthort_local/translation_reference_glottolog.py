"""Complete Glottolog 5.3 CLDF catalogue; identification, not a dictionary."""
from contextlib import closing
from pathlib import Path
import csv,json,os,re,shutil,sqlite3,tarfile,tempfile,urllib.request
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,key,linked
SOURCE=json.loads(Path(__file__).with_name('translation_reference_glottolog_manifest.json').read_text('utf8'))
URL='https://github.com/glottolog/glottolog-cldf'
LICENSE='CC BY 4.0'
CITATION='Hammarström, Forkel, Haspelmath and Bank (2026), Glottolog 5.3; https://doi.org/10.5281/zenodo.18840967'
COUNTS={'language':27177,'alias':120216,'observation':144887,'parameter':8,'code':29,'tree':246,'media':1}
INDEX='catalogue.sqlite'
def _base(root):return Path(root)/'glottolog'
def _identity():return json.dumps({'schema':1,'source':SOURCE,'counts':COUNTS},sort_keys=True)
def acquire(root=ROOT,reserve_bytes=0):
    base=_safe_root(_safe_root(root)/'glottolog');pending={}
    rev=SOURCE['revision']
    if not re.fullmatch('[0-9a-f]{40}',rev):raise ValueError('Invalid Glottolog revision')
    for rel,pin in SOURCE['files'].items():
        if rel not in {'LICENSE','README.md'} and not re.fullmatch(r'cldf/[a-zA-Z0-9_.-]+',rel):raise ValueError('Invalid Glottolog path')
        p=base/rel;_safe_root(p.parent)
        if _verified(p,pin):continue
        if p.exists() or linked(p):raise ValueError('Glottolog source collision')
        pending[rel]=pin
    if not pending:return base
    if shutil.disk_usage(base).free<reserve_bytes+sum(x['bytes'] for x in pending.values()):raise ValueError('Glottolog storage reserve')
    url='https://codeload.github.com/glottolog/glottolog-cldf/tar.gz/'+rev
    prefix='glottolog-cldf-'+rev+'/'
    with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={'User-Agent':'Cobble language catalogue'}),timeout=120) as response,tarfile.open(fileobj=response,mode='r|gz') as archive:
        for m in archive:
            if not m.name.startswith(prefix):continue
            rel=m.name[len(prefix):]
            if rel not in pending:continue
            pin=pending[rel];p=base/rel
            if not m.isfile() or m.size!=pin['bytes']:raise ValueError('Glottolog archive member')
            stage=None
            try:
                with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                    stage=Path(f.name)
                    with archive.extractfile(m) as source:shutil.copyfileobj(source,f,1024*1024)
                if not _verified(stage,pin) or p.exists() or linked(p):raise ValueError('Glottolog source integrity')
                os.replace(stage,p);del pending[rel]
            finally:
                if stage:stage.unlink(missing_ok=True)
    if pending:raise ValueError('Incomplete Glottolog archive')
    return base
def _check(base):
    if not all(_verified(base/p,v) for p,v in SOURCE['files'].items()):raise ValueError('Glottolog source integrity')
def _rows(base,name):
    with (base/'cldf'/(name+'.csv')).open(encoding='utf8',newline='') as f:yield from csv.DictReader(f)
def _json(r):return json.dumps(r,ensure_ascii=False,separators=(',',':'))
def _open(root):
    base=_base(root);p=base/INDEX;db=None
    if not p.is_file() or any(linked(x) for x in (p,base,Path(root))):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('SELECT identity FROM meta').fetchone()[0]==_identity():return db
    except (sqlite3.Error,OSError,ValueError,TypeError,IndexError):pass
    if db:db.close()
    return None
def _counts(db):
    return {t:db.execute('SELECT COUNT(*) FROM '+t).fetchone()[0] for t in COUNTS}
def build(root=ROOT,reserve_bytes=0):
    base=_base(_safe_root(root));_check(base);target=base/INDEX
    if target.exists() or linked(target):return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+200*1024**2:raise ValueError('Glottolog index storage reserve')
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript('''CREATE TABLE meta(identity TEXT NOT NULL);
            CREATE TABLE language(id TEXT PRIMARY KEY,name TEXT,iso TEXT,level TEXT,norm TEXT,data TEXT);
            CREATE TABLE alias(id TEXT PRIMARY KEY,language TEXT,norm TEXT,data TEXT);
            CREATE TABLE observation(id TEXT PRIMARY KEY,language TEXT,parameter TEXT,data TEXT);
            CREATE TABLE parameter(id TEXT PRIMARY KEY,data TEXT);
            CREATE TABLE code(id TEXT PRIMARY KEY,data TEXT);
            CREATE TABLE tree(id TEXT PRIMARY KEY,data TEXT);
            CREATE TABLE media(id TEXT PRIMARY KEY,data TEXT);''')
            db.executemany('INSERT INTO language VALUES(?,?,?,?,?,?)',((r['ID'],r['Name'],r['ISO639P3code'],r['Level'],key(r['Name']),_json(r)) for r in _rows(base,'languages')))
            db.executemany('INSERT INTO alias VALUES(?,?,?,?)',((r['ID'],r['Language_ID'],key(r['Name']),_json(r)) for r in _rows(base,'names')))
            db.executemany('INSERT INTO observation VALUES(?,?,?,?)',((r['ID'],r['Language_ID'],r['Parameter_ID'],_json(r)) for r in _rows(base,'values')))
            for table in ('parameter','code','tree','media'):
                db.executemany('INSERT INTO '+table+' VALUES(?,?)',((r['ID'],_json(r)) for r in _rows(base,table if table=='media' else table+'s')))
            db.executescript('CREATE INDEX language_iso ON language(iso);CREATE INDEX language_name ON language(norm);CREATE INDEX alias_name ON alias(norm);CREATE INDEX alias_language ON alias(language);CREATE INDEX observation_language ON observation(language,parameter);')
            db.execute('INSERT INTO meta VALUES(?)',(_identity(),));db.commit()
            if _counts(db)!=COUNTS or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Glottolog record count or integrity')
            for table in ('alias','observation'):
                if db.execute('SELECT 1 FROM '+table+' a LEFT JOIN language l ON a.language=l.id WHERE l.id IS NULL LIMIT 1').fetchone():raise ValueError('Unresolved Glottolog languoid')
        if target.exists() or linked(target):raise ValueError('Glottolog index collision')
        os.replace(stage,target);return verify(root)
    finally:stage.unlink(missing_ok=True)
def verify(root=ROOT):
    _check(_base(root));db=_open(root)
    if db is None:raise ValueError('Glottolog index missing')
    with closing(db):
        counts=_counts(db)
        if counts!=COUNTS or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Glottolog integrity')
        return counts
def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return all((_base(root)/p).is_file() and not linked(_base(root)/p) for p in SOURCE['files'])
def lookup(term,root=ROOT,limit=20):
    if not isinstance(term,str) or not 0<len(term)<=150:return []
    db=_open(root)
    if db is None:return []
    with closing(db):
        rows=db.execute('''SELECT id,data FROM language WHERE id=? OR iso=? OR norm=? OR id IN (SELECT language FROM alias WHERE norm=?) ORDER BY level<>'language',id LIMIT ?''',(term,term,key(term),key(term),max(1,min(100,limit))))
        return [{'languoid':json.loads(data),'matched_aliases':[json.loads(row[0]) for row in db.execute('SELECT data FROM alias WHERE language=? AND norm=? LIMIT 12',(i,key(term)))],'source':URL,'revision':SOURCE['revision'],'license':LICENSE,'attribution':CITATION} for i,data in rows]
def question(prompt,root=ROOT,max_chars=3000):
    m=re.search(r'\b(?:language family|language classification|language catalogue|language catalog|glottocode|ISO 639-3|language identity)\b.*?["“]([^"”]{1,150})["”]',prompt,re.I)
    if not m:return ''
    rows=lookup(m.group(1),root)
    if not rows:return ' No matching installed Glottolog catalogue entry. This does not imply a language does not exist.' if ready(root) else ''
    while rows:
        out=' Glottolog catalogue candidates (not translation coverage, names can be ambiguous): '+_json(rows)
        if len(out)<=max_chars:return out
        rows.pop()
    return ' Glottolog matches exist; narrow the language name or specify a Glottocode.'
