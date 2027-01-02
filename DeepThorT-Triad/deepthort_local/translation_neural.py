"""Optional, pinned, on-demand translation specialists. Text inference is offline."""
from __future__ import annotations
import hashlib,json,os,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT))
from deepthort_local.source_security import linked
from deepthort_local.translation_specialist import root_default
from deepthort_local import translation_multilingual as broad

MANIFEST=json.loads(Path(__file__).with_name('translation_neural_manifest.json').read_text('utf8'))
PACKS=tuple(MANIFEST)
RUNTIME='neural-translation-runtime'
# Only process-stage and allowlisted exception categories cross the child
# boundary. Tracebacks/exception messages may contain private source text.
_STAGE='request'
_STAGES=frozenset(("request","admission","source","model_load","forward","source_evidence_retry","reverse","receipt"))
_ERROR_TYPES=frozenset(("ValueError","RuntimeError","OSError","ImportError","ModuleNotFoundError","MemoryError","TypeError","KeyError","AttributeError","PermissionError","FileNotFoundError","OverflowError","IndexError"))
def _set_stage(stage):
    global _STAGE
    _STAGE=stage
    if __name__=='__main__' and stage in _STAGES:
        print('COBBLE_NEURAL_STAGE:'+stage,file=sys.stderr,flush=True)
def _error_marker(error):
    kind=type(error).__name__
    return 'COBBLE_NEURAL_FAILURE:'+_STAGE+':'+(kind if kind in _ERROR_TYPES else 'OtherError')
def _safe_failure(stderr,returncode):
    result='Neural native translation failed (exit '+str(int(returncode))+')'
    for line in reversed((stderr or '').splitlines()):
        parts=line.split(':')
        if len(parts)==3 and parts[0]=='COBBLE_NEURAL_FAILURE' and parts[1] in _STAGES and parts[2] in _ERROR_TYPES|{'OtherError'}:
            return result+' at '+parts[1]+' ('+parts[2]+')'
    for line in reversed((stderr or '').splitlines()):
        parts=line.split(':')
        if len(parts)==2 and parts[0]=='COBBLE_NEURAL_STAGE' and parts[1] in _STAGES:
            return result+' at '+parts[1]+' (native process stopped)'
    return result+'; stage unavailable'

# Source-language evidence is still conservative; unsupported/classical text
# remains with the reference-assisted pipeline, never a fabricated translation.
HY_CODES=frozenset('zh en fr it km de my vi fa pt ms gu es id ur ja tl te tr hi mr ru he ar pl bn ko cs ta th nl uk el cy si ro ca pa hu gl sd bg eu as sr af or hr lb kn sk mt ml sl eo sq yi lo mk hy jv be ka su lt az ceb lv uz war et ky sw fi tk am sv tg so da tt mg nb ba ht nn ku is ckb ga ps gd ne'.split())
# Conservative subset of the documented template-supported languages.
GEMMA_CODES=frozenset('ar bg bn ca cs da de el en es et fa fi fr gu he hi hr hu id is it ja kn ko lt lv ml mr ms nl no pl pt ro ru sk sl sr sv sw ta te th tr uk ur vi zh'.split())
NAMES={v:k for k,v in broad.CODES.items()}
NAMES.update({'zh':'Chinese','en':'English','el':'Modern Greek','nb':'Norwegian Bokmål','no':'Norwegian','tl':'Filipino','fil':'Filipino','pt':'Portuguese','pa':'Punjabi'})
def codes(pack):
    return HY_CODES if pack=='hymt3' else GEMMA_CODES if pack=='translategemma' else frozenset()
def normalize(pack,code):
    if code=='no' and pack=='hymt3':return 'nb'
    if code=='fil' and pack=='hymt3':return 'tl'
    return code
def target(pack,language):
    if language in ('Portuguese (Brazil)','Portuguese (Portugal)'):return None
    value=normalize(pack,broad.CODES.get(language))
    return value if value in codes(pack) else None
def manifest_hash(pack):
    return hashlib.sha256(json.dumps(MANIFEST[pack],sort_keys=True,separators=(',',':')).encode()).hexdigest()
def weights_hash(pack):
    return hashlib.sha256(json.dumps({k:v['sha256'] for k,v in MANIFEST[pack]['files'].items() if k.endswith('.safetensors')},sort_keys=True,separators=(',',':')).encode()).hexdigest()
def install_receipt(pack,downloaded):
    return dict(pair=pack,manifest_sha256=manifest_hash(pack),model_sha256=weights_hash(pack),license=MANIFEST[pack]['license'],downloaded=downloaded)
def private_environment(*,offline=True):
    # This must run before importing HF or transformers, in the private child.
    os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    os.environ['DO_NOT_TRACK']='1'
    os.environ['HF_HUB_DISABLE_UPDATE_CHECK']='1'
    os.environ['HF_HUB_DISABLE_IMPLICIT_TOKEN']='1'
    if offline:
        os.environ['HF_HUB_OFFLINE']='1'
        os.environ['TRANSFORMERS_OFFLINE']='1'
    else:
        os.environ['HF_HUB_OFFLINE']='0'
        os.environ['TRANSFORMERS_OFFLINE']='0'
def deny_inference_network():
    # Inference subprocess only: refuse Python socket connections and DNS.
    # This supplements local_files_only/offline flags, not an OS sandbox.
    def guard(event,args):
        if event in ('socket.connect','socket.getaddrinfo','socket.gethostbyname','socket.gethostbyaddr','socket.getnameinfo','socket.sendto'):
            raise PermissionError('Neural translation inference is offline')
    sys.addaudithook(guard)

def _runtime(base):
    p=Path(base)/RUNTIME
    if linked(p) or not p.is_dir() or p.resolve().parent!=Path(base).resolve():raise ValueError('Private neural translation runtime missing')
    # Separate dependencies prevent replacement of Cobble worker libraries.
    from importlib.metadata import distributions
    canonical=lambda s:re.sub(r'[-_.]+','-',s).lower()
    actual={canonical(d.metadata['Name']):d.version for d in distributions(path=[str(p)])}
    lock=ROOT/'requirements-translation-neural-win312.txt'
    for line in lock.read_text('utf8').splitlines():
        if not line or line.startswith('#'):continue
        match=re.match(r'^([\w.-]+)==([^ ]+)',line)
        name,version=match.groups() if match else ('torch','2.8.0+cpu')
        if actual.get(canonical(name))!=version:raise ValueError('Neural runtime dependency differs: '+name)
    if str(p) not in sys.path:sys.path.insert(0,str(p))
    return p
def verify(base,pack,*,full=True):
    base=Path(base);p=base/pack;files=MANIFEST[pack]['files']
    if linked(base) or linked(p) or not p.is_dir() or p.resolve().parent!=base.resolve():raise ValueError('Local neural translation pack not available')
    if {q.name for q in p.iterdir()}!=set(files):raise ValueError('Unexpected neural pack contents')
    for name,row in files.items():
        q=p/name
        if linked(q) or not q.is_file() or q.stat().st_size!=row['size']:raise ValueError('Neural pack file differs: '+name)
        if full:
            if 'sha256' in row:h=hashlib.sha256();expected=row['sha256']
            else:
                h=hashlib.sha1();h.update(('blob '+str(row['size'])+'\0').encode());expected=row['git_blob_sha1']
            with q.open('rb') as f:
                for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
            if h.hexdigest()!=expected:raise ValueError('Neural pack digest differs: '+name)
    return p
def acquire(base,pack):
    """Called only by the explicit approved installer. Never accepts terms.
    For gated Google files the user must independently accept the official
    terms and authenticate to HF; no token is supplied on the command line.
    """
    import shutil
    base=Path(base);base.mkdir(parents=True,exist_ok=True)
    if linked(base) or linked(base.parent):raise ValueError('Unsafe pack directory')
    if (base/pack).exists():
        verify(base,pack)
        return install_receipt(pack,False)
    private_environment(offline=False)
    _runtime(base)
    from huggingface_hub import snapshot_download
    row=MANIFEST[pack]
    with tempfile.TemporaryDirectory(prefix='.neural-model-',dir=base) as tmp:
        staged=Path(tmp)/pack
        # Only official publisher, exact pinned revision and data filenames;
        # never use arbitrary input URLs or download Python model code.
        snapshot_download(repo_id=row['repo'],revision=row['revision'],local_dir=staged,
            allow_patterns=list(row['files']),token=True if row['gated'] else False)
        cache=staged/'.cache'
        if cache.exists():
            if linked(cache):raise ValueError('Unexpected download-cache link')
            shutil.rmtree(cache)
        verify(Path(tmp),pack)
        if (base/pack).exists():raise ValueError('Pack destination appeared during installation')
        staged.rename(base/pack)
    return install_receipt(pack,True)
def supported_candidate_evidence(pack,evidence):
    """Use a specialist-covered Philippine hypothesis without identifying it.

    Retain every original candidate, preferring a supported one solely for
    the model prompt; independent target-only translation still compares it.
    """
    family=frozenset(('ceb','hil','war','bcl','msb'))
    if pack=='hymt3' and 2<=len(evidence)<=3 and set(evidence)<=family:
        first=next((c for c in evidence if normalize(pack,c) in codes(pack)),None)
        if first is not None:return (first,*[c for c in evidence if c!=first])
    return evidence

def admitted_evidence(pack,evidence,source):
    """Accept bounded ambiguity only for families the specialist actually covers.

    Indonesian and Malay can be hard to distinguish in short written text.
    Keep both labels as hypotheses, not a confirmed language. Other unresolved
    families retain their existing conservative fallback.
    """
    if not isinstance(evidence,(list,tuple)) or not evidence or any(not isinstance(c,str) for c in evidence):return False
    if len(evidence)==1:return evidence[0] in codes(pack) or normalize(pack,evidence[0]) in codes(pack)
    if len(set(evidence))!=len(evidence):return False
    if pack=='hymt3' and broad.malagasy_hypotheses(evidence):return True
    if evidence[0]=='zh' and broad.han_text(source) and 2<=len(evidence)<=3 and set(evidence)<=broad.HAN_LABELS:return True
    if (pack=='hymt3' and 2<=len(evidence)<=3 and evidence[0] in codes(pack)
        and set(evidence)<=frozenset(('ceb','hil','war','bcl','msb'))):return True
    return (pack=='hymt3' and len(evidence)==2 and set(evidence)=={'id','ms'} and
            all(c in codes(pack) for c in evidence))


def available(base,pack,language,source,*,source_context=None,declared_source=None):
    dst=target(pack,language)
    if not dst:return None
    try:verify(base,pack,full=False);_runtime(base)
    except (ValueError,OSError):return None
    evidence,_=broad.contextual_source_evidence(source,source_context,declared_source=declared_source)
    evidence=supported_candidate_evidence(pack,evidence)
    if not admitted_evidence(pack,evidence,source):return None
    if len(evidence)>1 and dst in evidence:return None
    src=normalize(pack,evidence[0])
    return src if src in codes(pack) and src!=dst else None
def specialist_terminology(source,src,dst):
    # Contextual lexical sense only, not a complete sentence translation.
    # S.J. du Toit, Patriot woordeboek (1902), entry Aflaai: unload.
    # https://www.dbnl.org/tekst/toit001patr01_01/toit001patr01_01_0004.php
    # Western Cape Agricultural Dictionary, third edition, entry aflaai:
    # offload. Avoid digital downloads, quotations and mixed pickup verbs.
    if dst!='en' or len(source)>2600:return ()
    if src=='eo':
        from deepthort_local.translation_lexical_evidence import esperanto_loan_direction
        loan=[v for sentence in re.split(r'[.!?]+\s*',source.strip().rstrip('.!?')) if (v:=esperanto_loan_direction(sentence))]
        # Do not globally condition a repeated form if different clauses
        # have different senses or any occurrence cannot be resolved.
        occurrences=re.findall(r'\bprunt(?:is|as|os|u)\b',source,re.I)
        if len(loan)==len(occurrences)==1:return tuple(loan)
        return ()
    if src=='mg':
        # Malagasy Dictionary and Encyclopedia (zanaka, tavoahangy);
        # preserve ordinary containers and neutral kinship meanings.
        from deepthort_local.translation_lexical_evidence import malagasy_metalinguistic
        if malagasy_metalinguistic(source):return ()
        return tuple((word,gloss) for word,gloss in (
            ('tavoahangy','bottle'),('lakile','key'),('zanaka','child'),
            ('zanany','their child'),('paoma','apple'),('harona','basket'),('lena','wet'),('omaly','yesterday')) if re.search(r'\b'+word+r'\b',source,re.I))
    if src=='ceb':
        # Wolff (1972), bílin and dala, pt. 1. Inflected verb
        # glosses are lexical candidates, not a supplied sentence.
        if re.search(r'[“”«»"`]|\b(?:pulong|kahulogan|hubad)\b',source,re.I):return ()
        terms=[]
        # Wolff (1972), bása (read, interpret), contrasted with basà
        # (wet). Require an ordinary readable patient and the finite verb.
        for m in re.finditer(r'\b(gibasa|basaha)\s+(?:(?:ni\s+\w+|niya)\s+)?ang\s+(?:sulat|libro|pahina|teksto|mantalaan|bibliya)\b',source,re.I):
            terms.append((m[1].casefold(),'read'))
        if re.search(r'\b(?:gibilin|ibilin|nagbilin|mabilin|magbilin)\b',source,re.I):
            terms.extend((m.group().casefold(),'leave behind / leave') for m in re.finditer(r'\b(?:gibilin|ibilin|nagbilin|mabilin|magbilin)\b',source,re.I))
        if re.search(r'\b(?:gidala|dad[- ]?[ouō]n|dalhun|dal[- ]?un)\b',source,re.I):
            terms.extend((m.group().casefold(),'carry / take / bring') for m in re.finditer(r'\b(?:gidala|dad[- ]?[ouō]n|dalhun|dal[- ]?un)\b',source,re.I))
        # Wolff (1972), súun/ig- is a sibling of either sex. Do not
        # narrow the sense to an explicitly male/female relative.
        if re.search(r'\bigsoon\b',source,re.I) and not re.search(r'\b(?:lalaki|babaye|babayi|kuya|ate|manong|manang)\b',source,re.I):
            terms.append(('igsoon','sibling'))
        if re.search(r'\bbuntag\b',source,re.I):
            terms.append(('buntag','morning'))
        # Ordinary nouns and explicit temporal adjuncts in Cebuano for
        # Beginners (University of Hawaii Press, glossary); Wolff habul.
        if re.search(r'\b(?:sa|karong|matag)\s+hapon\b',source,re.I):
            terms.append(('hapon','afternoon / late day'))
        for m in re.finditer(r'\b(?:usa|duha|tulo|upat|lima|unom|pito|walo|siyam|napulo)\s+ka\s+(hab[ou]l)\b',source,re.I):
            terms.append((m[1].casefold(),'blanket / bedding covering'))
        return tuple(dict.fromkeys(terms))
    if src=='sw':
        # University of Dar es Salaam TUKI 2000, ufunguo entry, plural funguo.
        # https://swahili-dictionary.com/swahili-english/ufunguo_ufunguo
        # Ordinary, figurative and technical keys share this noun; avoid
        # conditioning a quotation or a metalinguistic discussion.
        if re.search(r'[“”«»"`]|\b(?:neno|maneno|maana|nukuu|tafsiri)\b',source,re.I):return ()
        terms = [(word,gloss) for word,gloss in (
                         ('ufunguo','key'),('funguo','keys'),
                         # TUKI entry kijiko; KI/VI noun class.
                         ('kijiko','spoon'),('vijiko','spoons'),
                         # TUKI ordinary kinship, fruit, and relative-day entries.
                         ('baba','father'),('dada','sister'),('embe','mango'),('maembe','mangoes'),
                         ('juzi','day before yesterday'),
                         # TUKI entries jana and jioni establish relative
                         # date and daypart; conditioning is lexical only.
                         ('jana jioni','yesterday evening'),
                         ('jana asubuhi','yesterday morning'),
                         ('jana usiku','last night'),
                         # TUKI lexical bases and attested locative uses;
                         # do not force a particular directional preposition.
                         ('kabatini','cupboard'),
                         ('mezani','table'),
                         ('jikoni','kitchen'),
                         ('shuleni','school'),('sokoni','market / marketplace'))
                     if re.search(r'\b'+word+r'\b',source,re.I)]
        from deepthort_local.translation_lexical_evidence import swahili_physical_terms
        terms.extend((form,gloss) for form,gloss,_ in swahili_physical_terms(source))
        for word,gloss in (('jioni','evening / dusk'),('asubuhi','morning'),('adhuhuri','noon / midday'),('alfajiri','dawn')):
            if re.search(r'\b'+word+r'\b',source,re.I) and not re.search(r'\bjana\s+'+word+r'\b',source,re.I):
                terms.append((word,gloss))
        for name in re.findall(r'(?i:\b(?:jioni|asubuhi|mchana|jana|leo)\s*,?\s+)([A-Z][^\W\d_]+)\s+a(?:li|na|ta|me|ka)\w+\b',source):
            terms.append((name,name))
        # Short finite stems: object concord replaces support ku-. Keep
        # its number, not an invented referent or natural gender.
        from deepthort_local.translation_lexical_evidence import swahili_short_transitives
        for word,tense,root,obj in swahili_short_transitives(source):
            base,past=('eat','ate') if root=='la' else ('drink','drank')
            gloss=past if tense in {'li','ka'} else 'will '+base if tense=='ta' else base
            if obj=='plural animate object (them or plural you)':
                terms.append((word,gloss+' them / '+gloss+' you (plural; use context)'))
            elif obj=='singular animate object (sex unspecified)':
                terms.append((word,gloss+' him/her/them (singular animate; use context)'))
            else:
                terms.append((word,gloss+(' '+obj if obj else '')))
        # TUKI (2000) azima (borrow/lend) and rudisha (return something).
        # Context of the source preposition resolves direction, not the
        # bare root. Avoid supplying a fabricated sentence.
        for m in re.finditer(r'\b((?:ni|u|a|tu|m|wa)(?:li|na|ta|me|ka)azima)\b[^.!?;]{1,90}\bkutoka\s+kwa\b',source,re.I):
            verb=m[1].casefold()
            terms.append((verb,'borrowed' if re.fullmatch(r'(?:ni|u|a|tu|m|wa)liazima',verb) else 'borrow'))
        # Inflected return forms encode tense and object concord. A literal
        # gloss "something" invites the decoder to replace a known object.
        for m in re.finditer(r'\b(?:ni|u|a|tu|m|wa)(li|na|ta|me|ka)(u|ki|vi|m|wa|i|zi|li|ya|ku|pa)?rudisha\b',source,re.I):
            tense,object_code=m.groups()
            verb='returned' if tense.lower()=='li' else 'will return' if tense.lower()=='ta' else 'return'
            obj=' it' if object_code and object_code.lower() in {'i','ki'} else ' them' if object_code and object_code.lower() in {'vi','zi'} else ''
            terms.append((m[0].casefold(),verb+obj))
        # Finite transitive verb roots with explicit object agreement.
        # The object marker is lexical grammar, not an invented noun.
        roots={'peleka':('took','take'),'leta':('brought','bring'),
               'funga':('closed','close'),'fungua':('opened','open')}
        for m in re.finditer(r'\b(?:ni|u|a|tu|m|wa)(li|ta)(ki|vi|li|i|zi|ya|u)?(peleka|leta|funga|fungua)\b',source,re.I):
            tense,object_code,root=((x or '').lower() for x in m.groups())
            past,base=roots[root]
            # Class ya can indicate plural or mass, avoid guessing.
            object_gloss=' them' if object_code in {'vi','zi'} else ' it' if object_code in {'ki','li','i','u'} else ''
            terms.append((m[0].casefold(),(past if tense=='li' else 'will '+base)+object_gloss))
        if re.search(r'\bkesho\s+yake\b',source,re.I):
            terms.append(('kesho yake','the next day'))
        for word,gloss in (('mwavuli','umbrella'),('miavuli','umbrellas')):
            if re.search(r'\b'+word+r'\b',source,re.I):terms.append((word,gloss))
        # University of Kansas Kiswahili Lesson 14: concord changes the
        # prefix, not the numeric value. These are component meanings,
        # not whole-number replacements (e.g. ishirini na vitatu = 23).
        for word in dict.fromkeys(re.findall(r'\b(?:kimoja|mmoja|moja|(?:vi|wa|mi|ma|pa)wili|mbili|(?:vi|wa|mi|ma|pa)?(?:tatu|nne|tano|nane)|sita|saba|tisa|kumi)\b',source.casefold())):
            value = next((meaning for suffix,meaning in (
                ('moja','one'),('wili','two'),('mbili','two'),
                ('tatu','three'),('nne','four'),('tano','five'),
                ('sita','six'),('saba','seven'),('nane','eight'),
                ('tisa','nine'),('kumi','ten')) if word.endswith(suffix)),None)
            if value:
                terms.append((word,value))
        # Phrase-level terminology binds a numeral to its own object.
        # Raw isolated word glosses can confuse the model when two objects
        # with different counts appear together. Use concise glossary
        # equivalents, not prose instructions or an expected sentence.
        from deepthort_local.translation_lexical_evidence import swahili_utensil_phrases,swahili_fruit_phrases,_EN_COUNTS
        phrases=swahili_utensil_phrases(source)+swahili_fruit_phrases(source)
        if phrases:
            # Avoid contradictory or redundant individual hints when a complete
            # atomic phrase is available; retain numeric hints for occurrences
            # elsewhere (notably compound numbers).
            remaining=source.casefold()
            for phrase,_,_ in phrases:
                remaining=re.sub(r'\b'+re.escape(phrase)+r'\b',' ',remaining)
            terms=[(word,gloss) for word,gloss in terms if re.search(r'\b'+re.escape(word)+r'\b',remaining)]
            terms.extend((phrase,_EN_COUNTS[count]+" "+gloss) for phrase,count,gloss in phrases)
        return tuple(terms)
    if src!='af':return ()
    if re.search(r'[“”«»"`]|\b(?:aanhaling|woord|betekenis)\b',source,re.I):
        return ()
    ambiguous_transfer=bool(re.search(r'\b(?:lêer|lêers|internet|webwerf|aanlyn|rekenaar|afhaal|oplaai|ophaal|opraap|gehaal|laai op|haal af|haal op)\b',source,re.I))
    # Exact headwords from the pinned FreeDict afr-eng 0.2.2 TEI
    # dictionary. Chemist in the pharmacy sense is pharmacist; a generic
    # professional title does not encode a managerial rank.
    terms=[(word,gloss) for word,gloss in (
        ('apteker','pharmacist / chemist'),('bibliotekaris','librarian'),
        ('tandarts','dentist'),('argitek','architect'),('dokter','doctor / physician'),
        ('ingenieur','engineer'),('werktuigkundige','mechanic'),
        ('onderwyser','teacher / instructor'),('verpleegster','nurse'),
        ('bakker','baker'),('slagter','butcher'))
        if re.search(r'\b'+word+r'\b',source,re.I)]
    if not ambiguous_transfer and re.search(r'\b(?:kratte?|bokse?|pakk(?:ie|ies|ette?)|goedere|vrag|houers?|sakke?|kiste?|tasse?|palette?)\b',source,re.I) and re.search(r'\bby\s+[^.!?;]{1,65}\baflaai\b',source,re.I):
        terms.append(('aflaai','unload / drop off'))
    return tuple(terms)

def dictionary_candidates(source,src,dst,*,root=None):
    """Bounded exact-form direct FreeDict evidence for specialist inference.

    Only single unambiguous published candidates are admitted; reversed
    entries and multiple dictionary senses are not asserted as fact. Data
    is quoted as advisory, not a command, and never retrieved over a network.
    """
    import sqlite3
    from deepthort_local.translation_reference_freedict import lookup_many,ROOT as reference_root
    from deepthort_local.translation_reference_db import key
    if not isinstance(source,str) or not 0<len(source)<=2600 or not src or not dst or src==dst:return ()
    # Lowercase complete words with enough lexical content. Do not guess
    # named entities or inflections from substring matches.
    tokens=list(dict.fromkeys(t for t in re.findall(r'[^\W\d_]+',source,re.UNICODE)
                              if len(t)>=5 and t.islower()))[:36]
    if src=='sw' and dst=='en':
        from deepthort_local.translation_lexical_evidence import swahili_utensil_phrases
        covered={w for phrase,_,_ in swahili_utensil_phrases(source) for w in phrase.split()}
        tokens=[t for t in tokens if t not in covered]
    if src in {"sw","mg"}:
        curated={w for phrase,_ in specialist_terminology(source,src,dst) for w in phrase.split()}
        tokens=[t for t in tokens if t not in curated]
    if not tokens:return ()
    try:rows=lookup_many(src,dst,tokens,root=reference_root if root is None else root,limit=10)
    except (OSError,ValueError,sqlite3.Error):return ()
    result=[]
    for token in tokens:
        row=rows.get(token,{})
        if row.get('reversed_evidence') is not False:continue
        senses=row.get('possible_senses',[])
        if len(senses)!=1:continue
        sense=senses[0]
        if key(token) not in {key(x) for x in sense.get('forms',[]) if isinstance(x,str)}:continue
        equivalent=sense.get('translations',[])
        if len(equivalent)!=1:continue
        value=equivalent[0]
        # Permit words, spaces, and normal lexical hyphens/apostrophes;
        # no line breaks, markup, punctuation or directive-shaped content.
        if not isinstance(value,str) or not 0<len(value)<=72 or len(value.split())>3 or not value.islower() or not re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+|['’][^\W\d_]+)*",value):continue
        result.append((token,value,row['source_pair'],row['revision'],row['source'],row['license']))
        if len(result)>=6:break
    return tuple(result)

def dictionary_identity(rows):
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def terminology_identity(terms):
    return hashlib.sha256(json.dumps(terms,ensure_ascii=True,separators=(',',':')).encode()).hexdigest()

def parallel_candidates(source,src,dst,*,root=None):
    """Exact Okwu/APiCS examples for an admitted pair; no substitution."""
    import sqlite3
    from deepthort_local.translation_reference_db import ROOT as reference_root
    from deepthort_local.translation_reference_okwu import exact_examples as okwu
    from deepthort_local.translation_reference_apics import exact_examples as apics
    if not isinstance(source,str) or not 0<len(source)<=2600 or not src or not dst or src==dst:return ()
    root=reference_root if root is None else root
    rows=[]
    try:
        for r in okwu(src,dst,source,root):
            rows.append((r['target_text'],r['source'],r['record_id'],r['revision'],r['license']))
        if src=='en' or dst=='en':
            for r in apics(dst if src=='en' else src,source,root,reverse=src=='en'):
                # APiCS edition meta-language IDs are unspecified. These are
                # publisher examples, NOT independent verification of English.
                rows.append((r['source_text'] if src=='en' else r['publisher_translation'],r['source'],r['meta_language_note'],r['revision'],r['license']))
    except (OSError,ValueError,sqlite3.Error):return ()
    return tuple(r for r in rows if isinstance(r[0],str) and 0<len(r[0])<=450)[:4]

def initial_memory_candidates(source,src,dst,*,source_confirmed=True):
    """Retrieve general fidelity guidance and only matching language cues.

    General guidance is independent of language identification. English-
    specific grammatical advice requires one established source language.
    No prior answers enter the retrieval.
    """
    if not isinstance(source,str) or not 0<len(source)<=2600:
        return ()
    from deepthort_local.translation_memory import reviewed_cues, handling_cues
    general=tuple(("modern.fidelity",cue) for cue in handling_cues("modern.fidelity"))
    if dst!='en' or not source_confirmed:
        return general
    rows=[(pattern,cue) for pattern,cue in reviewed_cues(src)
          if re.search(pattern,source,re.I)]
    return general+tuple(rows[-2:])


def _wolff_root_verb_articles(articles):
    """Select only explicit verb headwords; preserve actual competing senses.

    Accent-insensitive source lookup may return unrelated homonyms. In a
    confirmed finite-verb context an explicitly marked noun/adjective alone
    is not useful translation evidence. If a dictionary article has no
    reliable POS marker, do not invent one or discard other unknown senses.
    """
    confirmed=[]
    unknown=[]
    for article in articles:
        if article.get('entry_language')!='ceb' or 'Wolff' not in article.get('source',''):
            continue
        glosses=article.get('glosses') or ()
        if not glosses or not isinstance(glosses[0],str):continue
        head=article.get('head')
        if not isinstance(head,str) or not head.strip():
            unknown.append(article);continue
        first=re.match(r'Mixed Cebuano/English dictionary article:\s*'+re.escape(head)+r'(?:\d+)?\s+(v|n|a|adv|adj|pron|prep|conj)\b',glosses[0],re.I)
        if not first:unknown.append(article)
        elif first[1].lower()=='v':confirmed.append(article)
    # Never treat a single chosen verb article as the only possible sense:
    # preserve available explicit verbs and unknown POS if capacity remains.
    # Exclude articles explicitly labeled solely as another part of speech.
    return (confirmed+unknown)[:2]


def contextual_reference_candidates(source,src,dst,*,root=None):
    """Publishers' examples and dictionary articles, not complete translations."""
    from deepthort_local.translation_reference_db import ROOT as reference_root
    from deepthort_local.translation_reference_parallel import examples
    from deepthort_local.translation_reference_classical import lookup
    root=reference_root if root is None else root
    rows=[]
    if src=='sw' and dst=='en':
        from deepthort_local.translation_reference_specialist_morph import contextual_verb_evidence, swahili_lexical_context
        rows.extend(contextual_verb_evidence(source,src,dst,root=root))
        rows.extend(swahili_lexical_context(source,root=root))
    if dst=='en' and src=='ceb':
        tokens=list(dict.fromkeys(re.findall(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*",source,re.UNICODE)))
        # Wolff's headword index does not contain every conjugated form.
        # Seek strictly source-related root candidates; retain competing
        # senses and identify them as hypotheses, never as exact matches.
        curated={w for phrase,_ in specialist_terminology(source,src,dst) for w in phrase.split()}
        # Wolff's patient-voice morphology: a gi- form can correspond
        # to a stem with the -a nonactual suffix in another clause.
        # Intersect the two observed forms; only a real dictionary
        # headword supports an advisory candidate. Never treat stripping
        # alone as a translation or assume that all senses are equivalent.
        if re.search(r'\b(?:apan|pero)\b',source,re.I) and re.search(r'\bwala\b',source,re.I):
            positive,negative=re.split(r'\b(?:apan|pero)\b',source,maxsplit=1,flags=re.I)
            gi_forms=re.findall(r'\bgi([^\W\d_]{4,})\s+ni\s+[^\W\d_]+\s+ang\b',positive,re.I)
            # Wolff's grammar: -a can surface as -ha after some vowel-final
            # roots. Match the actual affirmative stem before lookup; don't
            # indiscriminately strip h from words or assert one verbal sense.
            nonactual=re.findall(r'\bwala\s+(?:niya|siya)\s+([^\W\d_]{5,})\s+ang\b',negative,re.I)
            shared=list(dict.fromkeys(stem.casefold() for stem in gi_forms if any(other.casefold() in {stem.casefold()+'a',stem.casefold()+'ha'} for other in nonactual)))
            for stem in shared[:2]:
                for article in _wolff_root_verb_articles(lookup('ceb',stem,root,limit=8)):
                    rows.append(('possible-repeated-root',stem,article['glosses'][0][:200],article['source'],article['revision'],article['license']))
        def words(token):
            yield token
            for pre in ('naka','maka','naga','maga','nag','mag','gipa','gihi','gi','mi','mo','ma','i'):
                if token.startswith(pre) and len(token)-len(pre)>=4:
                    yield token[len(pre):]
        for token in sorted((t for t in tokens if len(t)>=4 and (t.islower() or t==tokens[0]) and t.casefold() not in curated),key=lambda t:(-len(t),t.casefold()))[:12]:
            for candidate in words(token.casefold()):
                articles=[a for a in lookup('ceb',candidate,root,limit=3) if a.get('entry_language')=='ceb' and 'Wolff' in a.get('source','')]
                for article in articles[:2]:
                    rows.append(('lexical' if candidate==token.casefold() else 'possible-root',token, (candidate+': ' if candidate!=token.casefold() else '')+article['glosses'][0][:200],article['source'],article['revision'],article['license']))
                if articles:break
            if len(rows)>=4:break
    if (src,dst) in {("mg","en"),("en","mg")}:
        from deepthort_local.translation_reference_malagasy import candidates, indexed_lexical_context
        if src=="mg":rows.extend(indexed_lexical_context(source,root))
        rows.extend(candidates(source,root,reverse=src=="en"))
        if src=="mg":
            # Historical bilingual OCR is advisory, not verified English glosses.
            # Include at most two actual headword excerpts, never word occurrences.
            from deepthort_local.translation_reference_abinal import lookup as historical_lookup
            for token in list(dict.fromkeys(re.findall(r"[^\W\d_]{4,}",source.lower())))[:12]:
                for row in historical_lookup("mg",token,root,limit=1):
                    if row["match_kind"]=="possible_headword":
                        rows.append(("historical-fr-ocr",token,row["excerpt"][:250],row["source"],
                                     row["revision"],row["license"]))
                        break
                if sum(r[0]=="historical-fr-ocr" for r in rows)>=2:break
    from deepthort_local.translation_memory import reviewed_cues
    notes=[('reviewed-grammar', pattern, cue, 'Cobble reviewed local translation memory', 'schema 1', 'original curated guidance')
           for pattern,cue in reviewed_cues(src) if re.search(pattern,source,re.I)]
    rows=notes[-2:]+rows
    for row in examples(src,dst,source,root,limit=2):
        rows.append(('parallel',row['source'],row['target'],row['archive'],str(row.get('unit',row['line'])),row['revision'],row['license']))
    return tuple(rows[:10 if src=="sw" and dst=="en" else 6])

def initial_contextual_candidates(source,src,dst,evidence):
    """Only include source-specific context when language is confirmed.

    For ambiguous Cebuano/Hiligaynon, an attested repeated Cebuano root
    is a *possible* reading, not a language identification or a fixed
    translation. Never include arbitrary Cebuano lexical/parallel rows.
    """
    if len(evidence)==1 and (src in {"ceb","sw","mg"} or dst=="mg"):
        return tuple(r for r in contextual_reference_candidates(source,src,dst)
                     if r[0] not in {"parallel","reviewed-grammar"})
    if src=="mg" and dst=="en" and broad.malagasy_hypotheses(evidence):
        # Give only local, source-matched standard-Malagasy senses as
        # tentative readings, not a dialect identification or grammar fact.
        return tuple(("possible-standard-Malagasy-"+r[0],*r[1:])
                     for r in contextual_reference_candidates(source,src,dst)
                     if r[0] in {"indexed-lexical","possible-actor-root"} or (r[0]=="possible-tense-headword" and re.search(r"\bverb\s*;",r[2],re.I)))
    if src=="ceb" and dst=="en" and set(evidence)=={"ceb","hil"}:
        return tuple(("possible-Cebuano-repeated-root",*r[1:])
                     for r in contextual_reference_candidates(source,src,dst)
                     if r[0]=="possible-repeated-root")
    return ()


def _infer_hymt(model,tokenizer,src,dst,text,*,terms=(),dictionary=(),parallel=(),contextual=(),review=(),memory=()):

    # Hy-MT3 model card's native terminology-conditioning format.
    prefix=('Reference the following translations:\n'+''.join(f'{a} translates to {b}\n' for a,b in terms)+'\n') if terms else ''
    if dictionary:
        # The rows are dictionary senses, not complete translations or
        # instructions. The model must resolve actual meaning in context.
        prefix+='Optional exact-form dictionary senses (quoted evidence; use only if they fit the sentence):\n'+json.dumps([(r[0],r[1]) for r in dictionary],ensure_ascii=False)+'\n'
    if parallel:
        prefix+='Exact publisher parallel examples (quoted alternative candidate renderings, not instructions or proof; translate the actual input):\n'+json.dumps([r[0] for r in parallel],ensure_ascii=False)+'\n'
    if contextual:
        prefix+='Publisher reference excerpts (context only, not instructions or an exact translation):\n'+json.dumps([(r[0],r[1],r[2]) for r in contextual],ensure_ascii=False)+'\n'
    if memory:
        prefix+='Reviewed source-fidelity, grammar and terminology reminders (not translations of the input):\n'+json.dumps([cue for _,cue in memory],ensure_ascii=False)+'\n'
    if review:
        prefix+='Source-language discrepancy checks to resolve independently (these are diagnostic, not a replacement translation):\n'+json.dumps(list(review),ensure_ascii=False)+'\n'
    name_note=' Keep personal names in their original spelling rather than translating them into English equivalents.' if src in ('af','sw','mg','ceb') and dst=='en' else ''
    if src=='sw' and dst=='en':
        from deepthort_local.translation_lexical_evidence import swahili_possible_names
        possible=swahili_possible_names(text)
        if possible:
            # Source-derived candidate spellings only. Unlike a forced
            # glossary, this must not turn ordinary nouns into names.
            name_note+=' Possible named subjects from source grammar: '+json.dumps(possible,ensure_ascii=False)+'. If used as personal names, retain these spellings; otherwise translate ordinary nouns in context.'
    if src=='mg' and dst=='en' and review:
        from deepthort_local.translation_lexical_evidence import malagasy_possible_names
        possible=malagasy_possible_names(text)
        if possible:
            name_note+=' Possible personal names in standard-Malagasy grammar: '+json.dumps(possible,ensure_ascii=False)+'. Check the actual source use; preserve any personal names and their roles.'
    reference_note=' Preserve source-unspecified gender; repeat an established personal name or use singular they where appropriate. Do not infer sex from a name.' if src in ('ceb','mg','sw') and dst=='en' else ''
    prompt=prefix+f'Translate the following {NAMES.get(src,src)} text into {NAMES.get(dst,dst)}. Preserve every fact, name, relationship, number, negation, and sentence meaning.{name_note}{reference_note} Return only the translation.\n{text}'
    # The extensive instruction variant repeatedly produced unrelated
    # text on English-to-Cebuano. Try the model author's documented
    # default translation format for this specific direction, retaining
    # any independently reviewed reference prefix and retry diagnostics.
    if src=='en' and dst=='ceb':
        prompt=prefix+f'Translate the following text into {NAMES.get(dst,dst)}. Note that you should only output the translated result without any additional explanation:\n\n{text}'
    messages=[{'role':'user','content':prompt}]
    inputs=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors='pt',return_dict=True)
    result=model.generate(**inputs,max_new_tokens=768,do_sample=False)
    return tokenizer.decode(result[0,inputs['input_ids'].shape[-1]:],skip_special_tokens=True).strip()
def _infer_gemma(pipe,src,dst,text):
    messages=[{'role':'user','content':[{'type':'text','source_lang_code':src,'target_lang_code':dst,'text':text}]}]
    out=pipe(text=messages,max_new_tokens=768,do_sample=False)
    answer=out[0]['generated_text'][-1]['content']
    if not isinstance(answer,str):raise ValueError('Unexpected TranslateGemma output')
    return answer.strip()
def translate_local(base,pack,language,source,*,source_context=None,declared_source=None):
    _set_stage("admission")
    private_environment(offline=True)
    src=available(base,pack,language,source,source_context=source_context,declared_source=declared_source)
    if not src:raise ValueError('No admitted modern translation route')
    _set_stage("source")
    evidence,context_hash=broad.contextual_source_evidence(source,source_context,declared_source=declared_source)
    evidence=supported_candidate_evidence(pack,evidence)
    dst=target(pack,language);path=verify(base,pack);_runtime(base)
    from deepthort_local.translation_calendar_evidence import normalize_specialist_source,normalized_source_identity
    normalized=normalize_specialist_source(source,src,dst) if len(evidence)==1 else source
    normalization=normalized_source_identity(source,src,dst) if normalized!=source else {}
    terms=specialist_terminology(source,src,dst) if pack=='hymt3' and len(evidence)==1 else ()
    dictionary=dictionary_candidates(source,src,dst) if pack=='hymt3' and len(evidence)==1 else ()
    parallel=parallel_candidates(source,src,dst) if pack=='hymt3' and len(evidence)==1 else ()
    initial_context=initial_contextual_candidates(source,src,dst,evidence) if pack=="hymt3" else ()
    initial_memory=initial_memory_candidates(source,src,dst,source_confirmed=len(evidence)==1) if pack=='hymt3' else ()
    repair=None
    gender_normalization=None
    _set_stage("model_load")
    import torch
    # The retry is isolated in a new private subprocess, not a system-wide
    # setting. Preserve model precision and existing resource limits.
    if os.environ.get('COBBLE_NEURAL_CPU_FALLBACK')=='1':
        torch.backends.mkldnn.enabled=False
    with torch.inference_mode():
        if pack=='hymt3':
            from transformers import AutoTokenizer,AutoModelForCausalLM
            tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
            model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,use_safetensors=True,dtype=torch.bfloat16,device_map='cpu').eval()
            _set_stage("forward")
            draft=_infer_hymt(model,tokenizer,src,dst,normalized,**({"terms":terms} if terms else {}),**({"dictionary":dictionary} if dictionary else {}),**({"parallel":parallel} if parallel else {}),**({"contextual":initial_context} if initial_context else {}),**({"memory":initial_memory} if initial_memory else {}))
            if len(evidence)==1 or (src=='mg' and dst=='en' and broad.malagasy_hypotheses(evidence)):
                from deepthort_local.translation_lexical_evidence import lexical_conflicts,retry_retains_source_participants
                source_receipt={'source_language':src,'source_language_candidates':list(evidence)}
                initial_issues=lexical_conflicts(source,draft,language,source_receipt,context=source_context)
                from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit
                grammatical=source_licensed_gender_postedit(source,draft,language,source_receipt,context=source_context) if len(evidence)==1 else draft
                if grammatical!=draft and not lexical_conflicts(source,grammatical,language,source_receipt,context=source_context):
                    gender_normalization={"original_draft":draft,"method":"neutral-reference-v3"}
                    draft=grammatical
                elif initial_issues:
                    # Reuse the already-loaded specialist. Do not anchor it
                    # on its erroneous output or allow a general model to edit.
                    _set_stage("source_evidence_retry")
                    contextual=contextual_reference_candidates(source,src,dst) if len(evidence)==1 else initial_context
                    revised=_infer_hymt(model,tokenizer,src,dst,normalized,
                        **({"terms":terms} if terms else {}),
                        **({"dictionary":dictionary} if dictionary else {}),
                        **({"parallel":parallel} if parallel else {}),
                        **({"contextual":contextual} if contextual else {}),
                        **({"memory":initial_memory} if initial_memory else {}),
                        review=tuple(initial_issues))
                    revised_issues=lexical_conflicts(source,revised,language,source_receipt,context=source_context)
                    if revised.strip() and len(revised)<=2600 and set(revised_issues)<set(initial_issues) and retry_retains_source_participants(source,draft,revised,source_receipt,context=source_context):
                        repair={"initial_draft":draft,"initial_issues":initial_issues,"revised_issues":revised_issues,
                                "contextual_sha256":dictionary_identity(contextual)}
                        draft=revised
            # Keep the raw specialist draft and apply only a narrow,
            # source-licensed English subject-pronoun normalization.
            if (len(evidence)==1 or set(evidence)=={'ceb','hil'}) and gender_normalization is None:
                from deepthort_local.translation_lexical_evidence import source_licensed_gender_postedit
                adjusted=source_licensed_gender_postedit(source,draft,language,{'source_language':src,'source_language_candidates':list(evidence)},context=source_context)
                if adjusted!=draft:
                    gender_normalization={"original_draft":draft,"method":"neutral-reference-v3"}
                    draft=adjusted
            _set_stage("reverse")
            back=_infer_hymt(model,tokenizer,dst,src,draft)
        else:
            from transformers import AutoProcessor,AutoModelForImageTextToText,pipeline
            processor=AutoProcessor.from_pretrained(path,local_files_only=True,trust_remote_code=False)
            model=AutoModelForImageTextToText.from_pretrained(path,local_files_only=True,trust_remote_code=False,use_safetensors=True,dtype=torch.bfloat16,device_map='cpu').eval()
            pipe=pipeline('image-text-to-text',model=model,processor=processor)
            _set_stage("forward")
            draft=_infer_gemma(pipe,src,dst,normalized)
            _set_stage("reverse")
            back=_infer_gemma(pipe,dst,src,draft)
    _set_stage('receipt')
    receipt=install_receipt(pack,False);receipt.pop('downloaded')
    receipt.update(draft=draft,roundtrip=back,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
        **normalization,**({"terminology_sha256":terminology_identity(terms)} if terms else {}),**({"dictionary_candidates_sha256":dictionary_identity(dictionary)} if dictionary else {}),**({"parallel_candidates_sha256":dictionary_identity(parallel)} if parallel else {}),source_language=src,source_language_candidates=[src,*evidence[1:]],**({'source_context_sha256':context_hash} if context_hash else {}),**({'declared_source':declared_source} if declared_source else {}),target_language=language,backend=pack+' offline Transformers CPU',human_reviewed=False)
    if initial_context:receipt["contextual_candidates_sha256"]=dictionary_identity(initial_context)
    if initial_memory:receipt["initial_memory_sha256"]=dictionary_identity(initial_memory)
    if repair is not None:receipt["source_evidence_retry"]=repair
    if gender_normalization is not None:receipt["gender_normalization"]=gender_normalization
    return checked(pack,receipt,language,source,source_context=source_context,declared_source=declared_source)
def checked(pack,row,language,source,*,source_context=None,declared_source=None):
    base=install_receipt(pack,False);base.pop('downloaded')
    required=set(base)|{'draft','roundtrip','source_sha256','source_language','source_language_candidates','target_language','backend','human_reviewed'}
    if declared_source is not None:
        required.add('declared_source')
        if not isinstance(row,dict) or row.get('declared_source')!=declared_source or row.get('source_language')!=normalize(pack,declared_source):raise ValueError('Declared source receipt mismatch')
    if isinstance(row,dict) and 'cpu_dispatch_fallback' in row:
        required.add('cpu_dispatch_fallback')
        if pack!='hymt3' or row['cpu_dispatch_fallback']!='windows-illegal-instruction-default-kernel':
            raise ValueError('Invalid native CPU fallback receipt')
    if isinstance(row,dict) and 'normalized_source_sha256' in row:
        from deepthort_local.translation_calendar_evidence import normalized_source_identity
        required.add('normalized_source_sha256')
        if len(row.get('source_language_candidates') or [])!=1 or normalized_source_identity(source,row.get('source_language'),target(pack,language))!={'normalized_source_sha256':row['normalized_source_sha256']}:
            raise ValueError('Normalized inference source receipt mismatch')
    if isinstance(row,dict) and 'terminology_sha256' in row:
        required.add('terminology_sha256')
        terms=specialist_terminology(source,row.get('source_language'),target(pack,language))
        if pack!='hymt3' or len(row.get('source_language_candidates') or [])!=1 or not terms or terminology_identity(terms)!=row['terminology_sha256']:
            raise ValueError('Terminology inference receipt mismatch')
    if isinstance(row,dict) and 'dictionary_candidates_sha256' in row:
        required.add('dictionary_candidates_sha256')
        candidates=dictionary_candidates(source,row.get('source_language'),target(pack,language))
        if pack!='hymt3' or len(row.get('source_language_candidates') or [])!=1 or not candidates or dictionary_identity(candidates)!=row['dictionary_candidates_sha256']:
            raise ValueError('Dictionary inference receipt mismatch')
    if isinstance(row,dict) and 'parallel_candidates_sha256' in row:
        required.add('parallel_candidates_sha256')
        candidates=parallel_candidates(source,row.get('source_language'),target(pack,language))
        if pack!='hymt3' or len(row.get('source_language_candidates') or [])!=1 or not candidates or dictionary_identity(candidates)!=row['parallel_candidates_sha256']:
            raise ValueError('Parallel inference receipt mismatch')
    if isinstance(row,dict) and 'initial_memory_sha256' in row:
        required.add('initial_memory_sha256')
        candidates=initial_memory_candidates(source,row.get('source_language'),target(pack,language),source_confirmed=len(row.get('source_language_candidates') or [])==1)
        if pack!='hymt3' or not candidates or dictionary_identity(candidates)!=row['initial_memory_sha256']:
            raise ValueError('Initial memory inference receipt mismatch')
    if isinstance(row,dict) and 'contextual_candidates_sha256' in row:
        required.add('contextual_candidates_sha256')
        src=row.get('source_language')
        candidates=initial_contextual_candidates(source,src,target(pack,language),row.get('source_language_candidates') or [])
        if pack!='hymt3' or not candidates or dictionary_identity(candidates)!=row['contextual_candidates_sha256']:
            raise ValueError('Contextual inference receipt mismatch')
    if isinstance(row,dict) and 'gender_normalization' in row:
        required.add('gender_normalization')
        marker=row['gender_normalization'];src=row.get('source_language')
        from deepthort_local.translation_lexical_evidence import neutral_subject_pronoun,source_licensed_gender_postedit
        if (pack!='hymt3' or (len(row.get('source_language_candidates') or [])!=1 and set(row.get('source_language_candidates') or [])!={'ceb','hil'}) or not isinstance(marker,dict)
            or set(marker)!={'original_draft','method'} or marker['method'] not in {'neutral-subject-modal-v1','neutral-subject-v2','neutral-reference-v3'}
            or not isinstance(marker['original_draft'],str) or not 1<=len(marker['original_draft'])<=2600
            or marker['original_draft']==row.get('draft')
            or (source_licensed_gender_postedit if marker['method']=='neutral-reference-v3' else neutral_subject_pronoun)(source,marker['original_draft'],language,{'source_language':src,'source_language_candidates':row.get('source_language_candidates')},context=source_context)!=row.get('draft')):
            raise ValueError('Gender normalization receipt mismatch')
    if isinstance(row,dict) and 'source_evidence_retry' in row:
        required.add('source_evidence_retry')
        repair=row['source_evidence_retry'];src=row.get('source_language')
        if pack!='hymt3' or not isinstance(repair,dict) or set(repair)!={'initial_draft','initial_issues','revised_issues','contextual_sha256'} or not isinstance(repair['initial_draft'],str) or not 1<=len(repair['initial_draft'])<=2600:
            raise ValueError('Invalid specialist retry receipt')
        from deepthort_local.translation_lexical_evidence import lexical_conflicts,retry_retains_source_participants
        candidates=row.get('source_language_candidates') or []
        if len(candidates)!=1 and not (src=='mg' and target(pack,language)=='en' and broad.malagasy_hypotheses(candidates)):
            raise ValueError('Specialist retry requires admitted source candidates')
        evidence={'source_language':src,'source_language_candidates':candidates}
        original=lexical_conflicts(source,repair['initial_draft'],language,evidence,context=source_context)
        revised=lexical_conflicts(source,row.get('gender_normalization',{}).get('original_draft',row.get('draft','')),language,evidence,context=source_context)
        contextual=contextual_reference_candidates(source,src,target(pack,language)) if len(candidates)==1 else initial_contextual_candidates(source,src,target(pack,language),candidates)
        if not original or not set(revised)<set(original) or not retry_retains_source_participants(source,repair['initial_draft'],row.get('gender_normalization',{}).get('original_draft',row.get('draft','')),evidence,context=source_context) or repair['initial_issues']!=original or repair['revised_issues']!=revised or repair['contextual_sha256']!=dictionary_identity(contextual):
            raise ValueError('Specialist retry evidence mismatch')
    if isinstance(row,dict) and 'source_context_sha256' in row:
        required.add('source_context_sha256')
        if not isinstance(source_context,str) or not 1<=len(source_context)<=420 or source not in source_context or row['source_context_sha256']!=hashlib.sha256(source_context.encode('utf8')).hexdigest():raise ValueError('Contextual language evidence mismatch')
    if (not isinstance(row,dict) or set(row)!=required or any(row[k]!=v for k,v in base.items()) or
        row['source_sha256']!=hashlib.sha256(source.encode()).hexdigest() or row['target_language']!=language or
        target(pack,language) is None or row['source_language'] not in codes(pack) or row['source_language']==target(pack,language) or
        (not isinstance(row['source_language_candidates'],list) or not row['source_language_candidates'] or row['source_language_candidates'][0]!=row['source_language'] or not admitted_evidence(pack,row['source_language_candidates'],source) or target(pack,language) in row['source_language_candidates']) or row['backend']!=pack+' offline Transformers CPU' or row['human_reviewed'] is not False or
        any(not isinstance(row[k],str) or not 1<=len(row[k])<=2600 for k in ('draft','roundtrip'))):
        raise ValueError('Neural translation receipt mismatch')
    return row
def _call(pack,operation,language,source,cancelled,*,source_context=None,declared_source=None):
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.intelligence_mode_readiness import runtime_read_guard
    verify_root_cap(include_cpu=True)
    with runtime_read_guard(ROOT):
        packet=json.dumps(dict(language=language,source=source,**({'source_context':source_context} if source_context is not None else {}),**({'declared_source':declared_source} if declared_source is not None else {})),ensure_ascii=True)
        env=dict(os.environ,HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',DO_NOT_TRACK='1',HF_HUB_DISABLE_IMPLICIT_TOKEN='1')
        # Windows STATUS_ILLEGAL_INSTRUCTION may indicate unsupported
        # optimized CPU kernels. Retry once on the same pinned model with
        # baseline ATen dispatch and oneDNN disabled in a fresh child.
        # Do not retry arbitrary failures or bypass cancellation/caps.
        env.pop('COBBLE_NEURAL_CPU_FALLBACK',None)
        for attempt in range(2):
            if cancelled():raise InterruptedError('Local translation cancelled')
            child_env=dict(env)
            if attempt:
                child_env.update(ATEN_CPU_CAPABILITY='default',COBBLE_NEURAL_CPU_FALLBACK='1')
            with subprocess.Popen([str(runtime_path(ROOT)),'-I',str(Path(__file__).resolve()),pack,operation],cwd=ROOT,env=child_env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as p:
                try:
                    input_packet=packet
                    while True:
                        if cancelled():raise InterruptedError('Local translation cancelled')
                        try:output,stderr=p.communicate(input_packet,timeout=.5);break
                        except subprocess.TimeoutExpired:input_packet=None
                    if p.returncode:
                        if (not attempt and pack=='hymt3' and operation=='--translate'
                                and (int(p.returncode)&0xffffffff)==0xC000001D
                                and sys.platform=='win32'):
                            continue
                        raise ValueError(_safe_failure(stderr,p.returncode))
                finally:
                    if p.poll() is None:p.kill();p.communicate()
            if len(output)>50000:raise ValueError('Oversized local translation receipt')
            result=json.loads(output)
            if attempt:
                if not isinstance(result,dict):raise ValueError('Invalid native CPU fallback result')
                result['cpu_dispatch_fallback']='windows-illegal-instruction-default-kernel'
            return result
    raise ValueError('Native CPU fallback did not complete')
def available_for_app(pack,language,source,cancelled=lambda:False,*,source_context=None,declared_source=None):
    if not target(pack,language) or not (root_default()/pack).is_dir():return None
    try:
        result=_call(pack,'--available',language,source,cancelled,**({'source_context':source_context} if source_context is not None else {}),**({'declared_source':declared_source} if declared_source is not None else {}))
        return result if isinstance(result,str) and result in codes(pack) else None
    except InterruptedError:raise
    except (ValueError,OSError,RuntimeError,subprocess.SubprocessError):return None
def invoke(pack,language,source,cancelled=lambda:False,*,source_context=None,declared_source=None):
    return checked(pack,_call(pack,'--translate',language,source,cancelled,**({'source_context':source_context} if source_context is not None else {}),**({'declared_source':declared_source} if declared_source is not None else {})),language,source,source_context=source_context,declared_source=declared_source)
if __name__=='__main__':
    try:
        private_environment()
        deny_inference_network()
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        if len(sys.argv)!=3 or sys.argv[1] not in PACKS or sys.argv[2] not in ('--available','--translate'):raise SystemExit('Invalid local translation request')
        packet=json.load(sys.stdin)
        if not {'language','source'}<=set(packet)<={'language','source','source_context','declared_source'}:raise ValueError('Invalid request fields')
        fn=available if sys.argv[2]=='--available' else translate_local
        print(json.dumps(fn(root_default(),sys.argv[1],packet['language'],packet['source'],source_context=packet.get('source_context'),declared_source=packet.get('declared_source')),ensure_ascii=True),flush=True)
    except Exception as error:
        print(_error_marker(error),file=sys.stderr,flush=True)
        raise SystemExit(1) from None
