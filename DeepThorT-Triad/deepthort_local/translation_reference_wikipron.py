"""Complete pinned WikiPron word/pronunciation corpus; source variants intact."""
from contextlib import closing
from pathlib import Path
import json,os,re,shutil,sqlite3,tarfile,tempfile,urllib.request
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,key,linked

REVISION='d282e848a211ea31cfd730f0ced8bc8cdab9e83d'
URL='https://codeload.github.com/CUNY-CL/wikipron/tar.gz/'+REVISION
SOURCE={'bytes':47458673,'sha256':'b64916cf18a25403f6280e9a8ea5ce033e523a5ff702a3ae94e4c7438ab64e2c'}
LICENSE='Wiktionary data CC BY-SA 3.0/4.0 as applicable, https://en.wiktionary.org/wiki/Wiktionary:Copyrights; WikiPron software Apache-2.0'
ATTRIBUTION='WikiPron, CUNY Computational Linguistics, https://github.com/CUNY-CL/wikipron; Lee et al. 2020, https://aclanthology.org/2020.lrec-1.521/'
ARCHIVE='wikipron-'+REVISION+'.tar.gz'; INDEX='wikipron.sqlite'
PACK_COUNT=543; ROW_COUNT=6730479; UNFILTERED_COUNT=5225170; LANGUAGE_COUNT=348
META=json.dumps({'revision':REVISION,'source':SOURCE,'schema':1,'license':LICENSE,'attribution':ATTRIBUTION},sort_keys=True)
_PATTERN=re.compile(r'wikipron-'+REVISION+r'/data/scrape/tsv/([a-z]{3})_([a-z]{4})_([a-z0-9_-]+)\.tsv')

def acquire(root=ROOT,reserve_bytes=0):
    root=_safe_root(root); target=root/ARCHIVE
    if _verified(target,SOURCE):return target
    if target.exists() or linked(target):raise ValueError('WikiPron source collision')
    if shutil.disk_usage(root).free<reserve_bytes+SOURCE['bytes']:raise ValueError('WikiPron storage reserve')
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
            stage=Path(f.name); n=0
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(URL,headers={'User-Agent':'Cobble linguistic reference'}),timeout=120) as response:
                for b in iter(lambda:response.read(1024*1024),b''):
                    n+=len(b)
                    if n>SOURCE['bytes']:raise ValueError('Oversize WikiPron archive')
                    f.write(b)
        if not _verified(stage,SOURCE) or target.exists() or linked(target):raise ValueError('WikiPron source integrity failure')
        os.replace(stage,target);return target
    finally:
        if stage:stage.unlink(missing_ok=True)

def build(source,root=ROOT,*,reserve_bytes=0,progress=None):
    source=Path(source);root=_safe_root(root)
    if not _verified(source,SOURCE):raise ValueError('WikiPron source failed verification')
    target=root/INDEX
    if target.exists() or linked(target):return verify(root,source)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE;
             CREATE TABLE meta(identity TEXT NOT NULL);
             CREATE TABLE pack(id INTEGER PRIMARY KEY,source TEXT NOT NULL UNIQUE,language TEXT NOT NULL,script TEXT NOT NULL,variant TEXT NOT NULL,filtered INTEGER NOT NULL,records INTEGER NOT NULL);
             CREATE TABLE pron(pack INTEGER NOT NULL,word TEXT NOT NULL,form TEXT NOT NULL,ipa TEXT NOT NULL);''')
            count=0; unfiltered=0; names=set(); languages=set()
            with tarfile.open(source,'r|gz') as t:
                for m in t:
                    match=_PATTERN.fullmatch(m.name)
                    if not match:continue
                    if not m.isfile() or m.name in names:raise ValueError('Unsafe or duplicate WikiPron member')
                    names.add(m.name);language,script,variant=match.groups();languages.add(language);filtered=variant.endswith('_filtered');i=len(names);n=0;batch=[]
                    with t.extractfile(m) as f:
                        for line in f:
                            fields=line.decode('utf8').rstrip('\r\n').split('\t')
                            if len(fields)!=2 or not all(fields):raise ValueError('Malformed WikiPron source row')
                            word,ipa=fields;batch.append((i,word,key(word),ipa));n+=1
                            if len(batch)>=20000:db.executemany('INSERT INTO pron VALUES(?,?,?,?)',batch);batch.clear()
                        db.executemany('INSERT INTO pron VALUES(?,?,?,?)',batch)
                    db.execute('INSERT INTO pack VALUES(?,?,?,?,?,?,?)',(i,m.name,language,script,variant,int(filtered),n));count+=n
                    if not filtered:unfiltered+=n
                    if shutil.disk_usage(root).free<reserve_bytes:raise ValueError('WikiPron storage reserve')
                    if progress:progress(i,count)
            if (len(names),len(languages),count,unfiltered)!=(PACK_COUNT,LANGUAGE_COUNT,ROW_COUNT,UNFILTERED_COUNT):raise ValueError('WikiPron incomplete source')
            if shutil.disk_usage(root).free<reserve_bytes+stage.stat().st_size:raise ValueError('Insufficient storage for WikiPron indexes')
            db.execute('CREATE INDEX by_form ON pron(form,pack)');db.execute('CREATE INDEX by_language ON pack(language)');db.execute('INSERT INTO meta VALUES(?)',(META,));db.commit()
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('WikiPron index corrupt')
        if target.exists() or linked(target):raise ValueError('WikiPron index collision')
        os.replace(stage,target);return verify(root,source)
    finally:stage.unlink(missing_ok=True)

def _open(root):
    root=Path(root);p=root/INDEX;db=None
    if not p.is_file() or linked(p) or linked(root) or linked(root.parent):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('SELECT identity FROM meta').fetchone()[0]==META:return db
    except (sqlite3.Error,ValueError,OSError,TypeError,IndexError):pass
    if db:db.close()
    return None

def verify(root=ROOT,source=None):
    source=Path(source) if source else Path(root)/ARCHIVE
    if not _verified(source,SOURCE):raise ValueError('WikiPron source mismatch')
    db=_open(root)
    if db is None:raise ValueError('WikiPron index missing')
    with closing(db):
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('WikiPron index damaged')
        p,l,n,u=db.execute('SELECT COUNT(*),COUNT(DISTINCT language),SUM(records),SUM(CASE WHEN filtered=0 THEN records ELSE 0 END) FROM pack').fetchone()
        if (p,l,n,u)!=(PACK_COUNT,LANGUAGE_COUNT,ROW_COUNT,UNFILTERED_COUNT) or db.execute('SELECT COUNT(*) FROM pron').fetchone()[0]!=n:raise ValueError('WikiPron missing rows')
        return {'packs':p,'languages':l,'records':n,'unfiltered_records':u}

def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return (Path(root)/ARCHIVE).is_file() and not linked(Path(root)/ARCHIVE)

def lookup(language,form,root=ROOT,limit=8):
    if not isinstance(form,str) or not 0<len(form)<=240:return []
    from .translation_reference_tatoeba import CODES
    # Prefer the corpus's own ISO labels for macrolanguages. Explicit
    # individual-language codes remain distinct and are not widened.
    code={"sw":"swa","fa":"fas"}.get(language,CODES.get(language,language))
    if not re.fullmatch(r'[a-z]{3}',code):return []
    db=_open(root)
    if db is None:return []
    with closing(db):
        rows=db.execute('''SELECT p.word,p.ipa,k.source,k.script,k.variant,k.filtered FROM pron p JOIN pack k ON k.id=p.pack WHERE p.form=? AND k.language=? ORDER BY p.word<>?,k.filtered,k.variant,p.ipa LIMIT ?''',(key(form),code,form,max(1,min(20,limit*3)))).fetchall()
    result=[];seen=set()
    for word,ipa,src,script,variant,filtered in rows:
        signature=(word,ipa,script,variant.removesuffix('_filtered'))
        if signature in seen:continue
        seen.add(signature)
        result.append({'head':word,'data':{'sounds':[{'ipa':ipa,'language':code,'script':script,'variant':variant,'segmented':True,'exact_spelling':word==form}]},'source':'https://github.com/CUNY-CL/wikipron/blob/'+REVISION+'/'+src.split('/',1)[1],'license':LICENSE,'revision':REVISION})
    return result[:limit]
