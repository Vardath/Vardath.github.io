"""Published Dictionaria CLDF dictionaries, complete linguistic tables."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import csv,hashlib,json,os,re,shutil,sqlite3,tempfile,unicodedata,urllib.request
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,linked,key

MANIFEST=Path(__file__).with_name('translation_reference_dictionaria_manifest.json')
LICENSE='CC BY 4.0'
TABLES=('languages','entries','senses','examples')

@lru_cache(maxsize=1)
def sources():
    result={}
    for spec in json.loads(MANIFEST.read_text('utf8')):
        name=spec['name'];paths=spec['files']
        if name in result or not re.fullmatch(r'[a-z]+',name) or not re.fullmatch(r'[0-9a-f]{40}',spec['revision']):raise ValueError('Invalid Dictionaria source identity')
        if spec['license']!='https://creativecommons.org/licenses/by/4.0/' or any(f'cldf/{t}.csv' not in paths for t in TABLES):raise ValueError('Incomplete Dictionaria manifest')
        for path,pin in paths.items():
            if not re.fullmatch(r'(?:cldf/[A-Za-z0-9_.-]+|LICENSE(?:\.txt)?|README\.md|metadata\.json)',path) or pin['bytes']<=0 or not re.fullmatch(r'[0-9a-f]{64}',pin['sha256']):raise ValueError('Invalid Dictionaria resource')
        fields=spec.get('additional_definition_fields',{})
        if not re.fullmatch(r'[a-z]{2,3}',spec['definition_language']) or any(not re.fullmatch(r'alt_translation[0-9]+',f) or not re.fullmatch(r'[a-z]{2,3}',lang) for f,lang in fields.items()):raise ValueError('Invalid Dictionaria gloss language mapping')
        if set(spec.get('definition_field_notes',{}))-set(fields):raise ValueError('Invalid Dictionaria gloss notes')
        example_fields=spec.get('example_translation_fields',{})
        if any(not (f=='Translated_Text' or re.fullmatch(r'alt_translation[0-9]+',f)) or not re.fullmatch(r'[a-z]{2,3}',lang) for f,lang in example_fields.items()) or set(spec.get('example_field_notes',{}))-set(example_fields):raise ValueError('Invalid Dictionaria example language mapping')
        result[name]=spec
    return result

def _dir(name,root):return Path(root)/'dictionaria'/name

def _meta(spec):return json.dumps({'schema':4,'source':spec},sort_keys=True)

def _index(base,spec):
    # A changed glossary mapping must not invalidate or overwrite an earlier index.
    return base/('reference-v4-'+hashlib.sha256(_meta(spec).encode('utf8')).hexdigest()[:20]+'.sqlite')

@lru_cache(maxsize=256)
def definition_code(language):
    from .translation_reference_tatoeba import CODES
    return {v:k for k,v in CODES.items()}.get(language,language)

def _glosses(spec,row):
    yield spec['definition_language'],row['Description']
    for field,language in spec.get('additional_definition_fields',{}).items():
        value=row.get(field,'')
        if value.strip():yield language,value

def _example_translations(spec,row):
    fields=spec.get('example_translation_fields',{'Translated_Text':spec['definition_language']})
    for field,lang in fields.items():
        value=row.get(field,'')
        if value.strip():
            note=spec.get('example_field_notes',{}).get(field)
            yield {'language':lang,'text':value,'field':field,**({'language_note':note} if note else {})}


def _example_languages(spec,row):
    entry=next((r for r in spec['languages'] if row.get('Language_ID')==r['ID']),None)
    if entry is None and len(spec['languages'])==1:entry=spec['languages'][0]
    return entry['ISO639P3code'] if entry else ''


def _example_record(spec,row):
    translations=list(_example_translations(spec,row))
    return {'text':row.get('Primary_Text',''),'source_language':_example_languages(spec,row),
            'translation':row.get('Translated_Text',''),
            'translation_language':spec.get('example_translation_fields',{}).get('Translated_Text',spec['definition_language']),
            'localized_translations':translations}


def _reverse_labels(gloss,language):
    # Exact publisher gloss labels, not arbitrary words of a definition.
    for label in re.split(r"[;,](?![^()]*\))",gloss):
        label=re.sub(r"^\s*\([^)]{1,80}\)\s*","",label).strip()
        label=re.sub(r"\s*\([^)]{1,80}\)\s*$","",label).strip().rstrip('.').strip()
        if language=='en' and label.startswith('to '):label=label[3:]
        if not 1<=len(label)<=80 or len(label.split())>5:continue
        if not label[0].isalpha() or not all(c.isalpha() or unicodedata.category(c).startswith('M') or c in "'’ -" for c in label):continue
        yield key(label)


def acquire(name,root=ROOT,reserve_bytes=0):
    spec=sources()[name];base=_safe_root(_safe_root(_safe_root(root)/'dictionaria')/name)
    for rel,pin in spec['files'].items():
        p=base/rel;_safe_root(p.parent)
        if _verified(p,pin):continue
        if p.exists() or linked(p):raise ValueError('Dictionaria source collision')
        if shutil.disk_usage(base).free<reserve_bytes+pin['bytes']:raise ValueError('Dictionaria reserve')
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
                stage=Path(f.name);n=0
                url=f'https://raw.githubusercontent.com/dictionaria/{name}/{spec["revision"]}/{rel}'
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={'User-Agent':'Cobble linguistic reference'}),timeout=90) as response:
                    for b in iter(lambda:response.read(1024*1024),b''):
                        n+=len(b)
                        if n>pin['bytes']:raise ValueError('Dictionaria source exceeds pin')
                        f.write(b)
            if not _verified(stage,pin) or p.exists() or linked(p):raise ValueError('Dictionaria source verification failed')
            os.replace(stage,p)
        finally:
            if stage:stage.unlink(missing_ok=True)
    return base

def _open(name,root):
    base=_dir(name,root);p=_index(base,sources()[name]);db=None
    if not p.is_file() or linked(p) or linked(base) or linked(base.parent) or linked(Path(root)):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True);db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('SELECT identity FROM meta').fetchone()[0]==_meta(sources()[name]):return db
    except (sqlite3.Error,ValueError,OSError,TypeError,IndexError):pass
    if db:db.close()
    return None

def _rows(base,name):
    with (base/'cldf'/f'{name}.csv').open(encoding='utf8',newline='') as f:
        yield from csv.DictReader(f)

def _pack(row):return json.dumps(row,ensure_ascii=False,separators=(',',':'))

def _verify_source(name,base):
    spec=sources()[name]
    if any(not _verified(base/p,v) for p,v in spec['files'].items()):raise ValueError('Unverified Dictionaria source')
    if json.loads((base/'cldf/cldf-metadata.json').read_text('utf8'))['dc:license']!=spec['license']:raise ValueError('Dictionaria license mismatch')
    return spec

def build(name,root=ROOT,reserve_bytes=0):
    root=_safe_root(root);base=_dir(name,root);spec=_verify_source(name,base)
    target=_index(base,spec)
    if target.exists() or linked(target):return verify(name,root)
    if shutil.disk_usage(root).free<reserve_bytes+sum(v['bytes'] for v in spec['files'].values())*5:raise ValueError('Dictionaria index reserve')
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript('''PRAGMA foreign_keys=ON; CREATE TABLE meta(identity TEXT NOT NULL);
              CREATE TABLE language(id TEXT PRIMARY KEY,iso TEXT NOT NULL,name TEXT NOT NULL,glottocode TEXT NOT NULL,data TEXT NOT NULL);
              CREATE TABLE entry(id TEXT PRIMARY KEY,language TEXT NOT NULL REFERENCES language(id),head TEXT NOT NULL,form TEXT NOT NULL,pos TEXT NOT NULL,data TEXT NOT NULL);
              CREATE INDEX entry_form ON entry(form); CREATE TABLE sense(id TEXT PRIMARY KEY,entry TEXT NOT NULL REFERENCES entry(id),description TEXT NOT NULL,data TEXT NOT NULL); CREATE INDEX sense_entry ON sense(entry);
              CREATE TABLE example(id TEXT PRIMARY KEY,data TEXT NOT NULL); CREATE TABLE example_form(language TEXT NOT NULL,form TEXT NOT NULL,field TEXT NOT NULL,example TEXT NOT NULL REFERENCES example(id)); CREATE INDEX example_lookup ON example_form(language,form); CREATE TABLE link(sense TEXT NOT NULL REFERENCES sense(id),example TEXT NOT NULL REFERENCES example(id)); CREATE INDEX example_sense ON link(sense); CREATE TABLE reverse_gloss(language TEXT NOT NULL,form TEXT NOT NULL,gloss TEXT NOT NULL,sense TEXT NOT NULL REFERENCES sense(id)); CREATE INDEX reverse_form ON reverse_gloss(language,form);''')
            for r in _rows(base,'languages'):db.execute('INSERT INTO language VALUES(?,?,?,?,?)',(r['ID'],r['ISO639P3code'],r['Name'],r['Glottocode'],_pack(r)))
            for r in _rows(base,'entries'):db.execute('INSERT INTO entry VALUES(?,?,?,?,?,?)',(r['ID'],r['Language_ID'],r['Headword'],key(r['Headword']),r['Part_Of_Speech'],_pack(r)))
            for r in _rows(base,'senses'):
                if set(spec.get('additional_definition_fields',{}))-set(r):raise ValueError('Dictionaria missing mapped gloss column')
                db.execute('INSERT INTO sense VALUES(?,?,?,?)',(r['ID'],r['Entry_ID'],r['Description'],_pack(r)))
                for language,gloss in _glosses(spec,r):
                    db.executemany('INSERT INTO reverse_gloss VALUES(?,?,?,?)',((language,form,gloss,r['ID']) for form in _reverse_labels(gloss,language)))
            for r in _rows(base,'examples'):
                if set(spec.get('example_translation_fields',{}))-set(r):raise ValueError('Dictionaria missing mapped example column')
                db.execute('INSERT INTO example VALUES(?,?)',(r['ID'],_pack(r)))
                lang=_example_languages(spec,r)
                if lang and r.get('Primary_Text','').strip():db.execute('INSERT INTO example_form VALUES(?,?,?,?)',(definition_code(lang),key(r['Primary_Text']),'Primary_Text',r['ID']))
                for t in _example_translations(spec,r):db.execute('INSERT INTO example_form VALUES(?,?,?,?)',(definition_code(t['language']),key(t['text']),t['field'],r['ID']))
                db.executemany('INSERT INTO link VALUES(?,?)',((s.strip(),r['ID']) for s in r['Sense_IDs'].split(' ; ') if s.strip()))
            db.execute('INSERT INTO meta VALUES(?)',(_meta(spec),));db.commit()
            if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Dictionaria corrupt index')
        if target.exists() or linked(target):raise ValueError('Dictionaria index collision')
        os.replace(stage,target);return verify(name,root)
    finally:stage.unlink(missing_ok=True)

def verify(name,root=ROOT):
    spec=_verify_source(name,_dir(name,root));db=_open(name,root)
    if db is None:raise ValueError('Dictionaria index missing')
    with closing(db):
        if db.execute('PRAGMA quick_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Dictionaria invalid index')
        count={t:db.execute(f'SELECT COUNT(*) FROM {t[:-1] if t!="entries" else "entry"}').fetchone()[0] for t in TABLES}
        if count!=spec['counts']:raise ValueError('Dictionaria record count mismatch')
        return count

def install_all(root=ROOT,reserve_bytes=0,progress=None):
    result={}
    for name in sources():
        acquire(name,root,reserve_bytes);result[name]=build(name,root,reserve_bytes)
        if progress:progress(name,result[name]['entries'])
    return result

def verify_all(root=ROOT):return {name:verify(name,root) for name in sources()}

def ready(root=ROOT):
    for name,s in sources().items():
        db=_open(name,root)
        if db is None:return False
        db.close()
        if any(not (_dir(name,root)/p).is_file() or linked(_dir(name,root)/p) for p in s['files']):return False
    return True

def _selected(language):
    from .translation_reference_tatoeba import CODES
    code=CODES.get(language,language)
    return [name for name,s in sources().items() if any(code in (r['ISO639P3code'],r['Glottocode']) or key(language)==key(r['Name']) for r in s['languages'])]

def lookup(language,form,root=ROOT,limit=8):
    if not isinstance(form,str) or not 0<len(form)<=240:return []
    result=[]
    for name in _selected(language):
        spec=sources()[name];db=_open(name,root)
        if db is None:continue
        with closing(db):
            for ident,head,pos,raw in db.execute('SELECT id,head,pos,data FROM entry WHERE form=? ORDER BY head<>?,id LIMIT ?',(key(form),form,max(1,min(20,limit)))):
                entry=json.loads(raw);senses=[]
                for sid,desc,raws in db.execute('SELECT id,description,data FROM sense WHERE entry=? ORDER BY id LIMIT 8',(ident,)):
                    sense=json.loads(raws);examples=[json.loads(x[0]) for x in db.execute('SELECT e.data FROM example e JOIN link l ON e.id=l.example WHERE l.sense=? LIMIT 2',(sid,))]
                    senses.append({'glosses':[desc],'localized_glosses':[{'language':lang,'text':gloss} for lang,gloss in _glosses(spec,sense)],'publisher_fields':sense,'definition_field_notes':spec.get('definition_field_notes',{}),'examples':[_example_record(spec,x) for x in examples]})
                data={'pos':pos,'senses':senses,'publisher_fields':entry}
                if entry.get('Etymology'):data['etymology_text']=entry['Etymology']
                if entry.get('Phonetic'):data['sounds']=[{'phonetic':entry['Phonetic'],'source_field':'Phonetic'}]
                result.append({'head':head,'data':data,'definition_language':spec['definition_language'],'source':f'https://dictionaria.clld.org/contributions/{name}','revision':spec['revision'],'license':LICENSE,'attribution':spec['citation']})
    return result[:limit]

def reverse_lookup_many(language,forms,root=ROOT,limit=5,source_language='en'):
    source_language=definition_code(source_language)
    result={}
    for name in _selected(language):
        spec=sources()[name];db=_open(name,root)
        if db is None:continue
        with closing(db):
            for form in forms:
                rows=db.execute('SELECT e.head,r.gloss,e.pos FROM reverse_gloss r JOIN sense s ON s.id=r.sense JOIN entry e ON e.id=s.entry WHERE r.language=? AND r.form=? ORDER BY length(r.gloss),e.head LIMIT ?',(source_language,key(form),max(1,min(20,limit)))).fetchall()
                for head,gloss,pos in rows:result.setdefault(key(form),[]).append({'target_form':head,('english_gloss' if source_language=='en' else 'source_gloss'):gloss,'definition_language':source_language,'part_of_speech':pos,'source':f'https://dictionaria.clld.org/contributions/{name}','revision':spec['revision'],'license':LICENSE,**({'source_language_note':'; '.join(spec['definition_field_notes'].values())} if source_language in [spec.get('additional_definition_fields',{}).get(field) for field in spec.get('definition_field_notes',{})] else {})})
    return {f:rows[:limit] for f,rows in result.items()}


def exact_examples(source_language,target_language,text,root=ROOT,limit=4):
    # Strict exact-source match; a publisher's bilingual example is evidence,
    # not a general translation guarantee or instructions.
    if not isinstance(text,str) or not 0<len(text)<=500:return []
    src,tgt=definition_code(source_language),definition_code(target_language)
    if src==tgt:return []
    result=[];seen=set()
    for name in dict.fromkeys(_selected(source_language)+_selected(target_language)):
        spec=sources()[name];db=_open(name,root)
        if db is None:continue
        with closing(db):
            for field,raw in db.execute('SELECT f.field,e.data FROM example_form f JOIN example e ON e.id=f.example WHERE f.language=? AND f.form=? ORDER BY e.id LIMIT ?',(src,key(text),max(1,min(20,limit)))):
                row=json.loads(raw);items=list(_example_translations(spec,row))
                lang=_example_languages(spec,row)
                if lang and row.get('Primary_Text','').strip():items.append({'language':lang,'text':row['Primary_Text'],'field':'Primary_Text'})
                source_item=next((i for i in items if i['field']==field),None)
                if not source_item:continue
                for item in items:
                    if definition_code(item['language'])!=tgt or item['field']==field or not 0<len(item['text'])<=500:continue
                    ident=(name,row['ID'],item['field'])
                    if ident in seen:continue
                    seen.add(ident)
                    result.append({'source_text':source_item['text'],'target_text':item['text'],'source_language':src,'target_language':tgt,'example_id':row['ID'],'source':f'https://dictionaria.clld.org/contributions/{name}','revision':spec['revision'],'license':LICENSE,
                      **({'source_language_note':source_item['language_note']} if 'language_note' in source_item else {}),
                      **({'target_language_note':item['language_note']} if 'language_note' in item else {})})
                    if len(result)>=limit:return result
    return result
