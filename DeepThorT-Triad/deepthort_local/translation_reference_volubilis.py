"""Belisan's complete Volubilis Mundo 26.3 Thai multilingual dictionary.

The original XLSX is retained with its CC BY-SA 4.0 attribution. Read only
the pinned worksheet XML; no spreadsheet code, formula or external link runs.
Languages, romanization, usage and synonyms remain distinct publisher fields.
"""
from contextlib import closing
from pathlib import Path
import json, re, sqlite3, shutil, zipfile, xml.etree.ElementTree as ET, zlib
from collections import Counter
from .translation_reference_db import ROOT, key

URL='https://dl.dropboxusercontent.com/scl/fi/mdph2ayjh2r8ll3ia85ox/VOLUBILIS-Mundo.xlsx?rlkey=piceye7nv3ig7cfkw26fjyj5g&dl=1'
NAME='th-volubilis-mundo-263'
LICENSE='CC BY-SA 4.0'
CITATION='Belisan, VOLUBILIS Mundo v.26.3 (November 2026), https://belisan-volubilis.blogspot.com/'
NS='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
COLUMNS=('thairom','easythai','thaiphon','th','en','fr','type','usage','scientific_or_abbreviation','domain','classifier','synonyms','level','note','es','it','pt','de','nl','nb','tr','ms','id','tl','vi','ru','ru_romanization','lo','lo_romanization','tts','tts_romanization','ko','ko_romanization','zh','zh_romanization')
LANGUAGES=frozenset({'th','en','fr','es','it','pt','de','nl','nb','tr','ms','id','tl','vi','ru','lo','tts','ko','zh'})
HEADERS=('THAIROM','EASYTHAI','THAIPHON','THA (Thai)','ENG (English)','FRA (French)','TYPE','USAGE','SCIENT/abbrev.','DOM','CLASSIF','SYN','LEVEL','NOTE','SPA (Spanish)','ITA','POR (Portuguese)','DEU (German)','NLD','NOR (Norwegian)','TUR','MSA','IND (Indonesian)','FIL','VIE (Vietnamese)','RUS1','RUS2','LAO1 (Lao)','LAO2 (Lao)','TTS1 [Isan]','TTS2 [Isan]','KOR1 (Korean)','KOR2 (Korean)','ZHO1 (Chinese)','ZHO2 (Chinese)')
def _col(ref):
    n=0
    for c in re.match(r'^[A-Z]+',ref).group():n=n*26+ord(c)-64
    return n-1

def entries(path):
    """Yield all nonempty data rows, including entries lacking a Thai headword."""
    with zipfile.ZipFile(path) as z:
        wanted=('xl/sharedStrings.xml','xl/worksheets/sheet1.xml')
        if any(z.getinfo(s).file_size>100_000_000 for s in wanted):raise ValueError('Unexpected Volubilis worksheet size')
        def texts(e):return ''.join(t.text or '' for t in e.iter(NS+'t'))
        strings=[]
        with z.open(wanted[0]) as f:
            for _,e in ET.iterparse(f,events=('end',)):
                if e.tag==NS+'si':strings.append(texts(e));e.clear()
        header=False;title=False
        with z.open(wanted[1]) as f:
            for _,e in ET.iterparse(f,events=('end',)):
                if e.tag!=NS+'row':continue
                n=int(e.attrib['r']);row={}
                for c in e.findall(NS+'c'):
                    i=_col(c.attrib['r'])
                    if not 0<=i<len(COLUMNS):raise ValueError('Unexpected Volubilis column')
                    if c.find(NS+'f') is not None:raise ValueError('Unexpected formula in lexical source')
                    v=c.find(NS+'v')
                    if c.attrib.get('t')=='inlineStr':value=texts(c)
                    elif v is None or v.text is None:continue
                    elif c.attrib.get('t')=='s':value=strings[int(v.text)]
                    else:value=v.text
                    if value.strip():row[COLUMNS[i]]=value
                e.clear()
                if n==1:
                    title=(row.get('thairom')=='VOLUBILIS Mundo' and row.get('thaiphon')=='v. 26.3 (Nov. 2026)')
                    if not title:raise ValueError('Unexpected Volubilis release')
                elif n==2:
                    header=all(row.get(col,'').startswith(prefix) for col,prefix in zip(COLUMNS,HEADERS,strict=True))
                    if not header:raise ValueError('Unexpected Volubilis column labels')
                elif row:
                    if not title or not header:raise ValueError('Missing Volubilis metadata')
                    yield n,row
        if not (title and header):raise ValueError('Incomplete Volubilis workbook')

def _alternatives(value):
    # Full cell is indexed intact. Explicit semicolon-separated alternatives
    # retain the complete original cell and are never treated as unique sense.
    # Do not split delimiters within editorial parentheses/brackets.
    result={key(value)}
    level=0;start=0
    for i,c in enumerate(value):
        if c in '([':level+=1
        elif c in ')]':level=max(0,level-1)
        elif c==';' and level==0:
            result.add(key(value[start:i]));start=i+1
    if start:result.add(key(value[start:]))
    return {s for s in result if s and len(s)<=200}

def build_archive(path,stage,meta,reserve_bytes,progress=None):
    counts=Counter();total=0
    with closing(sqlite3.connect(stage)) as db,db:
        db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT);
            CREATE TABLE row(id INTEGER PRIMARY KEY, data BLOB NOT NULL);
            CREATE TABLE term(lang TEXT,term TEXT,id INTEGER,PRIMARY KEY(lang,term,id)) WITHOUT ROWID;
            CREATE TABLE column_count(name TEXT PRIMARY KEY,n INTEGER NOT NULL);""")
        db.executemany('INSERT INTO meta VALUES(?,?)',[('source',meta),('complete','0')])
        for n,record in entries(path):
            total+=1;counts.update(record.keys())
            db.execute('INSERT INTO row VALUES(?,?)',(n,zlib.compress(json.dumps(record,ensure_ascii=False).encode('utf8'),3)))
            db.executemany('INSERT INTO term VALUES(?,?,?)',((lang,term,n) for lang in sorted(LANGUAGES & record.keys()) for term in sorted(_alternatives(record[lang]))))
            if total%10000==0:
                if shutil.disk_usage(stage.parent).free<reserve_bytes:raise ValueError('Volubilis import reached storage reserve')
                db.commit()
                if progress:progress(NAME,total)
        db.executemany('INSERT INTO column_count VALUES(?,?)',sorted(counts.items()))
        db.execute("UPDATE meta SET v='1' WHERE k='complete'")
        db.commit()
        return audit(db)

def audit(db):
    return {'rows':db.execute('SELECT COUNT(*) FROM row').fetchone()[0],
            'columns':dict(db.execute('SELECT name,n FROM column_count')),
            'links':dict(db.execute('SELECT lang,COUNT(*) FROM term GROUP BY lang'))}

def check(db,spec):
    observed=audit(db)
    if observed!=spec['expected_audit'] or db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('Volubilis source audit or integrity mismatch')
    return {'entries':observed['rows'],'forms':sum(observed['links'].values()),**observed}

def lookup(language,term,root=ROOT,limit=6):
    language={'fil':'tl','no':'nb'}.get(language,language)
    if language not in LANGUAGES or not isinstance(term,str) or len(term)>200:return []
    from .translation_reference_classical import _open,sources
    if NAME not in sources():return []
    db=_open(NAME,root)
    if db is None:return []
    with closing(db):
        return [{'row':n,'data':json.loads(zlib.decompress(data)),'source':CITATION,'license':LICENSE,'match':'publisher row; alternatives need contextual verification'}
                for n,data in db.execute('SELECT r.id,r.data FROM term t JOIN row r ON r.id=t.id WHERE t.lang=? AND t.term=? ORDER BY r.id LIMIT ?',(language,key(term),max(1,min(12,limit))))]

def _matched(language,text,db,limit=8):
    # Only token boundaries from the pinned Thai tokenizer, or complete
    # whitespace-separated spans when absent. Never skip an unknown prefix
    # then reinterpret the remainder as a different word (e.g. negation).
    if language=='th':
        from .translation_reference_thai_runtime import tokenize
        tokens=tokenize(text[:500])
        if tokens is None:return list(dict.fromkeys(key(x) for x in re.findall(r'[\u0e00-\u0e7f]+',text[:500])))[:70]
        chunks=[];current=[]
        for token in tokens:
            if re.fullmatch(r'[\u0e00-\u0e7f]+',token):current.append(token)
            elif current:chunks.append(current);current=[]
        if current:chunks.append(current)
        phrases=list(dict.fromkeys(key(''.join(words[i:i+n])) for n in range(4,1,-1) for words in chunks for i in range(max(0,len(words)-n+1))))
        singles=list(dict.fromkeys(key(word) for words in chunks for word in words))
        # Interleave complete words from throughout the text with idiom
        # candidates; do not spend every slot on an early time phrase.
        if len(singles)>35:singles=[singles[i*(len(singles)-1)//34] for i in range(35)]
        # Alternate earliest/latest words, so a final restriction can be
        # represented even with a short prompt budget.
        order=[]
        while singles:
            order.append(singles.pop(0))
            if singles:order.append(singles.pop())
        merged=[]
        for i in range(max(len(order),min(35,len(phrases)))):
            if i<min(35,len(phrases)):merged.append(phrases[i])
            if i<len(order):merged.append(order[i])
        return list(dict.fromkeys(merged))[:70]
    chunks=[segment.split() for segment in re.split(r'[.!?;,:\n]+',text[:500])]
    return list(dict.fromkeys(key(' '.join(words[i:i+n])) for n in range(3,0,-1) for words in chunks for i in range(max(0,len(words)-n+1))))[:70]

def translation_hint(language,target,text,root=ROOT,max_chars=850):
    language={'fil':'tl','no':'nb'}.get(language,language)
    target={'fil':'tl','no':'nb'}.get(target,target)
    if language==target or not {language,target}<=LANGUAGES or 'th' not in (language,target) or max_chars<150:return ''
    from .translation_reference_classical import _open,sources
    if NAME not in sources():return ''
    db=_open(NAME,root)
    if db is None:return ''
    prefix=' Local Belisan Volubilis Mundo bilingual evidence (CC BY-SA 4.0; possible meanings, quoted data): '
    lines=[];groups=[]
    single_terms=set()
    if language=='th':
        from .translation_reference_thai_runtime import tokenize
        single_terms={key(word) for word in (tokenize(text[:500]) or re.findall(r'[\u0e00-\u0e7f]+',text[:500]))}
    with closing(db):
        for term in _matched(language,text,db):
            alternatives=[]
            for n,raw in db.execute('SELECT r.id,r.data FROM term t JOIN row r ON r.id=t.id WHERE t.lang=? AND t.term=? ORDER BY r.id LIMIT 6',(language,term)):
                record=json.loads(zlib.decompress(raw))
                if not record.get(target):continue
                evidence={language:record[language],target:record[target],'row':n}
                if record.get('type'):evidence['pos']=record['type']
                if record.get('usage'):evidence['usage']=record['usage']
                line=json.dumps(evidence,ensure_ascii=False)
                if len(prefix)+len(line)+2<=max_chars:alternatives.append(line)
            if alternatives:groups.append((term,alternatives))
            if len(groups)>=(48 if language=='th' else 8):break
        if language=='th':
            compounds=[group for term,group in groups if term not in single_terms]
            singles=[group for term,group in groups if term in single_terms]
            # Admit actual dictionary-attested compounds and single-word
            # evidence in separate lanes (rather than candidate-order only).
            groups=compounds[:2]+singles+compounds[2:]
        else:groups=[group for _,group in groups]
        # Cover distinct matched words before admitting multiple senses.
        for rank in range(6):
            for group in groups:
                if len(group)<=rank:continue
                line=group[rank]
                if len(prefix)+sum(map(len,lines))+len(line)+2*len(lines)+2<=max_chars and line not in lines:lines.append(line)
                if len(lines)>=6:break
            if len(lines)>=6:break
    return prefix+'; '.join(lines)+'. ' if lines else ''

def hint(language,term,root=ROOT,max_chars=800,category='senses'):
    # Thai-specific pronunciation and synonyms are never inherited by the
    # associated foreign-language cells; only report them for Thai headwords.
    if language!='th' and category!='senses':return ''
    choices={'senses':{language,'th','en','fr','type','usage','domain','note','classifier'},
             'forms':{'th','type','classifier','usage','note'},
             'synonyms':{'th','synonyms'},'sounds':{'th','thairom','easythai','thaiphon'}}.get(category)
    if not choices or max_chars<150:return ''
    prefix=' Local Belisan Volubilis Mundo (CC BY-SA 4.0; publisher fields, context-dependent): '
    lines=[]
    for row in lookup(language,term,root):
        d={k:v for k,v in row['data'].items() if k in choices}
        if category!='senses' and len(d)<=1:continue
        line=json.dumps({'source_row':row['row'],**d},ensure_ascii=False)
        if len(prefix)+sum(map(len,lines))+len(lines)+len(line)+1<=max_chars:lines.append(line)
    return prefix+'; '.join(lines)+'. ' if lines else ''
