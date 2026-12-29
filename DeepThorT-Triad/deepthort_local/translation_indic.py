"""Pinned local IndicTrans2 specialist. Never send user text outside Cobble."""
from __future__ import annotations
import hashlib,json,re,sys,tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler
from importlib.metadata import distributions
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from deepthort_local.translation_specialist import runtime_ok,root_default,sha
from deepthort_local.source_security import linked
from deepthort_local import translation_multilingual as broad

PACK='indic-specialist'
MANIFEST_PATH=Path(__file__).with_name('translation_indic_manifest.json')
MANIFEST=json.loads(MANIFEST_PATH.read_text('utf8'))
MANIFEST_SHA256=hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest()
TAGS={'en':'eng_Latn','hi':'hin_Deva','te':'tel_Telu','kn':'kan_Knda','ml':'mal_Mlym','mr':'mar_Deva','gu':'guj_Gujr','pa':'pan_Guru','ne':'npi_Deva','ta':'tam_Taml','bn':'ben_Beng','ur':'urd_Arab'}
CODES={k:v for k,v in broad.CODES.items() if v in TAGS}
REQUIRED={'indic-nlp-library':'0.92','sacremoses':'0.1.1'}
def dependencies(base):
    path=Path(base)/'indic-runtime'
    if linked(path) or not path.is_dir() or path.resolve().parent!=Path(base).resolve():raise ValueError('Missing isolated Indic runtime')
    observed={d.metadata['Name'].lower().replace('_','-'):d.version for d in distributions(path=[str(path)])}
    if any(observed.get(k)!=v for k,v in REQUIRED.items()):raise ValueError('Indic dependency version mismatch')
    return path

def ready(base):
    try:return runtime_ok() and dependencies(base).is_dir()
    except (ValueError,OSError,TypeError):return False

def install_receipt(downloaded):
    return {'pair':PACK,'manifest_sha256':MANIFEST_SHA256,'license':'MIT','models':{d:m['files']['model.bin']['sha256'] for d,m in MANIFEST.items()},'downloaded':downloaded}


def verified(base,direction,full=True):
    base=Path(base);path=base/('indic-'+direction)
    pack=MANIFEST[direction]
    if linked(base) or linked(path) or not path.is_dir() or path.resolve().parent!=base.resolve():raise ValueError('Indic specialist unavailable')
    if {f.name for f in path.iterdir()}!=set(pack['files']):raise ValueError('Unexpected Indic model files')
    for n,meta in pack['files'].items():
        f=path/n
        if linked(f) or not f.is_file() or f.stat().st_size!=meta['size'] or (full and sha(f)!=meta['sha256']):raise ValueError('Indic pack mismatch: '+n)
    return path
def approved(url,pack):
    p=urlsplit(url)
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443):return False
    base=pack['repo']+'/'+pack['revision']
    if p.hostname=='huggingface.co':
        return any(p.path in ('/'+pack['repo']+'/resolve/'+pack['revision']+'/'+n,'/api/resolve-cache/models/'+base+'/'+n) for n in pack['files'])
    if p.hostname in ('us.aws.cdn.hf.co','cas-bridge.xethub.hf.co'):
        return bool(re.fullmatch('/xet-bridge-us/'+pack['xet_id']+'/[0-9a-f]{64}',p.path))
    return False
def acquire(base):
    base=Path(base);base.mkdir(parents=True,exist_ok=True)
    if linked(base) or linked(base.parent):raise ValueError('Unsafe Indic model root')
    for direction,pack in MANIFEST.items():
        dest=base/('indic-'+direction)
        if dest.exists() or dest.is_symlink():verified(base,direction);continue
        class Redirect(HTTPRedirectHandler):
            def redirect_request(self,req,fp,code,msg,headers,newurl):
                if not approved(newurl,pack):raise ValueError('Unapproved Indic data redirect')
                return super().redirect_request(req,fp,code,msg,headers,newurl)
        with tempfile.TemporaryDirectory(prefix='.indic-',dir=base) as temp:
            staged=Path(temp)/dest.name;staged.mkdir()
            opener=build_opener(Redirect())
            for n,m in pack['files'].items():
                url='https://huggingface.co/'+pack['repo']+'/resolve/'+pack['revision']+'/'+n
                if not approved(url,pack):raise ValueError('Unapproved Indic URL')
                h=hashlib.sha256();count=0
                with opener.open(Request(url,headers={'User-Agent':'Cobble local model setup'}),timeout=90) as response,(staged/n).open('xb') as f:
                    if not approved(response.geturl(),pack):raise ValueError('Unapproved final URL')
                    while block:=response.read(1024*1024):
                        count+=len(block)
                        if count>m['size']:raise ValueError('Model exceeds pinned size')
                        h.update(block);f.write(block)
                if count!=m['size'] or h.hexdigest()!=m['sha256']:raise ValueError('Indic download digest mismatch')
            staged.rename(dest)
        verified(base,direction)
    return {'pair':PACK,'manifest_sha256':MANIFEST_SHA256,'license':'MIT','models':{d:m['files']['model.bin']['sha256'] for d,m in MANIFEST.items()}}

def available(base,language,source):
    if language not in CODES or not ready(base):return None
    evidence=broad.source_evidence(source)
    if not evidence or any(c not in TAGS for c in evidence):return None
    code=evidence[0];target=CODES[language]
    if code not in TAGS or (code=='en')==(target=='en'):return None
    try:
        for direction in MANIFEST:verified(base,direction,False)
    except (ValueError,OSError):return None
    return code
def translate_local(base,language,source):
    code=available(base,language,source)
    if code is None:raise ValueError('No confident Indic source / target')
    target=CODES[language]
    sys.path.insert(0,str(dependencies(base)))
    import ctranslate2,sentencepiece
    from indicnlp.normalize.indic_normalize import IndicNormalizerFactory
    from indicnlp.tokenize.indic_tokenize import trivial_tokenize
    from indicnlp.tokenize.indic_detokenize import trivial_detokenize
    from indicnlp.transliterate.unicode_transliterate import UnicodeIndicTransliterator as xl
    from sacremoses import MosesTokenizer,MosesDetokenizer,MosesPunctNormalizer
    from unicodedata import normalize
    from deepthort_local.book_translation import _aligned_sentences
    nf=IndicNormalizerFactory()
    def translate(parts,src,tgt):
        direction='en-indic' if src=='en' else 'indic-en'
        p=verified(base,direction)
        sp=sentencepiece.SentencePieceProcessor(model_file=str(p/'model.SRC'))
        tr=ctranslate2.Translator(str(p),device='cpu',compute_type='int8',inter_threads=1,intra_threads=2)
        def tok(text):
            text=normalize('NFC',text)
            if src=='en':text=' '.join(MosesTokenizer(lang='en').tokenize(MosesPunctNormalizer(lang='en').normalize(text),escape=False))
            else:
                text=' '.join(trivial_tokenize(nf.get_normalizer(src).normalize(text),src))
                if src!='ur':text=xl.transliterate(text,src,'hi').replace(' ् ','्')
            return [TAGS[src],TAGS[tgt],*sp.encode(text,out_type=str)]
        def dec(words):
            result=''.join(words).replace('▁',' ').strip()
            if tgt=='en':return MosesDetokenizer(lang='en').detokenize(result.split())
            if tgt!='ur':result=xl.transliterate(result,'hi',tgt)
            return trivial_detokenize(result,tgt)
        results=tr.translate_batch([tok(s) for s in parts],beam_size=5,max_decoding_length=512)
        drafts=[dec(r.hypotheses[0]) for r in results if r.hypotheses]
        if len(drafts)!=len(parts) or any(not d for d in drafts):raise ValueError('Incomplete Indic translation')
        return drafts,MANIFEST[direction]['files']['model.bin']['sha256']
    parts=_aligned_sentences(source)
    drafts,model=translate(parts,code,target)
    backs,_=translate(drafts,target,code)
    return checked(dict(pair=PACK,draft=' '.join(drafts),source_sha256=hashlib.sha256(source.encode()).hexdigest(),manifest_sha256=MANIFEST_SHA256,model_sha256=model,license='MIT',source_language=code,source_language_candidates=list(broad.source_evidence(source)),target_language=language,backend='IndicTrans2 200M CTranslate2 CPU int8',roundtrip=' '.join(backs),aligned_units=[dict(source=s,draft=d,roundtrip=r) for s,d,r in zip(parts,drafts,backs,strict=True)],human_reviewed=False),language,source)
def checked(r,language,source):
    if not isinstance(r,dict) or r.get('pair')!=PACK or r.get('manifest_sha256')!=MANIFEST_SHA256 or r.get('source_sha256')!=hashlib.sha256(source.encode()).hexdigest():raise ValueError('Indic receipt identity mismatch')
    code=r.get('source_language');tgt=CODES.get(language)
    if code not in TAGS or tgt not in TAGS or (code=='en')==(tgt=='en') or r.get('target_language')!=language or not isinstance(r.get('source_language_candidates'),list) or not 1<=len(r['source_language_candidates'])<=3 or r['source_language_candidates'][0]!=code or any(c not in TAGS for c in r['source_language_candidates']):raise ValueError('Indic receipt language mismatch')
    direction='en-indic' if code=='en' else 'indic-en'
    if r.get('model_sha256')!=MANIFEST[direction]['files']['model.bin']['sha256'] or r.get('license')!='MIT' or r.get('human_reviewed') is not False:raise ValueError('Indic receipt provenance mismatch')
    if any(not isinstance(r.get(k),str) or not 1<=len(r[k])<=2600 for k in ('draft','roundtrip')):raise ValueError('Indic receipt output missing')
    from deepthort_local.book_translation import _receipt_alignment
    _receipt_alignment(source,r)
    return r
def _call(operation,language,source,cancelled=lambda:False):
    import subprocess
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.intelligence_mode_readiness import runtime_read_guard
    root=Path(__file__).resolve().parent.parent
    verify_root_cap(include_cpu=True)
    with runtime_read_guard(root):
        packet=json.dumps(dict(language=language,source=source),ensure_ascii=True)
        with subprocess.Popen([str(runtime_path(root)),'-I',str(Path(__file__).resolve()),operation],cwd=root,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
            try:
                while True:
                    if cancelled():raise InterruptedError('Local translation cancelled')
                    try:
                        output,_=p.communicate(packet,timeout=.5)
                        break
                    except subprocess.TimeoutExpired:
                        packet=None
                if p.returncode:raise ValueError('Multilingual native translation failed')
            finally:
                if p.poll() is None:
                    p.kill();p.communicate()
    if len(output)>50000:raise ValueError('Oversized local translation receipt')
    return json.loads(output)

def available_for_app(language,source,cancelled=lambda:False):
    if language not in CODES or not all((root_default()/('indic-'+d)).is_dir() for d in MANIFEST):return None
    import subprocess
    try:
        value=_call('--available',language,source,cancelled)
        return value if isinstance(value,str) and value in TAGS else None
    except InterruptedError:raise
    except (subprocess.SubprocessError,ValueError,RuntimeError,OSError,TypeError):return None

def invoke(language,source,cancelled=lambda:False):
    return checked(_call('--translate',language,source,cancelled),language,source)

if __name__=='__main__':
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    if len(sys.argv)!=2 or sys.argv[1] not in ('--available','--translate'):raise SystemExit('Invalid local Indic translation request')
    packet=json.load(sys.stdin)
    if set(packet)!={'language','source'}:raise ValueError('Invalid request fields')
    fn=available if sys.argv[1]=='--available' else translate_local
    print(json.dumps(fn(root_default(),packet['language'],packet['source']),ensure_ascii=True),flush=True)
