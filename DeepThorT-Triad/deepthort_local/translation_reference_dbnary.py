"""Lossless local DBnary OntoLex snapshots, including exolexica.

Each compressed Turtle source is retained and pinned. A streaming Oxigraph Turtle parser keeps prefix and blank-node state
for the entire file. Unreviewed malformed RDF aborts the index; pinned publisher validation defects are recorded. Store every RDF statement, including metadata and empty categories,
not just a sample of English glosses. Links are directional and source-scoped.
"""
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import bz2,io,json,re,shutil,sqlite3,zlib
from .translation_reference_db import ROOT,key

BASE='https://kaiko.getalp.org/about-dbnary/ontolex/'
DATE='20260601'
LICENSE='CC BY-SA 4.0'
CITATION='Gilles Sérasset, DBnary OntoLex 20260601; derived from Wiktionary contributors; https://doi.org/10.5281/zenodo.21496349'
CODES=frozenset('bg ca cs da de el en es et fi fr ga id it ja ku la lt mg nl no pl pt ru sh sv tr zh'.split())
D='http://kaiko.getalp.org/dbnary#'
O='http://www.w3.org/ns/lemon/ontolex#'
R='http://www.w3.org/1999/02/22-rdf-syntax-ns#'
S='http://www.w3.org/2004/02/skos/core#'
L='http://www.w3.org/ns/lemon/lime#'
I='http://www.lexinfo.net/ontology/2.0/lexinfo#'
LABEL='http://www.w3.org/2000/01/rdf-schema#label'
LANG='http://purl.org/dc/terms/language'
LEXVO='http://lexvo.org/id/iso639-3/'
LEXICAL={O+x for x in ('LexicalEntry','Word','MultiWordExpression','Affix','Component')}
INVERSE={O+x for x in ('canonicalForm','otherForm','lexicalForm','sense','isSenseOf')}|{D+x for x in ('describes','isTranslationOf','gloss')}|{S+x for x in ('definition','example')}
SEARCH={LABEL,O+'writtenRep',D+'writtenForm'}
CODE3=dict(zip('bg ca cs da de el en es et fi fr ga id it ja ku la lt mg nl no pl pt ru sh sv tr zh'.split(),'bul cat ces dan deu ell eng spa est fin fra gle ind ita jpn kur lat lit mlg nld nor pol por rus hbs swe tur zho'.split(),strict=True))
CODE2={v:k for k,v in CODE3.items()}
# Explicit ISO 639-2/1 code pairs, Library of Congress, https://www.loc.gov/standards/iso639-2/ISO-639-2_utf-8.txt
ALIASES={'aar': 'aa', 'abk': 'ab', 'afr': 'af', 'aka': 'ak', 'alb': 'sq', 'amh': 'am', 'ara': 'ar', 'arg': 'an', 'arm': 'hy', 'asm': 'as', 'ava': 'av', 'ave': 'ae', 'aym': 'ay', 'aze': 'az', 'bak': 'ba', 'bam': 'bm', 'baq': 'eu', 'bel': 'be', 'ben': 'bn', 'bis': 'bi', 'bod': 'bo', 'bos': 'bs', 'bre': 'br', 'bul': 'bg', 'bur': 'my', 'cat': 'ca', 'ces': 'cs', 'cha': 'ch', 'che': 'ce', 'chi': 'zh', 'chu': 'cu', 'chv': 'cv', 'cor': 'kw', 'cos': 'co', 'cre': 'cr', 'cym': 'cy', 'cze': 'cs', 'dan': 'da', 'deu': 'de', 'div': 'dv', 'dut': 'nl', 'dzo': 'dz', 'ell': 'el', 'eng': 'en', 'epo': 'eo', 'est': 'et', 'eus': 'eu', 'ewe': 'ee', 'fao': 'fo', 'fas': 'fa', 'fij': 'fj', 'fin': 'fi', 'fra': 'fr', 'fre': 'fr', 'fry': 'fy', 'ful': 'ff', 'geo': 'ka', 'ger': 'de', 'gla': 'gd', 'gle': 'ga', 'glg': 'gl', 'glv': 'gv', 'gre': 'el', 'grn': 'gn', 'guj': 'gu', 'hat': 'ht', 'hau': 'ha', 'heb': 'he', 'her': 'hz', 'hin': 'hi', 'hmo': 'ho', 'hrv': 'hr', 'hun': 'hu', 'hye': 'hy', 'ibo': 'ig', 'ice': 'is', 'ido': 'io', 'iii': 'ii', 'iku': 'iu', 'ile': 'ie', 'ina': 'ia', 'ind': 'id', 'ipk': 'ik', 'isl': 'is', 'ita': 'it', 'jav': 'jv', 'jpn': 'ja', 'kal': 'kl', 'kan': 'kn', 'kas': 'ks', 'kat': 'ka', 'kau': 'kr', 'kaz': 'kk', 'khm': 'km', 'kik': 'ki', 'kin': 'rw', 'kir': 'ky', 'kom': 'kv', 'kon': 'kg', 'kor': 'ko', 'kua': 'kj', 'kur': 'ku', 'lao': 'lo', 'lat': 'la', 'lav': 'lv', 'lim': 'li', 'lin': 'ln', 'lit': 'lt', 'ltz': 'lb', 'lub': 'lu', 'lug': 'lg', 'mac': 'mk', 'mah': 'mh', 'mal': 'ml', 'mao': 'mi', 'mar': 'mr', 'may': 'ms', 'mkd': 'mk', 'mlg': 'mg', 'mlt': 'mt', 'mon': 'mn', 'mri': 'mi', 'msa': 'ms', 'mya': 'my', 'nau': 'na', 'nav': 'nv', 'nbl': 'nr', 'nde': 'nd', 'ndo': 'ng', 'nep': 'ne', 'nld': 'nl', 'nno': 'nn', 'nob': 'nb', 'nor': 'no', 'nya': 'ny', 'oci': 'oc', 'oji': 'oj', 'ori': 'or', 'orm': 'om', 'oss': 'os', 'pan': 'pa', 'per': 'fa', 'pli': 'pi', 'pol': 'pl', 'por': 'pt', 'pus': 'ps', 'que': 'qu', 'roh': 'rm', 'ron': 'ro', 'rum': 'ro', 'run': 'rn', 'rus': 'ru', 'sag': 'sg', 'san': 'sa', 'sin': 'si', 'slk': 'sk', 'slo': 'sk', 'slv': 'sl', 'sme': 'se', 'smo': 'sm', 'sna': 'sn', 'snd': 'sd', 'som': 'so', 'sot': 'st', 'spa': 'es', 'sqi': 'sq', 'srd': 'sc', 'srp': 'sr', 'ssw': 'ss', 'sun': 'su', 'swa': 'sw', 'swe': 'sv', 'tah': 'ty', 'tam': 'ta', 'tat': 'tt', 'tel': 'te', 'tgk': 'tg', 'tgl': 'tl', 'tha': 'th', 'tib': 'bo', 'tir': 'ti', 'ton': 'to', 'tsn': 'tn', 'tso': 'ts', 'tuk': 'tk', 'tur': 'tr', 'twi': 'tw', 'uig': 'ug', 'ukr': 'uk', 'urd': 'ur', 'uzb': 'uz', 'ven': 've', 'vie': 'vi', 'vol': 'vo', 'wel': 'cy', 'wln': 'wa', 'wol': 'wo', 'xho': 'xh', 'yid': 'yi', 'yor': 'yo', 'zha': 'za', 'zho': 'zh', 'zul': 'zu', 'iw': 'he', 'in': 'id', 'ji': 'yi'}
# Standard Swahili (ISO 639-3 swh) is the reference language of the ordinary sw request;
# other Swahili macrolanguage members keep their separate codes.
ALIASES['swh']='sw'
def code(v):return ALIASES.get(v,CODE2.get(v,v))

def verify_runtime():
    import pyoxigraph
    if pyoxigraph.__version__!='0.5.14':raise ValueError('DBnary parser version mismatch')
    return pyoxigraph.__version__
def source_url(edition,filename):
    if edition not in CODES or not re.fullmatch(edition+r'_dbnary_(?:ontolex|exolex_ontolex|morphology|etymology|enhancement|statistics|lime|exolex_lime)_'+DATE+r'\.ttl\.bz2',filename):raise ValueError('Unknown DBnary source')
    return BASE+edition+'/'+filename

def remaining_storage(spec,base):
    """Conservative *additional* bytes for this exact edition's downloads and index."""
    from .translation_reference_db import linked
    base=Path(base)
    def allocated(path,ceiling):
        try:
            return min(path.stat().st_size,ceiling) if path.is_file() and not linked(path) else 0
        except OSError:return 0
    missing=sum(info['bytes']-allocated(base/name,info['bytes']) for name,info in spec['files'].items())
    index=max(0,spec.get('index_bytes_estimate',0)-allocated(base/'reference.sqlite.part',spec.get('index_bytes_estimate',0)))
    return missing+index

def _packed(obj):return zlib.compress(json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode(),1)
def _unpack(data):return json.loads(zlib.decompress(data))

# Some publisher etymology label objects use a comma-separated
# multi-language tag, which is not Turtle syntax. Preserve the exact
# original compressed file and represent that ambiguous tag as a private-use
# language tag solely in the parser stream. Never attribute it to one language.
_LABEL_START=re.compile(rb'^\s*rdfs:label\s+')
_LABEL_LITERAL=re.compile(rb'"(?:[^"\\]|\\.)*"(?:@([A-Za-z0-9-]+(?:[ \t]*,[ \t]*[A-Za-z0-9-]+)*))?')
class _PublisherLabelStream(io.RawIOBase):
    def __init__(self,source):
        self.source=source;self.pending=b''
    def readable(self):return True
    def readinto(self,buffer):
        while not self.pending:
            line=self.source.readline()
            if not line:return 0
            if _LABEL_START.match(line):
                def repair(m):
                    tag=m.group(1)
                    if tag is None or b',' not in tag:return m.group()
                    # Hex chunks retain case, punctuation and exact language tag.
                    encoded=tag.hex().encode()
                    token=b'und-x-dbntag-'+b'-'.join(encoded[i:i+8] for i in range(0,len(encoded),8))
                    return m.group()[:m.start(1)-m.start()]+token
                line=_LABEL_LITERAL.sub(repair,line)
            self.pending=line
        n=min(len(buffer),len(self.pending));buffer[:n]=self.pending[:n];self.pending=self.pending[n:];return n

def _parse(path,allow_invalid_iri=False,repair_compound_tags=False):
    """Read every RDF statement; publisher defects handled only by pinned manifest."""
    from pyoxigraph import parse,RdfFormat
    batch=[]
    with bz2.open(path,'rb') as original:
        stream=io.BufferedReader(_PublisherLabelStream(original),buffer_size=128*1024) if repair_compound_tags else original
        for q in parse(input=stream,format=RdfFormat.TURTLE,
                       base_iri=source_url(path.name.split('_')[0],path.name),
                       without_named_graphs=True,lenient=allow_invalid_iri):
            batch.append((q.subject,q.predicate,q.object))
            if len(batch)>=32768:
                yield batch;batch=[]
        if batch:yield batch

def _node_id(node,filename):
    from pyoxigraph import BlankNode
    return '_:'+filename+':'+node.value if isinstance(node,BlankNode) else node.value
def _property(obj,filename):
    from pyoxigraph import Literal,BlankNode
    if isinstance(obj,Literal):
        language=obj.language or ''
        if language.startswith('und-x-dbntag-'):
            try:
                original=bytes.fromhex(language.removeprefix('und-x-dbntag-').replace('-','')).decode('ascii')
                if ',' in original:language=original
            except (ValueError,UnicodeDecodeError):pass
        return ['literal',obj.value,language,obj.datatype.value]
    return ['blank' if isinstance(obj,BlankNode) else 'uri',_node_id(obj,filename)]

def build_archive(paths,stage,meta,reserve_bytes,progress=None,invalid_iri_files=(),repair_compound_tag_files=()):
    paths=sorted(paths);resume=stage.exists();total=0
    with closing(sqlite3.connect(stage)) as db,db:
        if not resume:
            db.executescript('''CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT);
          CREATE TABLE source_file(id INTEGER PRIMARY KEY,name TEXT UNIQUE);
          CREATE TABLE payload(id INTEGER PRIMARY KEY,data BLOB);
          CREATE TABLE node(id INTEGER PRIMARY KEY,file INTEGER,subject TEXT,payload INTEGER,slot INTEGER);
          CREATE TABLE term(lang TEXT,word TEXT,node INTEGER,PRIMARY KEY(lang,word,node)) WITHOUT ROWID;
          CREATE TABLE inverse(predicate TEXT,target TEXT,node INTEGER,PRIMARY KEY(target,predicate,node)) WITHOUT ROWID;
          CREATE TABLE translation_target(lang TEXT,subject TEXT,PRIMARY KEY(lang,subject)) WITHOUT ROWID;
          CREATE TABLE file_audit(file TEXT PRIMARY KEY,statements INTEGER,nodes INTEGER,types TEXT);''')
            db.executemany('INSERT INTO meta VALUES(?,?)',[('source',meta),('complete','0')])
            db.commit()
        saved=dict(db.execute('SELECT k,v FROM meta'))
        if saved.get('source')!=meta or saved.get('complete') not in {'0','1'}:raise ValueError('DBnary partial index source differs')
        done={row[0] for row in db.execute('SELECT file FROM file_audit')}
        if not done<=set(p.name for p in paths) or done!={row[0] for row in db.execute('SELECT name FROM source_file')}:raise ValueError('DBnary partial index checkpoint mismatch')
        total=db.execute('SELECT COALESCE(SUM(nodes),0) FROM file_audit').fetchone()[0]
        if saved['complete']=='1':
            if done!={p.name for p in paths}:raise ValueError('DBnary completed index missing source')
            return audit(db)
        for path in paths:
            if path.name in done:continue
            n=0;n_nodes=0;types=Counter()
            fid=db.execute('INSERT INTO source_file(name) VALUES(?)',(path.name,)).lastrowid
            for triples in _parse(path,path.name in invalid_iri_files,path.name in repair_compound_tag_files):
                groups=defaultdict(list);n+=len(triples)
                for s,p,o in triples:
                    groups[_node_id(s,path.name)].append((p.value,_property(o,path.name)))
                entries=list(groups.items())
                for offset in range(0,len(entries),256):
                    block=entries[offset:offset+256]
                    payload=db.execute('INSERT INTO payload(data) VALUES(?)',(_packed([p for _,p in block]),)).lastrowid
                    for slot,(subject,props) in enumerate(block):
                        n_nodes+=1;total+=1
                        node=db.execute('INSERT INTO node(file,subject,payload,slot) VALUES(?,?,?,?)',(fid,subject,payload,slot)).lastrowid
                        labels=set();links=set();fallback=''
                        for p,o in props:
                            if p==L+'language' and o[0]=='literal':fallback=code(o[1])
                            if p==LANG and o[0]=='uri' and o[1].startswith(LEXVO):fallback=code(o[1][len(LEXVO):])
                        for p,o in props:
                            if p==R+'type' and o[0]=='uri':types[o[1]]+=1
                            if p==D+'targetLanguage' and o[0]=='uri' and o[1].startswith(LEXVO):
                                db.execute('INSERT OR IGNORE INTO translation_target VALUES(?,?)',(code(o[1][len(LEXVO):]),subject))
                            if p in SEARCH and o[0]=='literal' and 0<len(o[1])<=200:
                                lang=code(o[2]) if o[2] else fallback
                                if lang and ',' not in lang and key(o[1]):labels.add((lang,key(o[1]),node))
                            if p in INVERSE and o[0] in {'blank','uri'}:links.add((p,o[1],node))
                        db.executemany('INSERT INTO term VALUES(?,?,?)',sorted(labels))
                        db.executemany('INSERT INTO inverse VALUES(?,?,?)',sorted(links))
                if total//10000!=(total-len(groups))//10000:
                    if shutil.disk_usage(stage.parent).free<reserve_bytes+128*1024**2:raise ValueError('DBnary storage reserve')
                    if progress:progress(path.name,total)
            db.execute('INSERT INTO file_audit VALUES(?,?,?,?)',(path.name,n,n_nodes,json.dumps(types,sort_keys=True)))
            # Entire source-file transaction is atomic, retaining completed source files if interrupted.
            db.commit()
        if shutil.disk_usage(stage.parent).free<reserve_bytes+stage.stat().st_size:raise ValueError('DBnary index workspace')
        db.execute('CREATE INDEX IF NOT EXISTS node_subject ON node(subject)');db.commit()
        db.execute("UPDATE meta SET v='1' WHERE k='complete'")
        db.commit()
        return audit(db)

def audit(db):
    return {'files':{f:{'statements':n,'nodes':nodes,'types':json.loads(t)} for f,n,nodes,t in db.execute('SELECT file,statements,nodes,types FROM file_audit')},
            'nodes':db.execute('SELECT COUNT(*) FROM node').fetchone()[0],
            'forms':dict(db.execute('SELECT lang,COUNT(*) FROM term GROUP BY lang')),
            'links':db.execute('SELECT COUNT(*) FROM inverse').fetchone()[0]}

def check(db,spec):
    observed=audit(db)
    if set(observed['files'])!=set(spec['files']) or observed['nodes']!=sum(v['nodes'] for v in observed['files'].values()):raise ValueError('DBnary missing source file or node')
    if 'expected_source_audit' in spec and observed['files']!=spec['expected_source_audit']:raise ValueError('DBnary full source statement audit mismatch')
    if 'expected_audit' in spec and observed!=spec['expected_audit']:raise ValueError('DBnary audit mismatch')
    if db.execute('PRAGMA quick_check').fetchone()[0]!='ok':raise ValueError('DBnary index integrity')
    return {'entries':observed['nodes'],'forms':sum(observed['forms'].values()),'source_audit':observed}

def _props(db,subject):
    # Same exact URI can occur in morphology/enhancement/core. Keep provenance
    # per statement, never combine different entries by similar spelling.
    return [(f,p,o) for f,raw,slot in db.execute('SELECT f.name,b.data,n.slot FROM node n JOIN source_file f ON f.id=n.file JOIN payload b ON b.id=n.payload WHERE n.subject=? ORDER BY n.id',(subject,)) for p,o in _unpack(raw)[slot]]

def _values(props,properties):
    return [(f,p,o) for f,p,o in props if p in properties]

def _inbound(db,subject,predicates):
    marks=','.join('?'*len(predicates))
    return list(dict.fromkeys(row[0] for row in db.execute(f'SELECT n.subject FROM inverse i JOIN node n ON n.id=i.node WHERE i.target=? AND i.predicate IN ({marks}) ORDER BY n.id LIMIT 64',(subject,*sorted(predicates)))))

def _entry_ids(db,language,term,etymology=False):
    seen=set()
    for (subject,) in db.execute('SELECT DISTINCT n.subject FROM term t JOIN node n ON n.id=t.node WHERE t.lang=? AND t.word=? ORDER BY n.id LIMIT 60',(code(language),key(term))):
        props=_props(db,subject)
        types={o[1] for _,p,o in props if p==R+'type'}
        if types&LEXICAL or (etymology and any(t.endswith('#EtymologyEntry') for t in types)):ids=[subject]
        elif O+'Form' in types:ids=_inbound(db,subject,{O+'canonicalForm',O+'otherForm',O+'lexicalForm'})
        else:continue # translation target text is not a source-language entry
        for ident in ids:
            if ident in seen:continue
            seen.add(ident)
            yield ident

def _catalogue(root,source,target=None,all_editions=False):
    from .translation_reference_classical import sources,_open
    # Native edition, target edition and English exolexicas first. A general
    # lexical query can search all installed editions for low-resource words.
    editions=list(dict.fromkeys([code(source),code(target) if target else '', 'en']))
    if 'nb' in editions or 'nn' in editions:editions.append('no')
    if all_editions:editions.extend(sorted(CODES-set(editions)))
    items=sources()
    for ed in editions:
        name='dbnary-'+ed+'-'+DATE
        if name not in items:continue
        db=_open(name,root,items[name])
        if db is None:continue
        # Primary-key probes avoid repeatedly scanning unrelated editions for
        # low-resource languages on slower local disks.
        if db.execute('SELECT 1 FROM term WHERE lang=? LIMIT 1',(code(source),)).fetchone() is None:
            db.close();continue
        if target and db.execute('SELECT 1 FROM translation_target WHERE lang=? LIMIT 1',(code(target),)).fetchone() is None:
            db.close();continue
        yield ed,db

def _records(db,edition,language,term,limit,category,target):
    out=[]
    for ident in _entry_ids(db,language,term,category=='etymology_text'):
        props=_props(db,ident);record={'entry':ident,'edition':edition,'source':CITATION}
        record['lexical']=[(p,o) for _,p,o in _values(props,{LABEL,I+'partOfSpeech',D+'partOfSpeech',L+'language',LANG})]
        forms=list(dict.fromkeys(o[1] for predicate in (O+'canonicalForm',O+'otherForm',O+'lexicalForm') for _,p,o in _values(props,{predicate}) if o[0]!='literal'))
        matched_forms={row[0] for row in db.execute('SELECT DISTINCT n.subject FROM term t JOIN node n ON n.id=t.node WHERE t.lang=? AND t.word=?',(language,key(term)))}
        forms.sort(key=lambda f: f not in matched_forms)
        senses=[o[1] for _,p,o in _values(props,{O+'sense'}) if o[0]!='literal']
        if not target and category in {'sounds','forms','senses'}:
            record['forms']=[{'id':f,'properties':[(p,o) for _,p,o in _props(db,f) if p.startswith(I) or p in {O+'writtenRep',O+'phoneticRep'}]} for f in forms[:12]]
        if category=='senses':
            record['senses']=[]
            for s in senses[:8] if not target else []:
                for _,p,o in _props(db,s):
                    if p in {S+'definition',S+'example'}:
                        record['senses'].append({'sense':s,'kind':p,'data':[(q,x) for _,q,x in _props(db,o[1])] if o[0]!='literal' else [('',o)]})
            if target:
                record['translations']=[]
                candidates=list(dict.fromkeys(t[0] for s in [ident,*senses[:12]] for t in db.execute('SELECT DISTINCT n.subject FROM inverse i JOIN node n ON n.id=i.node JOIN translation_target t ON t.subject=n.subject WHERE i.target=? AND i.predicate=? AND t.lang=? ORDER BY n.id LIMIT 24',(s,D+'isTranslationOf',target))))
                for t in candidates:
                    tp=_props(db,t)
                    if not any(p==D+'targetLanguage' and o[0]=='uri' and o[1].startswith(LEXVO) and code(o[1][len(LEXVO):])==target for _,p,o in tp):continue
                    record['translations'].append({'id':t,'properties':[(p,o) for _,p,o in _values(tp,{D+'writtenForm',D+'isTranslationOf',D+'gloss',D+'usage',D+'targetLanguage'})]})
                    if len(record['translations'])>=6:break
                if not record['translations']:continue
        if category in {'synonyms','antonyms','etymology_text'}:
            rels={D+category.rstrip('s')} if category!='etymology_text' else set()
            start=[ident,*senses[:8],*_inbound(db,ident,{D+'describes'})]
            if category=='etymology_text':
                # The publisher's etymology graph can link a lexical entry to
                # multiple homograph-specific historical chains. Retain
                # explicit labels, direction and identifiers; never assert
                # that a generic related-to edge means descent or derivation.
                todo=list(dict.fromkeys(start));seen=set();record['relations']=[]
                while todo and len(seen)<20:
                    subject=todo.pop(0)
                    if subject in seen:continue
                    seen.add(subject)
                    for _,p,o in _props(db,subject):
                        if 'etymolog' in p.lower() and o[0]!='literal':
                            linked=_props(db,o[1])
                            labels=[x for _,q,x in linked if q==LABEL and x[0]=='literal']
                            record['relations'].append((p,{'from':subject,'to':o,'labels':labels}))
                            todo.append(o[1])
                        elif 'etymolog' in p.lower():
                            record['relations'].append((p,{'from':subject,'value':o}))
            else:
                record['relations']=[(p,o) for subject in start for _,p,o in _props(db,subject) if p in rels]
            if not record['relations']:continue
        if category=='sounds' and not any(p==O+'phoneticRep' for row in record.get('forms',[]) for p,o in row['properties']):continue
        if category=='forms' and not record.get('forms'):continue
        if category=='senses' and not target and not record.get('senses'):continue
        out.append(record)
        if len(out)>=limit:break
    return out

def lookup(language,term,root=ROOT,limit=6,category='senses',target=None):
    if not isinstance(term,str) or not term.strip() or len(term)>200:return []
    language=code(language);target=code(target) if target else None
    results=[]
    for edition,db in _catalogue(root,language,target,all_editions=True):
        with closing(db):
            results.extend(_records(db,edition,language,term,limit-len(results),category,target))
            if len(results)>=limit:break
    return results

def _compact(value):
    if isinstance(value,list):return [_compact(x) for x in value]
    if isinstance(value,tuple):return [_compact(x) for x in value]
    if isinstance(value,dict):return {k:_compact(v) for k,v in value.items() if k!='source'}
    if isinstance(value,str):
        for uri,prefix in ((O,'ontolex:'),(D,'dbnary:'),(I,'lexinfo:'),(R,'rdf:'),(S,'skos:'),(L,'lime:'),(LEXVO,'iso:')):
            if value.startswith(uri):return prefix+value[len(uri):]
    return value

def hint(language,term,root=ROOT,max_chars=1000,category='senses'):
    if max_chars<200 or category not in {'senses','forms','sounds','synonyms','antonyms','etymology_text'}:return ''
    prefix=' Local DBnary OntoLex evidence (CC BY-SA 4.0; source senses and alternatives, not a translation guarantee): '
    parts=[]
    for r in lookup(language,term,root,limit=4,category=category):
        data={'edition':r['edition'],'entry':r['entry']}
        if category=='senses':
            data['definitions']=[o[1] for item in r.get('senses',[]) if item['kind']==S+'definition' for p,o in item['data'] if o[0]=='literal' and (p==R+'value' or not p)][:4]
            data['pos']=[_compact(o[1]) for p,o in r.get('lexical',[]) if p in {D+'partOfSpeech',I+'partOfSpeech'}]
        elif category in {'forms','sounds'}:
            properties={O+'phoneticRep'} if category=='sounds' else {O+'writtenRep'}
            data['forms']=[{'value':o[1],'language':o[2] if o[0]=='literal' else '',
                            'grammar':[_compact([p2,o2]) for p2,o2 in row['properties'] if p2.startswith(I)]}
                           for row in r.get('forms',[]) for p,o in row['properties'] if p in properties][:5]
            if not data['forms']:continue
        else:
            data['relationships']=[]
            for relation in r.get('relations',[])[:5]:
                candidate=_compact(relation)
                data['relationships'].append(candidate)
                if len(json.dumps(data,ensure_ascii=False,separators=(',',':')))>max_chars-len(prefix)-100:
                    data['relationships'].pop()
                    break
            if not data['relationships']:continue
        line=json.dumps(data,ensure_ascii=False,separators=(',',':'))
        if len(prefix)+sum(map(len,parts))+2*len(parts)+len(line)+2<=max_chars:parts.append(line)
    return prefix+'; '.join(parts)+'. ' if parts else ''

def _balanced_terms(phrases,words,limit):
    # Avoid letting earlier bigrams exhaust the budget before any single
    # words, or systematically omitting the final clause of longer units.
    def spaced(items,n):
        items=list(dict.fromkeys(items))
        if len(items)<=n:return items
        return [items[i*(len(items)-1)//(n-1)] for i in range(n)] if n>1 else items[:n]
    selected=spaced(phrases,limit//2)+spaced(words,limit//2)
    return list(dict.fromkeys(selected))[:limit]

def _candidate_terms(language,text):
    # Search only exact, attested candidate forms. These are retrieval spans,
    # not an assertion of word boundaries or the intended contextual sense.
    text=text[:500]
    if language=='th':
        from .translation_reference_thai_runtime import tokenize
        tokens=tokenize(text)
        if tokens:
            lexical=lambda w: bool(w.strip()) and any(c.isalpha() for c in w)
            words=[w for w in tokens if lexical(w)]
            pairs=[''.join(tokens[i:i+2]) for i in range(len(tokens)-1) if lexical(tokens[i]) and lexical(tokens[i+1])]
            return _balanced_terms(pairs,words,24)
        return list(dict.fromkeys(re.findall(r'[\u0e00-\u0e7f]+',text)))[:24]
    if language in {'zh','ja','cmn','yue','wuu','gan','nan','hak'}:
        spans=re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\U00020000-\U000323af]+",text)
        if spans:
            terms=[]
            for span in spans:
                for i in range(min(len(span),8)):
                    terms.extend(span[i:i+n] for n in (3,2,1) if i+n<=len(span))
            return list(dict.fromkeys(terms))[:24]
    segments=[re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*",segment)
              for segment in re.split(r"[.!?;,:\n]+",text)]
    return _balanced_terms((' '.join(seg[i:i+2]) for seg in segments for i in range(len(seg)-1)),(w for seg in segments for w in seg),24)

def translation_hint(language,target,text,root=ROOT,max_chars=850):
    if not target or code(target)==code(language) or max_chars<180:return ''
    prefix=' Local DBnary explicit directional alternatives (CC BY-SA 4.0; sense may vary): '
    lines=[]
    terms=_candidate_terms(code(language),text)
    done=set();language=code(language);target=code(target)
    for edition,db in _catalogue(root,language,target,all_editions=True):
        with closing(db):
            for term in terms:
                if term in done:continue
                rows=_records(db,edition,language,term,2,'senses',target)
                if rows:done.add(term)
                for r in rows:
                    for t in r.get('translations',[]):
                        props=t['properties']
                        written=[o[1] for p,o in props if p==D+'writtenForm' and o[0]=='literal']
                        if not written:continue
                        line=json.dumps({'source':term,'alternatives':written,'edition':r['edition'],'sense_source':r['entry'],'translation_source':t['id']},ensure_ascii=False,separators=(',',':'))
                        if line not in lines and len(prefix)+sum(map(len,lines))+2*len(lines)+len(line)+2<=max_chars:lines.append(line)
                        if len(lines)>=4:return prefix+'; '.join(lines)+'. '
        if lines and len(prefix)+sum(map(len,lines))+2*len(lines)>max_chars-180:break
    return prefix+'; '.join(lines)+'. ' if lines else ''
