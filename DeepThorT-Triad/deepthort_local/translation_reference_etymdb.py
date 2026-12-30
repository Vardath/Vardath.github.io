"""Pinned EtymDB 2.1 lexical origins, including multi-parent expressions."""
from contextlib import closing
from pathlib import Path
import json,os,re,shutil,sqlite3,tempfile,urllib.request
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,key,linked

MANIFEST=Path(__file__).with_name('translation_reference_etymdb_manifest.json')
SOURCE=json.loads(MANIFEST.read_text('utf8'))
REVISION=SOURCE['revision']
URL='https://github.com/clefourrier/EtymDB'
LICENSE='CC BY-SA 4.0'
CITATION='Fourrier and Sagot (2020), EtymDB; https://aclanthology.org/2020.lrec-1.392; English Wiktionary contributors'
BASE='data/split_etymdb/etymdb_'
COUNTS={'lexemes':1885106,'searchable':1885101,'languages':2536,'relations':724906,'groups':79711,'empty_groups':1}
RELATIONS={'inh':'inheritance','bor':'borrowing','cog':'cognacy','der':'derivation','der(s)':'derivation (source subtype s)','der(p)':'derivation (source subtype p)','cmpd+bor':'compounding/borrowing'}
INDEX='etymdb.sqlite'
def _base(root):return Path(root)/'etymdb'
def _identity():return json.dumps({'schema':1,'source':SOURCE,'counts':COUNTS},sort_keys=True)
def _files():
    if not re.fullmatch('[0-9a-f]{40}',REVISION):raise ValueError('EtymDB revision')
    for path,pin in SOURCE['files'].items():
        if path not in {'README.md','DATA_STATEMENT.md','DATA_LICENSE','CITATION.bib',*(BASE+n+'.csv' for n in ('values','links_index','links_info','not_links_index'))} or not re.fullmatch('[0-9a-f]{64}',pin['sha256']) or pin['bytes']<=0:raise ValueError('EtymDB manifest')
    return SOURCE['files']
def acquire(root=ROOT,reserve_bytes=0):
    base=_safe_root(_safe_root(root)/'etymdb')
    for rel,pin in _files().items():
        p=base/rel;_safe_root(p.parent)
        if _verified(p,pin):continue
        if p.exists() or linked(p):raise ValueError('EtymDB source collision')
        if shutil.disk_usage(base).free<reserve_bytes+pin['bytes']:raise ValueError('EtymDB storage reserve')
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                stage=Path(f.name);n=0
                url=f'https://raw.githubusercontent.com/clefourrier/EtymDB/{REVISION}/{rel}'
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={'User-Agent':'Cobble linguistic reference'}),timeout=120) as r:
                    for chunk in iter(lambda:r.read(1024*1024),b''):
                        n+=len(chunk)
                        if n>pin['bytes']:raise ValueError('EtymDB size')
                        f.write(chunk)
            if not _verified(stage,pin) or p.exists() or linked(p):raise ValueError('EtymDB integrity')
            os.replace(stage,p)
        finally:
            if stage:stage.unlink(missing_ok=True)
    return base
def _check(base):
    if not all(_verified(base/p,v) for p,v in _files().items()):raise ValueError('Unverified EtymDB source')
def _rows(base,name):
    with (base/(BASE+name+'.csv')).open(encoding='utf8',newline='') as f:
        for line in f:yield line.rstrip('\r\n').split('\t')
def _open(root):
    base=_base(root);p=base/INDEX;db=None
    if not p.is_file() or any(linked(x) for x in (p,base,Path(root))):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('SELECT identity FROM meta').fetchone()[0]==_identity():return db
    except (sqlite3.Error,OSError,ValueError,IndexError,TypeError):pass
    if db:db.close()
    return None
def _counts(db):
    return dict(zip(COUNTS,db.execute('''SELECT (SELECT COUNT(*) FROM word),(SELECT COUNT(*) FROM word WHERE searchable=1),(SELECT COUNT(DISTINCT lang) FROM word),(SELECT COUNT(*) FROM relation),(SELECT COUNT(*) FROM parents),(SELECT COUNT(*) FROM parents WHERE n=0)''').fetchone()))
def build(root=ROOT,reserve_bytes=0,progress=None):
    base=_base(_safe_root(root));_check(base);target=base/INDEX
    if target.exists() or linked(target):return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+sum(x['bytes'] for x in _files().values())*4:raise ValueError('EtymDB storage reserve')
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE; CREATE TABLE meta(identity TEXT NOT NULL);
             CREATE TABLE word(id INTEGER PRIMARY KEY,lang TEXT NOT NULL,sense TEXT NOT NULL,head TEXT NOT NULL,form TEXT NOT NULL,gloss TEXT NOT NULL,searchable INTEGER NOT NULL,raw TEXT NOT NULL);
             CREATE TABLE parents(id INTEGER PRIMARY KEY,n INTEGER NOT NULL);
             CREATE TABLE member(group_id INTEGER NOT NULL,position INTEGER NOT NULL,word INTEGER NOT NULL);
             CREATE TABLE relation(kind TEXT NOT NULL,child INTEGER NOT NULL,parent INTEGER NOT NULL);''')
            batch=[]
            for no,row in enumerate(_rows(base,'values'),1):
                ident,lang,sense,head,*gloss=row;valid=len(row)==5 and bool(head)
                # Publisher rows containing extra tab fields are retained but
                # not interpreted as reliable lexemes.
                batch.append((int(ident),lang,sense,head if valid else '',key(head) if valid else '',gloss[0] if valid else '',int(valid),json.dumps(row,ensure_ascii=False) if not valid else ''))
                if len(batch)>=20000:db.executemany('INSERT INTO word VALUES(?,?,?,?,?,?,?,?)',batch);batch.clear()
                if progress and no%250000==0:progress('lexemes',no)
            db.executemany('INSERT INTO word VALUES(?,?,?,?,?,?,?,?)',batch)
            for row in _rows(base,'links_index'):
                ident,*parents=map(int,row)
                if ident>=0 or any(p<=0 for p in parents):raise ValueError('Invalid EtymDB parent group')
                db.execute('INSERT INTO parents VALUES(?,?)',(ident,len(parents)))
                db.executemany('INSERT INTO member VALUES(?,?,?)',((ident,i,p) for i,p in enumerate(parents)))
            batch=[]
            for no,(kind,child,parent) in enumerate(_rows(base,'links_info'),1):
                if kind not in RELATIONS:raise ValueError('Unknown EtymDB relation')
                batch.append((kind,int(child),int(parent)))
                if len(batch)>=20000:db.executemany('INSERT INTO relation VALUES(?,?,?)',batch);batch.clear()
                if progress and no%250000==0:progress('relations',no)
            db.executemany('INSERT INTO relation VALUES(?,?,?)',batch)
            db.executescript('CREATE INDEX word_form ON word(lang,form); CREATE INDEX relation_child ON relation(child); CREATE INDEX relation_parent ON relation(parent); CREATE INDEX member_group ON member(group_id,position); CREATE INDEX member_word ON member(word);')
            db.execute('INSERT INTO meta VALUES(?)',(_identity(),));db.commit()
            if _counts(db)!=COUNTS or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('EtymDB count or integrity')
            if db.execute('''SELECT 1 FROM relation r LEFT JOIN word c ON r.child=c.id LEFT JOIN word p ON r.parent=p.id LEFT JOIN parents g ON r.parent=g.id WHERE c.id IS NULL OR (p.id IS NULL AND g.id IS NULL) LIMIT 1''').fetchone() or db.execute('SELECT 1 FROM member m LEFT JOIN word w ON m.word=w.id WHERE w.id IS NULL LIMIT 1').fetchone():raise ValueError('EtymDB broken relation')
        if target.exists() or linked(target):raise ValueError('EtymDB index collision')
        os.replace(stage,target);return verify(root)
    finally:stage.unlink(missing_ok=True)
def verify(root=ROOT):
    _check(_base(root));db=_open(root)
    if db is None:raise ValueError('EtymDB database missing')
    with closing(db):
        n=_counts(db)
        if n!=COUNTS or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('EtymDB invalid')
        return n
def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return all((_base(root)/p).is_file() and not linked(_base(root)/p) for p in _files())
def lookup(lang,term,root=ROOT,limit=6):
    if not isinstance(term,str) or not 0<len(term)<=240:return []
    db=_open(root)
    if db is None:return []
    def word(i):
        row=db.execute('SELECT lang,head,gloss,sense FROM word WHERE id=? AND searchable=1',(i,)).fetchone()
        return dict(zip(('language','word','gloss','sense'),row),id=i) if row else None
    out=[]
    with closing(db):
        for i,head,gloss,sense in db.execute('SELECT id,head,gloss,sense FROM word WHERE lang=? AND form=? AND searchable=1 ORDER BY head<>?,id LIMIT ?',(lang,key(term),term,max(1,min(20,limit)))):
            edges=[]
            for kind,child,parent in db.execute('''SELECT kind,child,parent FROM relation WHERE child=? OR parent=? OR parent IN (SELECT group_id FROM member WHERE word=?) ORDER BY child<>?,kind,child,parent LIMIT 24''',(i,i,i,i)):
                if parent<0:
                    ids=[row[0] for row in db.execute('SELECT word FROM member WHERE group_id=? ORDER BY position',(parent,))]
                else:ids=[parent]
                parents=[word(p) for p in ids]
                origin=word(child)
                if origin is None or not parents or any(p is None for p in parents):continue
                edges.append({'relation':RELATIONS[kind],'child':origin,'parent_group':parents,'source_relation_code':kind})
            if edges:out.append({'head':head,'source':URL,'revision':REVISION,'license':LICENSE,'attribution':CITATION,'data':{'etymology_links':edges,'source_sense':sense,'glosses':[gloss]}})
    return out
def hint(lang,term,root=ROOT,max_chars=1800):
    if max_chars<250:return ''
    rows=lookup(lang,term,root,6)
    if not rows:return ''
    out=[]
    for row in rows:
        for edge in row['data']['etymology_links']:
            item={'edge':edge,'source':URL,'revision':REVISION,'license':LICENSE}
            if len(json.dumps(out+[item],ensure_ascii=False))>max_chars-200:break
            out.append(item)
    return ' EtymDB source-attested candidate etymological relationships (automatically extracted; not proof of cognacy): '+json.dumps(out,ensure_ascii=False) if out else ''
