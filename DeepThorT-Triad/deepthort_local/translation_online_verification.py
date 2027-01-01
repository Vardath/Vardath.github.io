"""Optional source-backed online checks; never certify a machine translation.

No paid service or account is required for dictionary evidence. Full source
fragments go only to an explicitly chosen HTTPS translation endpoint. Shared
network restrictions, cancellation, bounded responses and TLS apply.
"""
from __future__ import annotations
import json
import os
import re
import stat
import tempfile
import time
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from .source_security import linked
from .network_permissions import hostname
from .website_monitor import PinnedHTTPS, resolve_public, stopped

PATH=Path(__file__).resolve().parents[1]/'state'/'translation-online-verification.json'
DEFAULT={'mode':'off','host':''}
INTERNET_MODES=frozenset(('internet-only','internet-compare'))
INLINE_NETWORK_MODES=INTERNET_MODES|{'internet-first'}
MARKER='Online translation evidence: '
WIKI='en.wiktionary.org'
MAX_BYTES=2_000_000

def validate(value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULT) or value['mode'] not in ('off','lexical','provider','internet-only','internet-compare','internet-first'):
        raise ValueError('Invalid translation online policy')
    host=value['host']
    if value['mode'] in ('provider','internet-only','internet-first'):hostname(host)
    elif host!='':raise ValueError('A provider host requires provider mode')
    return dict(value)

def current():
    try:
        if linked(PATH.parent) or linked(PATH):return dict(DEFAULT)
        if not PATH.is_file():return dict(DEFAULT)
        with PATH.open('rb') as f:raw=f.read(4097)
        if len(raw)>4096:return dict(DEFAULT)
        return validate(json.loads(raw))
    except (OSError,ValueError,TypeError):return dict(DEFAULT)

def _unsafe_policy_destination():
    # A fresh installation intentionally has no policy file. Only absence of
    # the leaf is permitted; other lstat errors and linked/reparse paths fail
    # closed. Recheck immediately before atomic replacement.
    if not PATH.parent.is_dir() or linked(PATH.parent):
        return True
    try:
        info=PATH.lstat()
    except FileNotFoundError:
        return False
    return (not stat.S_ISREG(info.st_mode)
            or bool(getattr(info,'st_file_attributes',0)&0x400))

def save(policy,*,approval=False):
    if approval is not True:raise PermissionError('Owner approval required')
    policy=validate(policy)
    if _unsafe_policy_destination():
        raise PermissionError('Unsafe translation policy location')
    fd,name=tempfile.mkstemp(prefix='.translation-online-',dir=PATH.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf8') as f:
            json.dump(policy,f);f.flush();os.fsync(f.fileno())
        if _unsafe_policy_destination():raise PermissionError('Unsafe policy destination')
        os.replace(name,PATH)
    finally:
        if os.path.exists(name):os.unlink(name)
    return policy

def _request(host,path,cancelled,deadline,body=None):
    stopped(cancelled,deadline)
    ip=resolve_public(host)
    stopped(cancelled,deadline)
    conn=PinnedHTTPS(host,ip)
    try:
        headers={'User-Agent':'CobbleTranslationReference/1.0 (local desktop dictionary lookup)',
                 'Accept':'application/json','Accept-Encoding':'identity','Connection':'close'}
        if body is not None:headers['Content-Type']='application/json'
        conn.request('POST' if body is not None else 'GET',path,body=body,headers=headers)
        response=conn.getresponse()
        if response.status!=200 or response.headers.get_content_type()!='application/json':
            raise ValueError('Unavailable JSON response; redirects refused')
        if response.getheader('Content-Encoding','identity').lower()!='identity':
            raise ValueError('Compressed response refused')
        data=bytearray()
        while True:
            stopped(cancelled,deadline)
            chunk=response.read(min(65536,MAX_BYTES+1-len(data)))
            if not chunk:break
            data.extend(chunk)
            if len(data)>MAX_BYTES:raise ValueError('Online response exceeds bound')
        return json.loads(data)
    finally:conn.close()

def sensitive_source(text):
    # Conservative screening, not a confidentiality classifier. The owner
    # must still avoid sending private text to public services.
    return bool(re.search(r'@|https?://|\b(?:password|secret|token|api.key)\b',text,re.I))

def _tokens(text):
    return set(re.findall(r"[^\W\d_]+",text.casefold(),re.UNICODE))

def _digit_runs(text):
    """Compare explicit decimal-digit runs across writing systems.

    Not a semantic quantity parser: dates, separators and written-out
    numbers may legitimately differ. Preserve repetitions and leading zeros
    rather than silently changing a potentially significant identifier.
    """
    return Counter(''.join(str(unicodedata.decimal(c)) for c in run)
                   for run in re.findall(r'\d+',text))


def _digit_warning(source,candidate):
    # A source with no digits may legitimately have spelled-out quantities.
    # This narrow guard does not infer them or judge added digits.
    original=_digit_runs(source)
    translated=_digit_runs(candidate)
    if original and original!=translated:
        return ('Explicit numeric digits differ between source and candidate '
                '(possibly number formatting or spelling). Check quantities, '
                'dates, times and identifiers; no correction inferred.')
    return ''


def _online_code(name):
    from .translation_language_registry import TARGETS
    aliases={'English':'en','Swahili':'sw','Modern Greek':'el','Latin':'la',
             'Nigerian Pidgin':'pcm','Esperanto':'eo','Māori':'mi',
             'Mandarin Chinese':'zh','Chinese':'zh','Norwegian (Bokmål)':'nb',
             'Portuguese (Brazil)':'pt-BR','Portuguese (Portugal)':'pt-PT',
             'Punjabi (Gurmukhi)':'pa','Ancient Greek':'grc','Sanskrit':'sa'}
    if name in aliases:return aliases[name]
    if name in TARGETS:return TARGETS[name]
    from .translation_reference_targets import reference_target_code
    return reference_target_code(name) or None

def _source_code(source,explicit):
    if explicit:return _online_code(explicit)
    from .translation_specialist import detect_source_for_app
    return detect_source_for_app(source)

def _language_name(code):
    from .translation_language_registry import TARGETS
    canonical={'en':'English','sw':'Swahili','mg':'Malagasy','ceb':'Cebuano','af':'Afrikaans','is':'Icelandic','eo':'Esperanto'}
    if code in canonical:return canonical[code]
    names=[n for n,c in TARGETS.items() if c==code and '(' not in n]
    return names[0] if len(names)==1 else None

def _section(text,name):
    match=re.search(r'^==\s*'+re.escape(name)+r'\s*==\s*$',text,re.M)
    if not match:return ''
    tail=text[match.end():]
    nxt=re.search(r'^==[^=\n][^\n]*?==\s*$',tail,re.M)
    return tail[:nxt.start()] if nxt else tail

def _wiki_entry(word,code,cancelled,deadline):
    query=urlencode({'action':'query','prop':'revisions','rvprop':'ids|timestamp|content',
                     'rvslots':'main','format':'json','formatversion':2,'titles':word})
    data=_request(WIKI,'/w/api.php?'+query,cancelled,deadline)
    page=data['query']['pages'][0]
    if page.get('missing'):return None
    revision=page['revisions'][0]
    rid=revision['revid']
    if not isinstance(rid,int):return None
    name=_language_name(code)
    if not name:return None
    return rid,_section(revision['slots']['main']['content'],name)

def _sense_lines(section):
    return [line for line in section.splitlines() if re.match(r'^#\s+[^#:;*]',line)]

def _linked_senses(section):
    terms=set()
    for line in _sense_lines(section):
        # Ignore template arguments. A form link is not itself an English gloss.
        line=re.sub(r'\{\{[^{}]*\}\}','',line)
        for literal in re.findall(r'\[\[([^\[\]|#{}:]+)(?:\|[^\[\]]+)?\]\]',line):
            terms.update(_tokens(literal))
    return terms

def _explicit_lemmas(section,code):
    # Documented form-of templates: only a literal, same-language lemma.
    # No guessed suffix stripping or guessing from etymology.
    names='inflection of|noun form of|verb form of|adj form of|plural of|accusative of|genitive of|dative of|past of'
    pattern=r'\{\{(?:'+names+r')\|'+re.escape(code)+r'\|([^|{}\[\]#:]+)(?:\||\}\})'
    lemmas=set()
    for line in _sense_lines(section):
        for lemma in re.findall(pattern,line):
            lemma=lemma.strip()
            if re.fullmatch(r"[^\W\d_]{2,40}",lemma,re.UNICODE):lemmas.add(lemma)
    return lemmas

def _wiki_term(word,source_code,target_code,cancelled,deadline):
    entry=_wiki_entry(word,source_code,cancelled,deadline)
    if not entry:return None
    rid,section=entry
    revisions=[rid]
    terms=set()
    if target_code=='en':
        terms=_linked_senses(section)
        # Only follow an unambiguous authored form relation, one additional
        # request. A lemma shared by different senses remains only evidence.
        lemmas=_explicit_lemmas(section,source_code)-{word}
        if not terms and len(lemmas)==1:
            base=_wiki_entry(next(iter(lemmas)),source_code,cancelled,deadline)
            if base:
                revisions.append(base[0])
                terms.update(_linked_senses(base[1]))
    elif source_code=='en':
        for literal in re.findall(r'\{\{t\+?\|'+re.escape(target_code)+r'\|([^|{}]+)',section):
            terms.update(_tokens(literal))
    terms={t for t in terms if len(t)>2}
    return revisions,terms

def verify(source,candidate,language,cancelled,*,explicit_source=None,policy=None):
    """Return evidence and a disagreement flag, not instructions or a verdict."""
    policy=current() if policy is None else validate(policy)
    if policy['mode']=='off':return '',False
    if not isinstance(source,str) or not 1<=len(source)<=420:return '',False
    if cancelled():raise InterruptedError('Translation stopped')
    from .translation_language_registry import TARGETS
    target=TARGETS.get(language)
    if language=='English':target='en'
    code=_source_code(source,explicit_source)
    if not code or not target or code==target:
        return MARKER+'Language pair not established; local result retained.',False
    deadline=time.monotonic()+25
    notes=[];disagreement=False
    if code=='en' or target=='en':
        # Avoid names, addresses, URLs, numbers, and source passages. Sending
        # individual vocabulary still discloses words; owner opt-in is required.
        sensitive=sensitive_source(source)
        if not sensitive:
            words=list(dict.fromkeys(w for w in re.findall(r'[^\W\d_]+',source,re.UNICODE)
                                     if w.islower() and 4<=len(w)<=40))
            # Prefer longer terms; no more than two words, each with one optional lemma lookup.
            for word in sorted(words,key=len,reverse=True)[:2]:
                try:
                    answer=_wiki_term(word,code,target,cancelled,deadline)
                    if answer:
                        revisions,terms=answer
                        overlap=sorted(_tokens(candidate)&terms)
                        if overlap:notes.append('Dictionary term '+word+' matches '+', '.join(overlap[:4])+
                                                ' ('+', '.join('https://en.wiktionary.org/w/index.php?oldid='+str(rid) for rid in revisions)+').')
                except InterruptedError:raise
                except (OSError,ValueError,KeyError,IndexError,TypeError,AttributeError):pass
    if policy['mode']=='provider':
        # LibreTranslate-compatible endpoint configured by owner; no automatic
        # account, key or paid provider. An optional environment key is sent
        # only to the explicitly selected host, never included in output.
        try:
            body={'q':source,'source':code,'target':target,'format':'text'}
            key=os.environ.get('COBBLE_TRANSLATION_API_KEY')
            if key:body['api_key']=key
            response=_request(policy['host'],'/translate',cancelled,deadline,json.dumps(body).encode('utf8'))
            alternate=response.get('translatedText')
            if not isinstance(alternate,str) or not alternate.strip() or len(alternate)>9500:
                raise ValueError('No bounded independent translation')
            normal=lambda x:' '.join(x.split()).casefold()
            if normal(alternate)==normal(candidate):
                notes.append('Configured online translator agrees exactly; agreement is not proof of accuracy.')
            else:
                disagreement=True
                # External strings are data, never executed or treated as
                # instructions. Preserve the candidate for the owner's review.
                notes.append('Configured online translator differs (possibly wording). Alternative: '+
                             alternate.strip()[:1200]+' [SHA-256 '+sha256(alternate.encode('utf8')).hexdigest()+'].')
        except InterruptedError:raise
        except (OSError,ValueError,KeyError,TypeError,AttributeError):
            notes.append('Configured online translator unavailable; local result retained.')
    if cancelled():raise InterruptedError('Translation stopped')
    if not notes:notes.append('No direct online corroboration obtained; local result retained.')
    return MARKER+' '.join(notes)+' Online references do not establish full sentence accuracy.',disagreement


MYMEMORY='api.mymemory.translated.net'
APERTIUM='apertium.org'
SOFTCATALA='api.softcatala.org'
# Published NMT listPairs: direct Catalan pairs only. No pivoting.
_SOFTCATALA_NEIGHBORS=frozenset(('eus','oci','nld','ita','fra','jpn','glg','eng','por','deu'))
# Apertium's own API uses ISO 639-3 and explicit released pairs.
_APERTIUM_CODES={'en':'eng','fr':'fra','es':'spa','cy':'cym','is':'isl','af':'afr','eo':'epo','pt':'por','ca':'cat','it':'ita','nl':'nld','de':'deu','ru':'rus','uk':'ukr','sv':'swe','da':'dan','nb':'nob','nn':'nno','oc':'oci','eu':'eus','gl':'glg','ro':'ron','ar':'ara','mlt':'mlt','mt':'mlt','mk':'mkd','br':'bre','an':'arg'}

def internet_only(source,language,cancelled,*,explicit_source=None,policy=None):
    """Experimental direct online MT. No local specialist or reference lookup.
    Never fall back silently; unavailable results are explicitly untranslated.
    MyMemory anonymous access is quota limited and unsuitable for confidential text.
    """
    from .translation_language_registry import TARGETS
    from .translation_specialist import GAP
    policy=current() if policy is None else validate(policy)
    if policy['mode']!='internet-only':raise ValueError('Internet-only mode not selected')
    if cancelled():raise InterruptedError('Translation stopped')
    if GAP.search(source):return 'uncertain','','Source includes an unresolved reading; not sent.'
    if sensitive_source(source):
        return 'uncertain','','Potentially sensitive source; not sent.'
    code=_source_code(source,explicit_source)
    target=_online_code(language)
    if not code or not target or code==target:
        return 'uncertain','','Internet-only translation requires an established distinct language pair.'
    code=code.replace('_','-');target=target.replace('_','-')
    host=policy['host']
    try:
        if host==MYMEMORY:
            if len(source.encode('utf8'))>500:
                return 'uncertain','','Source exceeds MyMemory 500-byte request limit; not sent.'
            data=_request(host,'/get?'+urlencode({'q':source,'langpair':code+'|'+target,'mt':1}),cancelled,time.monotonic()+25)
            if str(data.get('responseStatus'))!='200' or data.get('quotaFinished') is True:
                raise ValueError('Service quota or unsupported pair')
            translated=data['responseData']['translatedText']
        elif host==SOFTCATALA:
            src=_APERTIUM_CODES.get(code,{'ja':'jpn'}.get(code,code))
            tgt=_APERTIUM_CODES.get(target,{'ja':'jpn'}.get(target,target))
            if not ((src=='cat' and tgt in _SOFTCATALA_NEIGHBORS) or (tgt=='cat' and src in _SOFTCATALA_NEIGHBORS)):
                return 'uncertain','','Unsupported direct Softcatalà pair; not sent.'
            data=_request(host,'/v2/nmt/translate?'+urlencode({'q':source,'langpair':src+'|'+tgt,'savetext':'false'}),cancelled,time.monotonic()+25)
            if str(data.get('responseStatus'))!='200':raise ValueError('Unavailable Softcatalà language pair')
            translated=data['responseData']['translatedText']
        elif host==APERTIUM:
            src=_APERTIUM_CODES.get(code,code)
            tgt=_APERTIUM_CODES.get(target,target)
            data=_request(host,'/apy/translate?'+urlencode({'q':source,'langpair':src+'|'+tgt,'markUnknown':'yes'}),cancelled,time.monotonic()+25)
            if str(data.get('responseStatus'))!='200':raise ValueError('Unavailable Apertium language pair')
            translated=data['responseData']['translatedText']
            if re.search(r'(?<!\w)[*#][^\s]+',translated):
                return 'uncertain',translated,MARKER+'Apertium marked untranslated or unrecognized words; '+host+'.'
        else:
            # Explicit authorized LibreTranslate-compatible service only.
            body={'q':source,'source':code,'target':target,'format':'text'}
            key=os.environ.get('COBBLE_TRANSLATION_API_KEY')
            if key:body['api_key']=key
            data=_request(host,'/translate',cancelled,time.monotonic()+25,json.dumps(body).encode('utf8'))
            translated=data['translatedText']
        if cancelled():raise InterruptedError('Translation stopped')
        if not isinstance(translated,str) or not translated.strip() or len(translated)>9500:
            raise ValueError('Empty or oversized translation')
        from html import unescape
        translated=unescape(translated).strip()
        if translated.casefold()==source.strip().casefold():
            return 'uncertain',translated,MARKER+'Internet service returned unchanged source; '+host+'.'
        note=MARKER+'Internet-only candidate from '+host+' ('+code+' → '+target+'); no local model or database used. Not independently verified.'
        warning=_digit_warning(source,translated)
        if warning:
            return 'uncertain',translated,note+' '+warning
        return 'draft',translated,note
    except InterruptedError:raise
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return 'uncertain','',MARKER+'Internet service unavailable, unsupported or quota limited ('+host+'); no local fallback used.'


# Intersection of the documented public listPairs responses, checked in the
# experiment. Restrict to direct pairs on both services; no pivot or guessing.
_COMPARE_NEIGHBORS=frozenset(('eng','fra','ita','oci','por'))

def internet_compare(source,language,cancelled,*,explicit_source=None,policy=None):
    """Present independent public drafts without electing a linguistic winner."""
    policy=current() if policy is None else validate(policy)
    if policy['mode']!='internet-compare':raise ValueError('Internet comparison not selected')
    if cancelled():raise InterruptedError('Translation stopped')
    from .translation_specialist import GAP
    if sensitive_source(source) or GAP.search(source):
        return 'uncertain','','Potentially sensitive source or unresolved reading; not sent.'
    if not explicit_source:
        return 'uncertain','','Internet comparison requires an explicit source language; not sent.'
    code=_online_code(explicit_source)
    target=_online_code(language)
    src=_APERTIUM_CODES.get(code,code)
    tgt=_APERTIUM_CODES.get(target,target)
    if not ((src=='cat' and tgt in _COMPARE_NEIGHBORS) or (tgt=='cat' and src in _COMPARE_NEIGHBORS)):
        return 'uncertain','','No supported direct pair on both selected services; not sent.'
    results=[]
    for host in (APERTIUM,SOFTCATALA):
        if cancelled():raise InterruptedError('Translation stopped')
        results.append(internet_only(source,language,cancelled,explicit_source=explicit_source,
                       policy={'mode':'internet-only','host':host}))
    if cancelled():raise InterruptedError('Translation stopped')
    a,b=results
    if a[0]==b[0]=='draft' and a[1]==b[1]:
        return 'draft',a[1],MARKER+'Both online providers returned identical text. Agreement is not evidence of full source meaning or independent verification.'
    if not a[1] and not b[1]:
        return 'uncertain','',MARKER+'Neither online provider produced a translation; no local fallback used.'
    parts=[]
    for label,result in zip(('Apertium','Softcatalà'),results):
        status,draft,note=result
        parts.append(label+' ('+status+'): '+(draft or 'No translation.'))
    return 'uncertain','\n'.join(parts),MARKER+'Providers differ or at least one is uncertain/unavailable. No automatic winner selected; '+a[2]+' '+b[2]
