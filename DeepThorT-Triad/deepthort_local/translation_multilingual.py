"""Pinned data-only multilingual translation backend; all inference stays local."""
from __future__ import annotations
import hashlib,json,re,sys,tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request,build_opener,HTTPRedirectHandler

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from deepthort_local.source_security import linked
from deepthort_local.translation_specialist import GAP,runtime_ok,sha,root_default

PACK='multilingual'
REPO='Nextcloud-AI/madlad400-3b-mt-ct2-int8'
REVISION='aa32bbdeba7880eff2096ec044cb155a340a9400'
LICENSE='Apache-2.0'
FILES={
    'config.json':(224,'90fb54962455a4e0a0bc7235c0f063d7e46d9c1a1ae003af8059809abd6aeece'),
    'shared_vocabulary.json':(5477099,'c327551ce3ca6efc7b437e11a267f79979893332dda8a1d146e2c950815193f8'),
    'spiece.model':(4427844,'ef11ac9a22c7503492f56d48dce53be20e339b63605983e9f27d2cd0e0f3922c'),
    'model.bin':(2950208329,'77b9fd9ab97c1259d07089b5f854393dad81bc5fb5647d3f9a5d101c94f40daa'),
    'README.md':(10014,'2eff7bccfc46f4d54591fcc34a0bed496407cfc104df5e5b883b4d5332ee62b0'),
}
MANIFEST_SHA256=hashlib.sha256(json.dumps([REPO,REVISION,LICENSE,FILES],sort_keys=True,separators=(',',':')).encode()).hexdigest()
TOTAL_BYTES=sum(n for n,h in FILES.values())
BASE_URL='https://huggingface.co/'+REPO+'/resolve/'+REVISION+'/'
# Explicit model targets, not a claim of reviewed accuracy; ancient, damaged and unidentified input
# belongs to the separate reference/uncertainty pipeline.
CODES=dict(zip(('English','French','Spanish','German','Italian','Portuguese','Dutch','Arabic',
    'Hebrew','Modern Greek','Hindi','Japanese','Korean','Chinese','Mandarin Chinese','Russian',
    'Polish','Ukrainian','Swedish','Norwegian','Danish','Finnish','Vietnamese','Turkish',
    'Persian','Indonesian','Romanian','Malay','Thai','Bengali','Urdu','Tamil','Telugu','Kannada',
    'Malayalam','Marathi','Gujarati','Punjabi','Punjabi (Gurmukhi)','Nepali','Sinhala',
    'Burmese','Khmer','Lao','Tagalog','Swahili','Amharic','Yoruba','Hausa','Somali',
    'Czech','Slovak','Hungarian','Icelandic','Welsh','Norwegian (Bokmål)'),
    ('en','fr','es','de','it','pt','nl','ar','he','el','hi','ja','ko','zh','zh','ru',
    'pl','uk','sv','no','da','fi','vi','tr','fa','id','ro','ms','th','bn','ur','ta','te','kn','ml',
    'mr','gu','pa','pa','ne','si','my','km','lo','fil','sw','am','yo','ha','so','cs','sk','hu','is','cy','no'),strict=True))
# Dialect requests require explicit dialect-aware review, not a false promise
# that the generic Portuguese target is regional.
CODES.update({'Portuguese (Brazil)':'pt','Portuguese (Portugal)':'pt','Konkani':'gom'})
from deepthort_local.translation_language_registry import TARGETS
for _name, _code in TARGETS.items():
    CODES.setdefault(_name, _code)
SOURCE_CODES=frozenset(CODES.values())
ALIASES={'tl':'fil','nb':'no','iw':'he','in':'id'}
ANCIENT=re.compile(r'[\U00010900-\U0001091f\U00012000-\U0001254f\U00013000-\U0001345f]')

def install_receipt(downloaded):
    return dict(pair=PACK,manifest_sha256=MANIFEST_SHA256,model_sha256=FILES['model.bin'][1],
                license=LICENSE,downloaded=downloaded)

def verify(base,*,full=True):
    base=Path(base);p=base/PACK
    if not runtime_ok():raise RuntimeError('Pinned translation runtime missing')
    if linked(base) or linked(p) or not p.is_dir() or p.resolve().parent!=base.resolve():raise ValueError('Unavailable multilingual pack')
    if {q.name for q in p.iterdir()}!=set(FILES):raise ValueError('Unexpected multilingual pack file set')
    for name,(size,digest) in FILES.items():
        q=p/name
        if linked(q) or not q.is_file() or q.stat().st_size!=size or (full and sha(q)!=digest):
            raise ValueError('Multilingual pack file differs: '+name)
    return p

def _approved_url(url):
    x=urlsplit(url)
    if x.scheme!='https' or x.username or x.password or x.port not in (None,443):return False
    if x.hostname=='huggingface.co':
        return any(x.path in ('/'+REPO+'/resolve/'+REVISION+'/'+n, '/api/resolve-cache/models/'+REPO+'/'+REVISION+'/'+n) for n in FILES)
    if x.hostname in ('us.aws.cdn.hf.co','cas-bridge.xethub.hf.co'):
        return bool(re.fullmatch(r'/xet-bridge-us/6691255a9a81e594687b6795/[0-9a-f]{64}',x.path))
    return False

class PublisherRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not _approved_url(newurl):raise ValueError('Unapproved model data redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def acquire(base):
    """No source text, URL arguments, access token or executable download."""
    base=Path(base);base.mkdir(parents=True,exist_ok=True)
    if linked(base) or linked(base.parent):raise ValueError('Unsafe multilingual pack directory')
    dest=base/PACK
    if dest.exists() or dest.is_symlink():verify(base);return install_receipt(False)
    with tempfile.TemporaryDirectory(prefix='.multilingual-',dir=base) as tmp:
        staged=Path(tmp)/PACK;staged.mkdir()
        opener=build_opener(PublisherRedirect())
        for name,(size,digest) in FILES.items():
            req=Request(BASE_URL+name+'?download=true',headers={'User-Agent':'Cobble local data-only translation pack'})
            total=0;h=hashlib.sha256()
            with opener.open(req,timeout=120) as r,(staged/name).open('xb') as f:
                if not _approved_url(r.geturl()):raise ValueError('Unexpected publisher destination')
                for block in iter(lambda:r.read(8*1024*1024),b''):
                    total+=len(block)
                    if total>size:raise ValueError('Model data exceeds pinned size')
                    h.update(block);f.write(block)
            if total!=size or h.hexdigest()!=digest:raise ValueError('Model data digest mismatch: '+name)
        verify(Path(tmp))
        if dest.exists() or dest.is_symlink():raise ValueError('Destination appeared during acquisition')
        staged.rename(dest)
    verify(base)
    return install_receipt(True)

HAN_LABELS=frozenset(('zh','wuu','yue'))
def han_text(source):
    letters=[c for c in source if c.isalpha()]
    return bool(letters) and all('\u3400' <= c <= '\u9fff' or '\U00020000' <= c <= '\U000323af' for c in letters)

def written_han_candidates(source, rows):
    # Choose written Chinese only where the script is shared, the highest
    # unrestricted label is zh, and other-language evidence is separated.
    # The other labels are classifier hypotheses, not claimed spoken dialects.
    if not han_text(source) or not rows or rows[0][0]!='zh':return ()
    for count in (2,3):
        candidates=tuple(row[0] for row in rows[:count])
        if len(rows)>count and set(candidates)<=HAN_LABELS and len(set(candidates))==count and rows[count-1][1]-rows[count][1]>=20:
            return candidates
    return ()

# Related Malagasy varieties: Standard Malagasy, Tandroy-Mahafaly,
# Sakalava and Antankarana. Use a tentative common-language model route
# only with strong family mass and independent agreement on the top label.
MALAGASY_FAMILY=frozenset(('mg','tdx','skg','xmv'))
def malagasy_hypotheses(evidence):
    return (2<=len(evidence)<=4 and evidence[0]=='mg' and
            len(set(evidence))==len(evidence) and set(evidence)<=MALAGASY_FAMILY)

INDIC_NEIGHBOURS=frozenset(('mr','gom','hi','ne'))
def devanagari_text(source):
    letters=[c for c in source if c.isalpha()]
    return bool(letters) and all('\u0900'<=c<='\u097f' or '\ua8e0'<=c<='\ua8ff' for c in letters)

def source_evidence(source):
    from deepthort_local.translation_specialist import detect_source,language_assessment
    if not isinstance(source,str) or not 1<=len(source)<=420 or GAP.search(source) or ANCIENT.search(source):return ()
    code=detect_source(source)
    code=ALIASES.get(code,code)
    if code in SOURCE_CODES:return (code,)
    # A wide classifier must not be overruled by a narrow label set that
    # cannot even represent the identified language (e.g. Cebuano or Pidgin).
    # Mixed/invalid evidence cannot become a confident legacy family route.
    state,_=language_assessment(source)
    if state in ('identified','mixed','invalid'):return ()
    if state=='uncertain':
        from deepthort_local.translation_lid import rank as wide_rank
        try:wide=wide_rank(source)
        except (ImportError,OSError,ValueError,RuntimeError,TypeError):return ()
    else:wide=None
    # The broad offline identifier actually models Philippine varieties
    # that the legacy classifier does not. Preserve a high-mass related-
    # language hypothesis rather than routing through the unrelated legacy
    # label or back to the general model. This is not identification.
    philippine=frozenset(('ceb','hil','war','bcl','msb'))
    if wide and state=='uncertain' and len(wide)>=2:
        for count in (2,3):
            if len(wide)<count:break
            candidates=tuple(ALIASES.get(c,c) for c,_ in wide[:count])
            if (len(set(candidates))!=count or not set(candidates)<=philippine
                or not set(candidates)<=SOURCE_CODES or sum(score for _,score in wide[:count])<.90):
                continue
            # No confident different sentence, and no unrelated language
            # classification is suppressed. Source-language ambiguity stays
            # in the receipt; specialists may attempt a supported hypothesis.
            parts=(part for part in re.split(r'[.!?。！？।]+\s*|\n+',source)
                   if sum(c.isalpha() for c in part)>=20)
            if any((code:=detect_source(part)) and ALIASES.get(code,code) not in candidates for part in parts):
                continue
            return candidates
    if wide and state=='uncertain' and wide[0][0]=='mg':
        # The family mass, not an arbitrary absolute plurality threshold,
        # supports a tentative common-language route. Related regional labels
        # split probability; require legacy agreement and >95% family mass.
        from deepthort_local.translation_specialist import _legacy_confident
        if _legacy_confident(source)=='mg':
            for count in (2,3,4):
                if len(wide)<count:break
                candidates=tuple(c for c,_ in wide[:count])
                if not malagasy_hypotheses(candidates) or sum(score for _,score in wide[:count])<.95:continue
                parts=[p for p in re.split(r'[.!?。！？।]+\s*|\n+',source) if sum(c.isalpha() for c in p)>=20]
                if any((code:=detect_source(p)) and code not in candidates for p in parts):continue
                return candidates
    # A shared script/close vocabulary may make the exact language
    # indeterminate even though translation is possible. Preserve both
    # plausible labels in the receipt instead of inventing certainty.
    if sum(c.isalpha() for c in source)<(12 if han_text(source) else 20):return ()
    from py3langid import rank
    rows=rank(source)
    if len(rows)<3:return ()
    han=written_han_candidates(source,rows)
    if han:return han
    # A small coherent language family may remain ambiguous. Include each
    # plausible candidate, but never widen the set to an unrelated language
    # or treat the evidence as a precise language identification.
    families=(frozenset(('id','ms')),frozenset(('cs','sk')),frozenset(('no','nn','da')),
              frozenset(('mr','gom','hi','ne')),frozenset(('zh','wuu')))
    for count in (2,3,4):
        if len(rows)<=count:break
        candidates=tuple(ALIASES.get(row[0],row[0]) for row in rows[:count])
        if len(set(candidates))!=count or any(c not in SOURCE_CODES for c in candidates):continue
        if not any(set(candidates)<=family for family in families):continue
        if wide is not None:
            if not wide or ALIASES.get(wide[0][0],wide[0][0]) not in candidates:continue
            covered=sum(score for label,score in wide if ALIASES.get(label,label) in candidates)
            if covered<.80:continue
        if count==4 and (set(candidates)!=INDIC_NEIGHBOURS or not devanagari_text(source)):continue
        if set(candidates)=={'zh','wuu'}:
            # Han writing can be shared by multiple Chinese varieties. Do not
            # infer a spoken dialect, and do not admit mixed Kana/Hangul text.
            def han(c):return '\u3400' <= c <= '\u9fff' or '\U00020000' <= c <= '\U000323af'
            letters=[c for c in source if c.isalpha()]
            if not letters or not all(han(c) for c in letters):continue
        if rows[count-1][1]-rows[count][1]<20:continue
        # Check substantial individual sentences against the same family.
        for part in re.split(r'[.!?。！？।]+\s*|\n+',source):
            if sum(c.isalpha() for c in part)>=20:
                detected=detect_source(part)
                detected=ALIASES.get(detected,detected)
                if detected and detected not in candidates:break
        else:return candidates
    return ()

def contextual_source_evidence(source,context=None,*,declared_source=None):
    """Source-only evidence wins; same-document context may admit a tentative
    candidate for a short slot. Never inject context into translated bytes."""
    if declared_source is not None:
        if (declared_source not in SOURCE_CODES or not isinstance(source,str)
            or not 1<=len(source)<=420 or GAP.search(source) or ANCIENT.search(source)
            or sum(c.isalpha() for c in source)<5):return (),None
        from deepthort_local.translation_specialist import language_assessment
        state,code=language_assessment(source)
        if state in ('mixed','invalid') or (state=='identified' and ALIASES.get(code,code)!=declared_source):
            return (),None
        # The owner explicitly identified the source. This is a supplied
        # premise, not an independent classifier confirmation.
        return (declared_source,),None
    evidence=source_evidence(source)
    if evidence:return evidence,None
    if (not isinstance(source,str) or not isinstance(context,str) or not 1<=len(source)<=120
        or not 1<=len(context)<=420 or source not in context or GAP.search(source) or ANCIENT.search(source)
        or sum(c.isalpha() for c in source)<5 or sum(c.isalpha() for c in context)<30):return (),None
    from py3langid import rank
    from deepthort_local.translation_specialist import detect_source,language_assessment
    if language_assessment(source)[0] in ('identified','mixed','invalid','uncertain'):return (),None
    if language_assessment(context)[0] in ('mixed','invalid','uncertain'):return (),None
    parts=[part.strip() for part in context.splitlines() if sum(c.isalpha() for c in part)>=10]
    if len(parts)<2 or len(set(parts))<2:return (),None
    rows=rank(context)
    if not rows:return (),None
    canonical=lambda c:ALIASES.get(c,c)
    code=canonical(rows[0][0])
    if code not in SOURCE_CODES:return (),None
    short_rank=[canonical(c) for c,_ in rank(source)[:3]]
    if code not in short_rank:return (),None
    # Every substantial actual slot must corroborate the candidate or have
    # unambiguous matching evidence. This prevents borrowing a different
    # language from adjacent foreign clauses, and protects short names.
    matched=0
    for part in parts:
        direct=detect_source(part)
        if direct and canonical(direct)!=code:return (),None
        local=[canonical(c) for c,_ in rank(part)[:3]]
        if code not in local:return (),None
        matched+=bool(local and local[0]==code)
    if not matched:return (),None
    return (code,),hashlib.sha256(context.encode('utf8')).hexdigest()

def source_code(source):
    evidence=source_evidence(source)
    return evidence[0] if evidence else None

def available(base,language,source,*,source_context=None,declared_source=None):
    if language not in CODES:return None
    try:verify(base,full=False)
    except (ValueError,RuntimeError,OSError):return None
    evidence,_=contextual_source_evidence(source,source_context,declared_source=declared_source)
    return evidence[0] if evidence and CODES[language] not in evidence else None

def translate_local(base,language,source,*,source_context=None,declared_source=None):
    if not (code:=available(base,language,source,source_context=source_context,declared_source=declared_source)):raise ValueError('No admitted modern source / target translation')
    evidence,context_hash=contextual_source_evidence(source,source_context,declared_source=declared_source)
    path=verify(base)
    import ctranslate2,sentencepiece
    from deepthort_local.book_translation import _aligned_sentences
    target=CODES[language]
    sp=sentencepiece.SentencePieceProcessor(model_file=str(path/'spiece.model'))
    tr=ctranslate2.Translator(str(path),device='cpu',compute_type='int8',intra_threads=2,inter_threads=1)
    def toks(text,lang):
        marker='<2'+lang+'>'
        if sp.piece_to_id(marker)==sp.unk_id():raise ValueError('Unsupported model language marker')
        return sp.encode(marker+' '+text,out_type=str)+['</s>']
    def dec(h):
        return sp.decode([t for t in h if t not in ('</s>','<s>','<pad>')]).strip()
    segments=_aligned_sentences(source)
    if not segments:raise ValueError('Empty source')
    from deepthort_local.translation_calendar_evidence import normalize_specialist_source,normalized_source_identity
    normalized=normalize_specialist_source(source,code,target) if len(evidence)==1 else source
    normalization=normalized_source_identity(source,code,target) if normalized!=source else {}
    inference_segments=_aligned_sentences(normalized)
    if len(inference_segments)!=len(segments):raise ValueError('Normalized source changed sentence alignment')
    results=tr.translate_batch([toks(s,target) for s in inference_segments],beam_size=4,max_decoding_length=512)
    if len(results)!=len(segments) or any(not r.hypotheses for r in results):raise ValueError('Incomplete multilingual translation')
    drafts=[dec(r.hypotheses[0]) for r in results]
    if any(not d for d in drafts):raise ValueError('Empty translated sentence')
    # The specialist alone supplies alternatives. Compare native n-best
    # outputs against exact source-sentence diagnostics, not a general
    # model's edits or approximate reverse-match scores. Only request extra
    # beams for flagged units; leave already clean output untouched.
    repair=[]
    if len(evidence)==1:
        from deepthort_local.translation_lexical_evidence import lexical_conflicts
        diagnostic=lambda original,draft:lexical_conflicts(original,draft,language,{'source_language':code},context=source_context or source)
        for i,(original,current) in enumerate(zip(segments,drafts,strict=True)):
            before=diagnostic(original,current)
            if not before:continue
            alternatives=tr.translate_batch([toks(inference_segments[i],target)],beam_size=8,num_hypotheses=8,max_decoding_length=512)
            if len(alternatives)!=1:continue
            best=current;after=before
            for h in alternatives[0].hypotheses:
                candidate=dec(h)
                if not candidate or len(candidate)>2600:continue
                found=diagnostic(original,candidate)
                if set(found)<set(after):best,after=candidate,found
                if not after:break
            if best!=current:
                drafts[i]=best
                repair.append(dict(unit=i,initial_draft=current,initial_issues=before,revised_issues=after))
    draft=' '.join(drafts)
    if len(draft)>2600:raise ValueError('Unbounded translation')
    # A round trip is diagnostic evidence only. It cannot establish semantic
    # correctness, and we don't select a translation solely by textual overlap.
    reverse=tr.translate_batch([toks(d,code) for d in drafts],beam_size=4,max_decoding_length=512)
    backs=[dec(r.hypotheses[0]) for r in reverse if r.hypotheses]
    if len(backs)!=len(drafts) or any(not d for d in backs):raise ValueError('Missing round-trip evidence')
    return dict(pair=PACK,draft=draft,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        manifest_sha256=MANIFEST_SHA256,model_sha256=FILES['model.bin'][1],license=LICENSE,
        source_language=code,source_language_candidates=list(evidence),target_language=language,backend='MADLAD-400 CTranslate2 CPU int8',
        roundtrip=' '.join(backs),**({'source_evidence_beam_retry':repair} if repair else {}),**normalization,**({'source_context_sha256':context_hash} if context_hash else {}),**({'declared_source':declared_source} if declared_source else {}),aligned_units=[dict(source=s,draft=d,roundtrip=r) for s,d,r in zip(segments,drafts,backs,strict=True)],human_reviewed=False)

def _native_failure(returncode, stderr):
    """Expose only a bounded diagnostic category, never translated text or paths."""
    lines=[line.strip() for line in (stderr or '').splitlines() if line.strip()]
    last=lines[-1] if lines else ''
    kind='unclassified'
    match=re.match(r'^(ValueError|RuntimeError|MemoryError|ImportError|ModuleNotFoundError|OSError|PermissionError|FileNotFoundError|AssertionError|TypeError|KeyError|AttributeError|OverflowError):',last)
    if match:
        kind=match.group(1)
    low=last.casefold()
    categories=(
        ('unsupported model language marker','unsupported-language-marker'),
        ('no admitted modern source','source-admission'),
        ('normalized source changed sentence alignment','sentence-alignment'),
        ('missing round-trip evidence','roundtrip-missing'),
        ('empty translated sentence','empty-translation'),
        ('incomplete multilingual translation','incomplete-translation'),
        ('multilingual pack file differs','model-integrity'),
        ('pinned translation runtime missing','runtime-missing'),
        ('not enough memory','memory-exhaustion'),
        ('out of memory','memory-exhaustion'),
        ('bad allocation','memory-exhaustion'),
        ('bad_alloc','memory-exhaustion'),
        ('unsupported compute type','compute-type'),
        ('cannot load','load-failed'),
        ('could not load','load-failed'),
    )
    for phrase,category in categories:
        if phrase in low:
            kind += '/'+category
            break
    return f'Multilingual native translation failed (exit {int(returncode)}; {kind})'


def _call(operation,language,source,cancelled=lambda:False,*,source_context=None,declared_source=None):
    import subprocess
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.intelligence_mode_readiness import runtime_read_guard
    root=Path(__file__).resolve().parent.parent
    verify_root_cap(include_cpu=True)
    with runtime_read_guard(root):
        packet=json.dumps(dict(language=language,source=source,**({'source_context':source_context} if source_context is not None else {}),**({'declared_source':declared_source} if declared_source is not None else {})),ensure_ascii=True)
        with subprocess.Popen([str(runtime_path(root)),'-I',str(Path(__file__).resolve()),operation],cwd=root,
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
            try:
                while True:
                    if cancelled():raise InterruptedError('Local translation cancelled')
                    try:
                        output,stderr=p.communicate(packet,timeout=.5)
                        break
                    except subprocess.TimeoutExpired:
                        packet=None
                if p.returncode:raise ValueError(_native_failure(p.returncode, stderr))
            finally:
                if p.poll() is None:
                    p.kill();p.communicate()
    if len(output)>50000:raise ValueError('Oversized local translation receipt')
    return json.loads(output)

def available_for_app(language,source,cancelled=lambda:False,*,source_context=None,declared_source=None):
    if language not in CODES or not (root_default()/PACK).is_dir():return None
    import subprocess
    try:
        value=_call('--available',language,source,cancelled,**({'source_context':source_context} if source_context is not None else {}),**({'declared_source':declared_source} if declared_source is not None else {}))
        return value if isinstance(value,str) and value in SOURCE_CODES else None
    except InterruptedError:raise
    except (subprocess.SubprocessError,ValueError,RuntimeError,OSError,TypeError):return None

def checked(receipt,language,source,*,source_context=None,declared_source=None):
    if (not isinstance(receipt,dict) or receipt.get('pair')!=PACK or receipt.get('manifest_sha256')!=MANIFEST_SHA256
        or receipt.get('model_sha256')!=FILES['model.bin'][1] or receipt.get('source_sha256')!=hashlib.sha256(source.encode()).hexdigest()
        or receipt.get('source_language') not in SOURCE_CODES or receipt.get('target_language')!=language
        or not isinstance(receipt.get('source_language_candidates'),list) or not 1<=len(receipt['source_language_candidates'])<=4
        or (len(receipt['source_language_candidates'])==4 and (set(receipt['source_language_candidates'])!=INDIC_NEIGHBOURS or not devanagari_text(source)) and not malagasy_hypotheses(receipt['source_language_candidates']))
        or receipt['source_language_candidates'][0]!=receipt['source_language'] or (any(c not in SOURCE_CODES for c in receipt['source_language_candidates']) and not (receipt['source_language']=='zh' and han_text(source) and set(receipt['source_language_candidates'])<=HAN_LABELS) and not malagasy_hypotheses(receipt['source_language_candidates']))
        or receipt.get('license')!=LICENSE or receipt.get('human_reviewed') is not False
        or not isinstance(receipt.get('draft'),str) or not 1<=len(receipt['draft'])<=2600
        or not isinstance(receipt.get('roundtrip'),str) or not 1<=len(receipt['roundtrip'])<=2600):
        raise ValueError('Multilingual translation receipt mismatch')
    if receipt.get('declared_source')!=declared_source or (declared_source is not None and receipt['source_language']!=declared_source):raise ValueError('Declared source receipt mismatch')
    if 'normalized_source_sha256' in receipt:
        from .translation_calendar_evidence import normalized_source_identity
        if len(receipt['source_language_candidates'])!=1 or normalized_source_identity(source,receipt['source_language'],CODES.get(language))!={'normalized_source_sha256':receipt['normalized_source_sha256']}:
            raise ValueError('Normalized inference source receipt mismatch')
    if 'source_context_sha256' in receipt and (not isinstance(source_context,str) or not 1<=len(source_context)<=420 or source not in source_context or receipt['source_context_sha256']!=hashlib.sha256(source_context.encode('utf8')).hexdigest()):raise ValueError('Contextual language evidence mismatch')
    from .book_translation import _receipt_alignment
    rows=_receipt_alignment(source,receipt)
    if 'source_evidence_beam_retry' in receipt:
        from .translation_lexical_evidence import lexical_conflicts
        repairs=receipt['source_evidence_beam_retry'];seen=set()
        if not rows or len(receipt['source_language_candidates'])!=1 or not isinstance(repairs,list) or not repairs:
            raise ValueError('Invalid specialist beam retry evidence')
        for repair in repairs:
            if not isinstance(repair,dict) or set(repair)!={'unit','initial_draft','initial_issues','revised_issues'}:
                raise ValueError('Invalid specialist beam retry record')
            unit=repair['unit'];before=repair['initial_draft']
            if type(unit)!=int or not 0<=unit<len(rows) or unit in seen or not isinstance(before,str) or not 1<=len(before)<=2600:
                raise ValueError('Invalid specialist beam retry unit')
            seen.add(unit);row=rows[unit]
            check=lambda candidate:lexical_conflicts(row['source'],candidate,language,receipt,context=source_context or source)
            a,b=check(before),check(row['draft'])
            if not a or a!=repair['initial_issues'] or b!=repair['revised_issues'] or not set(b)<set(a):
                raise ValueError('Specialist beam retry evidence mismatch')
    return receipt

def invoke(language,source,cancelled=lambda:False,*,source_context=None,declared_source=None):
    return checked(_call('--translate',language,source,cancelled,**({'source_context':source_context} if source_context is not None else {}),**({'declared_source':declared_source} if declared_source is not None else {})),language,source,source_context=source_context,declared_source=declared_source)

if __name__=='__main__':
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    if len(sys.argv)!=2 or sys.argv[1] not in ('--available','--translate'):raise SystemExit('Invalid local translation request')
    packet=json.load(sys.stdin)
    if not {'language','source'}<=set(packet)<={'language','source','source_context','declared_source'}:raise ValueError('Invalid request fields')
    fn=available if sys.argv[1]=='--available' else translate_local
    print(json.dumps(fn(root_default(),packet['language'],packet['source'],source_context=packet.get('source_context'),declared_source=packet.get('declared_source')),ensure_ascii=True),flush=True)

