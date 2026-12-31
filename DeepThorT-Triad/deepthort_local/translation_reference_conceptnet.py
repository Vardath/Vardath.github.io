"""Pinned ConceptNet 5.7 linguistic assertions, treated as fallible evidence."""
from contextlib import closing
import gzip, json, os, shutil, sqlite3, tempfile, urllib.request
from pathlib import Path
from urllib.parse import urlsplit, unquote
from .translation_reference_db import ROOT, _safe_root, _verified, linked, key

URL='https://s3.amazonaws.com/conceptnet/downloads/2019/edges/conceptnet-assertions-5.7.0.csv.gz'
SOURCE={'bytes':497963447,'sha256':'accd65fe94038584295574ddc26e1500c1919c8c4532bf771811cafd0948af7e'}
LICENSE='CC BY-SA 4.0; ConceptNet 5.7, https://github.com/commonsense/conceptnet5/blob/master/DATA-CREDITS.md'
ARCHIVE='conceptnet-assertions-5.7.0.csv.gz'
INDEX='conceptnet-5.7-lexical.sqlite'
TOTAL_RECORDS=34074917
RELATIONS=('Synonym','Antonym','FormOf','DerivedFrom','EtymologicallyRelatedTo','EtymologicallyDerivedFrom','DefinedAs','SimilarTo','HasContext','SymbolOf','IsA','DistinctFrom')
META=json.dumps({'source':SOURCE,'relations':RELATIONS,'schema':1},sort_keys=True)

class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=urlsplit(newurl)
        if p.scheme!='https' or p.hostname!='s3.amazonaws.com':raise ValueError('Unexpected ConceptNet download destination')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def acquire(root=ROOT):
    root=_safe_root(root); dest=root/ARCHIVE
    if _verified(dest,SOURCE):return dest
    if dest.exists() or dest.is_symlink():raise ValueError('Existing ConceptNet source failed verification')
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
            stage=Path(f.name); n=0
            with urllib.request.build_opener(_Redirect()).open(urllib.request.Request(URL,headers={'User-Agent':'Cobble local linguistic reference'}),timeout=90) as response:
                for b in iter(lambda:response.read(1024*1024),b''):
                    n+=len(b)
                    if n>SOURCE['bytes']:raise ValueError('ConceptNet exceeds pinned size')
                    f.write(b)
        if not _verified(stage,SOURCE):raise ValueError('ConceptNet digest mismatch')
        if dest.exists() or dest.is_symlink():raise ValueError('ConceptNet archive collision')
        os.replace(stage,dest); return dest
    finally:
        if stage is not None:stage.unlink(missing_ok=True)

def term(uri):
    parts=uri.split('/')
    if len(parts)<4 or parts[1]!='c' or not parts[2] or not parts[3]:return None
    language=parts[2]; form=unquote(parts[3]).replace('_',' ')
    return (language,key(form)) if 0<len(form)<=240 else None

def build(source,root=ROOT,*,reserve_bytes=0,progress=None):
    source=Path(source);root=_safe_root(root)
    if not _verified(source,SOURCE):raise ValueError('ConceptNet source verification failed')
    target=root/INDEX
    if target.exists() or target.is_symlink():return verify(root,source)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as out:stage=Path(out.name)
    try:
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript('''PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA temp_store=FILE;
                CREATE TABLE meta(v TEXT NOT NULL, scanned INTEGER NOT NULL, indexed INTEGER NOT NULL);
                CREATE TABLE edge(a TEXT NOT NULL,b TEXT NOT NULL,r INTEGER NOT NULL,weight REAL NOT NULL,dataset TEXT NOT NULL,license TEXT NOT NULL);''')
            count=0; indexed=0; batch=[]
            relation_map={('/r/'+r):i for i,r in enumerate(RELATIONS)}
            with gzip.open(source,'rt',encoding='utf8') as stream:
                for line in stream:
                    count+=1
                    fields=line.rstrip('\n').split('\t',4)
                    if len(fields)!=5:raise ValueError('Malformed ConceptNet assertion')
                    _,r,a,b,meta=fields
                    if r in relation_map and term(a) and term(b):
                        data=json.loads(meta)
                        batch.append((a,b,relation_map[r],float(data['weight']),data.get('dataset',''),data.get('license','')))
                    if len(batch)>=20000:
                        db.executemany('INSERT INTO edge VALUES(?,?,?,?,?,?)',batch);indexed+=len(batch);batch.clear()
                    if count%1000000==0:
                        if shutil.disk_usage(root).free<reserve_bytes:raise ValueError('Reference reserve threshold reached')
                        if progress:progress(count)
                db.executemany('INSERT INTO edge VALUES(?,?,?,?,?,?)',batch);indexed+=len(batch)
            if count!=TOTAL_RECORDS or indexed==0:raise ValueError('Incomplete ConceptNet source')
            for col in ('a','b'):
                if shutil.disk_usage(root).free<reserve_bytes+stage.stat().st_size//3:raise ValueError('Insufficient space for ConceptNet indexes')
                db.execute(f'CREATE INDEX edge_{col} ON edge({col})')
            db.execute('INSERT INTO meta VALUES(?,?,?)',(META,count,indexed));db.commit()
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('ConceptNet index integrity failure')
        if target.exists() or target.is_symlink():raise ValueError('ConceptNet index collision')
        os.replace(stage,target);return verify(root,source)
    finally:stage.unlink(missing_ok=True)

def _open(root):
    p=Path(root)/INDEX
    if not p.is_file() or linked(p) or linked(Path(root)) or linked(Path(root).parent):return None
    db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
    if db.execute('SELECT v FROM meta').fetchone()[0]!=META:db.close();return None
    return db

def verify(root=ROOT,source=None):
    source=Path(source) if source else Path(root)/ARCHIVE
    if not _verified(source,SOURCE):raise ValueError('ConceptNet source mismatch')
    db=_open(root)
    if db is None:raise ValueError('ConceptNet index missing')
    try:
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('ConceptNet index damaged')
        scanned,indexed=db.execute('SELECT scanned,indexed FROM meta').fetchone()
        if scanned!=TOTAL_RECORDS or indexed!=db.execute('SELECT COUNT(*) FROM edge').fetchone()[0]:raise ValueError('ConceptNet record count mismatch')
        return {'scanned':scanned,'indexed':indexed}
    finally:db.close()

def ready(root=ROOT):
    try:
        db=_open(root)
        if db is None:return False
        db.close();return (Path(root)/ARCHIVE).is_file()
    except (sqlite3.Error,OSError,ValueError):return False

def _edges(db,language,form,limit=40,target=None):
    # ConceptNet terms use casefolded Unicode, underscores, optional POS and sense.
    from unicodedata import normalize
    prefix='/c/'+language+'/'+normalize('NFC',form).lower().replace(' ','_')
    rows=[]
    for col,other in (('a','b'),('b','a')):
        extra="";params=[prefix,prefix+'/',prefix+'0']
        if target:
            extra=f' AND r=? AND {other}>=? AND {other}<?';params.extend((RELATIONS.index('Synonym'),'/c/'+target+'/','/c/'+target+'0'))
        params.append(min(100,limit))
        result=db.execute(f'SELECT {col},{other},r,weight,dataset,license FROM edge INDEXED BY edge_{col} WHERE ({col}=? OR ({col}>=? AND {col}<?)){extra} ORDER BY weight DESC LIMIT ?',params).fetchall()
        rows.extend((a,b,RELATIONS[r],w,d,l,col=='a') for a,b,r,w,d,l in result)
    return sorted(set(rows),key=lambda x:(-x[3],x[0],x[1],x[2]))[:limit]

def lookup(language,form,root=ROOT,limit=5):
    db=None
    try:
        db=_open(root)
        if db is None:return []
        rows=_edges(db,language,form,max(30,limit*5))
        if not rows:return []
        d={'synonyms':[],'antonyms':[],'forms':[],'semantic_relations':[],'etymology_text':'','senses':[]}
        etym=[]
        for a,b,r,w,src,lic,forward in rows:
            t=term(b)
            if not t:continue
            info={'word':t[1],'language':t[0],'relation':r,'from':a,'to':b,'weight':w,'dataset':src,'license':lic,'forward':forward}
            d['semantic_relations'].append(info)
            if t[0]==language and r in ('Synonym','Antonym','FormOf'):
                d[{'Synonym':'synonyms','Antonym':'antonyms','FormOf':'forms'}[r]].append(info)
            if r in ('EtymologicallyDerivedFrom','EtymologicallyRelatedTo','DerivedFrom'):etym.append(info)
            if r=='DefinedAs' and forward:d['senses'].append({'glosses':[t[1]],'source_assertion':info})
        if etym:d['etymology_text']='Source-reported relationships (not verified derivations): '+json.dumps(etym[:8],ensure_ascii=False)
        return [{'head':form,'data':d,'source':URL,'license':LICENSE,'revision':'5.7.0'}]
    except (sqlite3.Error,OSError,ValueError,TypeError):return []
    finally:
        if db is not None:db.close()

def translation_hint(source,target,text,root=ROOT,max_chars=500):
    from .translation_reference_db import words
    db=None
    try:
        if not source or not target or source==target:return ''
        db=_open(root)
        if db is None:return ''
        found={}
        for f in sorted(set(words(text)[:40]),key=lambda term:(-len(term),term)):
            candidates=[]
            for a,b,r,w,src,lic,forward in _edges(db,source,f,target=target):
                t=term(b)
                if r=='Synonym' and t and t[0]==target and not any(x['candidate']==t[1] for x in candidates):
                    candidates.append({'candidate':t[1],'sense':b.split('/')[4:],'source':src})
            if candidates:found[f]=candidates[:5]
        prefix=' Local ConceptNet source-reported candidate synonyms (verify meaning, sense and grammar): '
        while found:
            result=prefix+json.dumps(found,ensure_ascii=False,separators=(',',':'))+'. '
            if len(result)<=max_chars:return result
            f=next(reversed(found))
            if len(found[f])>1:found[f].pop()
            else:found.pop(f)
        return ''
    except (sqlite3.Error,OSError,ValueError,TypeError):return ''
    finally:
        if db is not None:db.close()
