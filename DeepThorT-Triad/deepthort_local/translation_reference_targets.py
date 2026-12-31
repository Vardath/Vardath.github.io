"""Reference-backed language names, independent of neural model token sets.

A pinned reference pack is not proof of installed data, model coverage, or
translation accuracy. No arbitrary user-supplied names become model tokens.
"""
from functools import lru_cache
import re
from .translation_language_registry import TARGETS


def _key(name):
    return ' '.join(name.casefold().split())


@lru_cache(maxsize=1)
def reference_targets():
    from .translation_reference_db import packs
    from .translation_reference_syntax import SOURCES
    by_name={}
    for spec in (*packs().values(), *SOURCES.values()):
        code,name=spec.get('code'),spec.get('name')
        if not isinstance(code,str) or not isinstance(name,str):continue
        # Local pseudo-codes for mixed speech, sign-language corpora and
        # identifiers with no ordinary written target are not text MT targets.
        if not re.fullmatch(r'[a-z]{2,3}',code) or code.startswith('q') and code in {'qaf','qfn','qte','qti'}:continue
        if 'sign language' in name.casefold():continue
        if not re.fullmatch(r"[^\W\d_][\w ()'’.-]{1,56}",name):continue
        by_name.setdefault(_key(name),set()).add((name,code))
    by_name.setdefault('bislama',set()).add(('Bislama','bi'))
    by_name.setdefault('nigerian pidgin',set()).add(('Nigerian Pidgin','pcm'))
    by_name.setdefault('esperanto',set()).add(('Esperanto','eo'))
    by_name.setdefault('ripuarian',set()).add(('Ripuarian','ksh'))
    by_name.setdefault('palatine german',set()).add(('Palatine German','pfl'))
    model_names={_key(name) for name in TARGETS}
    model_codes=set(TARGETS.values())
    result={}
    for normalized,entries in sorted(by_name.items()):
        codes={code for _,code in entries}
        if len(codes)!=1 or normalized in model_names:continue
        name,code=sorted(entries)[0]
        if code in model_codes or code=='nb':continue
        # Require a qualified choice for a broad name rather than silently
        # giving a specific variety the status of a whole language family.
        if normalized in {'naga','karo','northern kurdish','yupik','mandarin'}:
            name=f'{name} ({code})'
        result[name]=code
    return result


def reference_target_code(name):
    normalized=_key(name) if isinstance(name,str) else ''
    return next((code for label,code in reference_targets().items() if _key(label)==normalized),'')

def resolve_reference_target(name):
    """Static reference registry first, then exact installed CLDF evidence."""
    code=reference_target_code(name)
    if code:
        return next((label,code) for label in reference_targets() if _key(label)==_key(name))
    from .translation_reference_conlangs import named_language as eldamo_language
    match=eldamo_language(name)
    if match:return match
    from .translation_reference_apics import named_language as apics_language
    match=apics_language(name)
    if match:return match
    from .translation_reference_cldf import named_language
    return named_language(name)
