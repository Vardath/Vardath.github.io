"""Pinned local POS/morphology evidence for translation, not a translation oracle."""
from pathlib import Path,PurePosixPath
from hashlib import sha256
from importlib.metadata import version
import json,tempfile,zipfile,unicodedata

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=json.loads(Path(__file__).with_name('modern_morphology_manifest.json').read_text('utf8'))
RUNTIME='3.8.15'
PACK='modern-morphology'
CHINESE_DEPS={'spacy-pkuseg':'1.0.1','pypinyin':'0.55.0'}
JANOME={'name':'Janome','version':'0.5.0','wheel_sha256':'d098670394a77881ce2f6b7d696c0ea5ff74c0c8cf74a8a882159ec82c0e6dc7','license':'Apache-2.0 with bundled MeCab-IPADIC notices','model':'Janome-0.5.0-MeCab-IPADIC'}
MANIFEST_SHA256=sha256(json.dumps({'spacy':MANIFEST,'japanese':JANOME},sort_keys=True,separators=(',',':')).encode()).hexdigest()
TOTAL_BYTES=sum(i['bytes'] for row in MANIFEST.values() for i in row['files'].values())
TOTAL_ARCHIVES=sum(row['archive_bytes'] for row in MANIFEST.values())

def _sha(p):
    with p.open('rb') as f:return __import__('hashlib').file_digest(f,'sha256').hexdigest()

def _linked(p):
    from deepthort_local.source_security import linked
    return linked(p)

def verify(base,code):
    row=MANIFEST[code];base=Path(base);p=base/PACK/code
    if any(_linked(d) for d in (base,base/PACK,p)) or not p.is_dir() or p.resolve().parent!= (base/PACK).resolve():raise ValueError('Unsafe or missing grammar pack')
    actual=set()
    for f in p.rglob('*'):
        if _linked(f):raise ValueError('Linked grammar model path')
        if f.is_file():
            if f.stat().st_nlink!=1:raise ValueError('Linked grammar model file')
            name=f.relative_to(p).as_posix();actual.add(name)
            check=row['files'].get(name)
            if not check or f.stat().st_size!=check['bytes'] or _sha(f)!=check['sha256']:raise ValueError('Grammar model file hash mismatch')
        elif not f.is_dir():raise ValueError('Invalid grammar model path')
    if actual!=set(row['files']):raise ValueError('Incomplete grammar model')
    return p

def extract_verified(wheel,base,code):
    """Extract reviewed data members only; no wheel code is imported or run."""
    row=MANIFEST[code];base=Path(base);wheel=Path(wheel)
    if _linked(wheel) or wheel.stat().st_size!=row['archive_bytes'] or _sha(wheel)!=row['archive_sha256']:raise ValueError('Grammar model archive hash mismatch')
    base.mkdir(exist_ok=True,parents=True)
    if _linked(base) or _linked(base.parent):raise ValueError('Unsafe grammar pack base')
    dest=base/PACK;dest.mkdir(exist_ok=True)
    if _linked(dest):raise ValueError('Unsafe grammar pack root')
    if (dest/code).exists():return verify(base,code)
    with tempfile.TemporaryDirectory(prefix='.grammar-data-',dir=dest) as tmp:
        p=Path(tmp)/code;p.mkdir()
        with zipfile.ZipFile(wheel) as z:
            for name,check in row['files'].items():
                rel=PurePosixPath(name)
                if rel.is_absolute() or any(x in ('..','.') for x in rel.parts):raise ValueError('Unsafe reviewed path')
                entry=z.getinfo(row['prefix']+name)
                if entry.is_dir() or entry.file_size!=check['bytes'] or (entry.external_attr>>16)&0o170000==0o120000:raise ValueError('Invalid archive data entry')
                data=z.read(entry)
                if sha256(data).hexdigest()!=check['sha256']:raise ValueError('Grammar member hash mismatch')
                out=p.joinpath(*rel.parts);out.parent.mkdir(parents=True,exist_ok=True)
                with out.open('xb') as f:f.write(data)
        if (dest/code).exists():raise ValueError('Grammar model destination appeared')
        p.rename(dest/code)
    return verify(base,code)

def japanese_tokens(source):
    # Pure Python dictionary/tagger in the explicitly approved private runtime.
    # Surface spans are source-bound; IPADIC has no dependency parse here.
    if version('Janome')!=JANOME['version']:raise ValueError('Pinned Japanese grammar dependency unavailable')
    from janome.tokenizer import Tokenizer
    rows=[]; cursor=0
    pos_map={'名詞':'NOUN','動詞':'VERB','形容詞':'ADJ','副詞':'ADV','助詞':'PART','助動詞':'AUX','記号':'PUNCT','接続詞':'CONJ','連体詞':'DET','感動詞':'INTJ','接頭詞':'PREFIX'}
    for t in Tokenizer().tokenize(source):
        start=source.find(t.surface,cursor)
        if start<0 or source[cursor:start].strip():raise ValueError('Japanese token source mismatch')
        cursor=start+len(t.surface)
        if t.surface.isspace():continue
        tags=t.part_of_speech.split(',')
        pos=pos_map.get(tags[0],'X');entity=''
        if len(tags)>2 and tags[1]=='固有名詞':
            pos='PROPN';entity={'人名':'PERSON','地域':'LOCATION','組織':'ORG'}.get(tags[2],'')
        if len(tags)>1 and tags[0]=='名詞' and tags[1]=='数':pos='NUM'
        features=[]
        if t.base_form=='ない':features.append('Negative')
        if t.base_form=='ん' and pos=='AUX':features.append('PossibleNegation')
        if t.base_form in ('ます','です','くださる'):features.append('Polite')
        if t.base_form=='た' and pos=='AUX':features.append('PastOrPerfective')
        if t.base_form=='ので' and pos=='PART':features.append('Causal')
        features+=[x for x in (t.infl_type,t.infl_form) if x!='*']
        rows.append({'text':t.surface,'start':start,'end':cursor,'pos':pos,'morph':'|'.join(features),
                     'entity':entity,'dep':'','head':start,'lemma':t.base_form if t.base_form!='*' else t.surface,
                     'romanization':t.reading if pos=='PROPN' and t.reading!='*' else ''})
    if not 1<=len(rows)<=250:raise ValueError('Japanese token evidence exceeds bound')
    return rows


def model_name(code):return JANOME['model'] if code=='ja' else MANIFEST[code]['model']


def analyze_local(base,code,source):
    if code not in (*MANIFEST,'ja') or not isinstance(source,str) or not 1<=len(source)<=420:raise ValueError('Unsupported grammar request')
    if code=='ja':
        if not (Path(base)/PACK).is_dir() or _linked(Path(base)/PACK):raise ValueError('Missing approved morphology pack')
        return {'source_language':code,'source_sha256':sha256(source.encode()).hexdigest(),'model':model_name(code),'manifest_sha256':MANIFEST_SHA256,'human_reviewed':False,'tokens':japanese_tokens(source)}
    if version('spacy')!=RUNTIME:raise ValueError('Pinned spaCy runtime unavailable')
    if code=='zh':verify_chinese_dependencies()
    import spacy
    spacy.require_cpu()
    nlp=spacy.load(verify(base,code),exclude=MANIFEST[code]['exclude'])
    doc=nlp(source)
    if len(doc)>250:raise ValueError('Grammar token evidence exceeds bound')
    # News-domain models sometimes label a capitalized imperative at the
    # beginning of a short instruction as a person's name. Probe only the
    # initial token's capitalization; the original token and tags stay in
    # the receipt. A root verb with its own direct object in the second parse
    # and no other finite verb in the original is stronger contextual
    # evidence than capitalization alone, but remains advisory.
    case_probe=None
    if code in ('es','fr','pt') and len(doc)>2:
        first=doc[0]; lower=first.text.lower()
        if (first.idx==0 and first.pos_=='PROPN' and first.dep_=='ROOT'
                and first.text!=lower and len(first.text)==len(lower)
                and not any(t.pos_ in ('VERB','AUX') and 'VerbForm=Fin' in str(t.morph) for t in doc[1:])):
            alternative=nlp(lower+source[len(first.text):])
            a=alternative[0] if len(alternative)>0 else None
            if (a is not None and a.text==lower and a.pos_=='VERB' and a.dep_=='ROOT' and not a.ent_type_
                    and any(t.dep_=='obj' and t.head==a for t in alternative[1:])):
                case_probe='initial-root-verb-with-object'
    tokens=[]
    for t in doc:
        if t.is_space:continue
        row={'text':t.text,'start':t.idx,'end':t.idx+len(t.text),'pos':t.pos_,'morph':str(t.morph),'entity':t.ent_type_,'dep':t.dep_,'head':t.head.idx,'lemma':t.lemma_}
        if code=='zh':
            # Source-derived pronunciation only: never substitute a name from
            # a dictionary or treat a polyphonic character as unambiguous.
            from pypinyin import lazy_pinyin,Style
            if t.ent_type_=='PERSON' or t.pos_=='PROPN':
                row['romanization']=' '.join(lazy_pinyin(t.text,style=Style.NORMAL))
            else:row['romanization']=''
        if case_probe and t.idx==0:row['case_probe']=case_probe
        tokens.append(row)
    return {'source_language':code,'source_sha256':sha256(source.encode()).hexdigest(),'model':MANIFEST[code]['model'],'manifest_sha256':MANIFEST_SHA256,'human_reviewed':False,'tokens':tokens}



def install_receipt(downloaded):
    return {'pair':PACK,'manifest_sha256':MANIFEST_SHA256,'license':'MIT, Apache-2.0 (Janome with IPADIC notices), Spanish GPL-3.0, French LGPL-LR, Portuguese CC BY-SA 4.0','downloaded':downloaded}


def verify_chinese_dependencies():
    for name,expected in CHINESE_DEPS.items():
        if version(name)!=expected:raise ValueError('Pinned Chinese tokenizer/pronunciation dependency unavailable')

def verified_pack(base):
    for code in MANIFEST:verify(base,code)
    if version('spacy')!=RUNTIME:raise ValueError('Pinned spaCy runtime unavailable')
    if 'zh' in MANIFEST:verify_chinese_dependencies()
    if version('Janome')!=JANOME['version']:raise ValueError('Pinned Japanese grammar dependency unavailable')


def acquire_all(base):
    """Download exactly the reviewed data-only wheels; never install wheel code."""
    from urllib.request import Request,build_opener,HTTPRedirectHandler
    from urllib.parse import urlsplit
    class ReleaseAssetsOnly(HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            url=urlsplit(newurl)
            if url.scheme!='https' or url.hostname not in ('release-assets.githubusercontent.com','objects.githubusercontent.com') or url.username or url.password or url.port not in (None,443):raise ValueError('Unreviewed grammar model redirect')
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    base=Path(base)
    if version('spacy')!=RUNTIME:raise ValueError('Install the pinned intelligence runtime before grammar models')
    base.mkdir(exist_ok=True,parents=True)
    if _linked(base) or _linked(base.parent):raise ValueError('Unsafe grammar model base')
    for code,row in MANIFEST.items():
        if (base/PACK/code).exists():
            verify(base,code);continue
        with tempfile.TemporaryDirectory(prefix='.grammar-download-',dir=base) as tmp:
            wheel=Path(tmp)/'model.whl';total=0
            with build_opener(ReleaseAssetsOnly()).open(Request(row['url'],headers={'User-Agent':'Cobble pinned grammar pack'}),timeout=90) as response,wheel.open('xb') as out:
                for block in iter(lambda:response.read(1024*1024),b''):
                    total+=len(block)
                    if total>row['archive_bytes']:raise ValueError('Grammar archive exceeds reviewed size')
                    out.write(block)
            extract_verified(wheel,base,code)
    verified_pack(base)


def checked_evidence(row,source,code):
    if not isinstance(row,dict) or row.get('source_language')!=code or row.get('source_sha256')!=sha256(source.encode()).hexdigest() or row.get('manifest_sha256')!=MANIFEST_SHA256 or row.get('model')!=model_name(code) or row.get('human_reviewed') is not False:raise ValueError('Grammar evidence identity mismatch')
    tokens=row.get('tokens')
    if not isinstance(tokens,list) or not 1<=len(tokens)<=250:raise ValueError('Invalid grammar token count')
    last=0
    for t in tokens:
        extra={'case_probe'} if isinstance(t,dict) and 'case_probe' in t else set()
        if not isinstance(t,dict) or set(t)!=({'text','start','end','pos','morph','entity','dep','head','lemma'}|({'romanization'} if code in ('zh','ja') else set())|extra) or type(t['start']) is not int or type(t['end']) is not int or not last<=t['start']<t['end']<=len(source) or t['text']!=source[t['start']:t['end']] or any(not isinstance(t[k],str) or len(t[k])>512 for k in ('pos','morph','entity','dep','lemma')) or type(t['head']) is not int or not 0<=t['head']<len(source):raise ValueError('Invalid grammar token alignment')
        if extra and (code not in ('es','fr','pt') or t['case_probe']!='initial-root-verb-with-object' or t['start']!=0 or t['pos']!='PROPN' or t['dep']!='ROOT' or t['text']==t['text'].lower() or len(t['text'])!=len(t['text'].lower())):raise ValueError('Invalid capitalization diagnostic')
        if code in ('zh','ja') and (not isinstance(t['romanization'],str) or len(t['romanization'])>512):raise ValueError('Invalid pronunciation diagnostic')
        if source[last:t['start']].strip():raise ValueError('Incomplete grammar source coverage')
        last=t['end']
    if source[last:].strip():raise ValueError('Incomplete grammar source coverage')
    return row


def evidence_for_app(source,code=None):
    """Consult the installed pack via the same private capped runtime as MT."""
    import subprocess
    from .translation_specialist import root_default,detect_source_for_app
    from .triad_profiles import runtime_path
    from .triad_job import verify_root_cap
    from .intelligence_mode_readiness import runtime_read_guard
    if not isinstance(source,str) or not 1<=len(source)<=420:return None
    base=root_default()
    if not (base/PACK).is_dir() or _linked(base/PACK):return None
    code=code or detect_source_for_app(source)
    if code in ('nb','nn','nob','nno'):code='no'
    if code not in (*MANIFEST,'ja') or (code!='ja' and not (base/PACK/code).is_dir()):return None
    try:
        verify_root_cap(include_cpu=True)
        with runtime_read_guard(ROOT):
            child=subprocess.run([str(runtime_path(ROOT)),'-I','-c',
                'import sys,json;sys.path.insert(0,sys.argv[1]);from deepthort_local.translation_modern_morphology import analyze_local;from deepthort_local.translation_specialist import root_default;print(json.dumps(analyze_local(root_default(),sys.argv[2],json.load(sys.stdin)),ensure_ascii=True))',str(ROOT),code],cwd=ROOT,input=json.dumps(source,ensure_ascii=True),capture_output=True,text=True,check=True,timeout=60)
        return checked_evidence(json.loads(child.stdout),source,code)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.SubprocessError):return None


def evidence_for_specialist(source,result):
    """Use validated specialist source identity for shared-script ambiguity."""
    codes=result.get('source_language_candidates') or []
    if len(codes)<=1:
        return evidence_for_app(source,codes[0] if codes else None)
    pair=result.get('pair','')
    # Mandarin and Wu may be indistinguishable to a text language detector.
    # A previously selected Chinese source specialist makes the written-Chinese
    # advisory useful, without asserting a spoken dialect or certain name reading.
    if set(codes)=={'zh','wuu'} and (pair.startswith('zh-') or (pair=='multilingual' and result.get('source_language')=='zh')):
        return evidence_for_app(source,'zh')
    # The dedicated multilingual models can return three written-Chinese
    # candidates. Require the exact source receipt and a Han-only script,
    # rather than claiming that Mandarin, Wu or Cantonese was identified.
    han_family={'zh','wuu','yue'}
    letters=[ch for ch in source if ch.isalpha()]
    if (set(codes)<=han_family and 'zh' in codes and pair in ('hymt3','translategemma','multilingual')
            and result.get('source_language')=='zh'
            and result.get('source_sha256')==sha256(source.encode('utf8')).hexdigest()
            and len(letters)>=12
            and all(unicodedata.name(ch,'').startswith(('CJK UNIFIED IDEOGRAPH','CJK COMPATIBILITY IDEOGRAPH')) for ch in letters)):
        return evidence_for_app(source,'zh')
    return None


def review_hint(source,evidence,*,span=None):
    """Return compact source-grounded grammatical hints, explicitly fallible."""
    if not evidence:return ''
    try:row=checked_evidence(evidence,source,evidence['source_language'])
    except (ValueError,TypeError,KeyError):return ''
    # Preserve source order, prioritize grammatical cues and avoid flooding the
    # resident model's context window. The full exact source is still in its prompt.
    if span is not None:
        start,end=span
        if not 0<=start<end<=len(source):return ''
        tokens=[t for t in row['tokens'] if start<=t['start'] and t['end']<=end]
    else:
        tokens=row['tokens']
    data=[]
    for t in tokens:
        if t['pos'] in ('PUNCT','SPACE'):continue
        item=(t['text'],t['pos'],t['morph'],t['lemma'],t['entity'])
        if t.get('romanization'):item=(*item,t['romanization'])
        if t.get('case_probe'):item=(*item,'case probe: initial word is a root verb with object when lowercased; may be a command, not a name')
        if len(json.dumps(data+[item],ensure_ascii=False))>2800:break
        data.append(item)
    if not data:return ''
    return ('Offline source-language morphology (fallible diagnostic, possibly partial full-source context, not ground truth): '+json.dumps(data,ensure_ascii=False)+'. '
       'These are exact source tokens with part of speech, grammatical features, lemma and named-entity hints. Verify using context; tags can be wrong. Do not copy an ordinary noun or verb as a proper name solely because it begins with a capital letter. Preserve the source tense, negation, number, case and register when expressed. '+('Chinese proper-name pronunciation hints are Mandarin pinyin candidates, not definitive readings; retain the actual name and its title, use contextual transliteration, not a different Western name or an omitted name. ' if evidence['source_language']=='zh' else 'Japanese name readings are dictionary kana candidates, not certain pronunciations. Respect polite forms, auxiliary negation, tense and particles; grammatical tags and readings are fallible. ' if evidence['source_language']=='ja' else ''))
