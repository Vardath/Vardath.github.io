"""Advisory typo expansion against exact installed operation vocabulary."""
from importlib.metadata import version

def expand(words,vocabulary):
    from rapidfuzz.distance import DamerauLevenshtein
    if version('rapidfuzz')!='3.14.3':
        raise RuntimeError('Unexpected vocabulary library version')
    for values in (words,vocabulary):
        if not isinstance(values,list) or any(not isinstance(v,str) or not v.isalnum() or v!=v.casefold() for v in values):
            raise ValueError('Expected normalized vocabulary')
    known=set(vocabulary)
    suggestions={}
    unresolved=[]
    # Phonetic matching is a fallback to unambiguous exact/edit discovery.
    # Only alphabetic English-like terms can be pronunciation candidates.
    from jellyfish import metaphone
    if version('jellyfish')!='1.2.1':
        raise RuntimeError('Unexpected phonetic library version')
    codes={}
    for term in known:
        if len(term)>=5 and term.isascii() and term.isalpha():
            code=metaphone(term)
            if code:codes.setdefault(code,[]).append(term)
    for word in sorted(set(words)-known):
        if len(word)<5:
            continue
        close=[term for term in known if len(term)>=5 and abs(len(term)-len(word))<=1
               and DamerauLevenshtein.distance(word,term,score_cutoff=1)==1]
        # Ambiguous spellings are not rewritten or treated as identified actions.
        if len(close)==1:
            suggestions[word]=close[0]
        elif not close and word.isascii() and word.isalpha():
            code=metaphone(word)
            # Never select between multiple plausible phonetic candidates.
            # Restrict matching by edit similarity as phonetic codes collide.
            matches=[term for term in codes.get(code,())
                     if abs(len(term)-len(word))<=2 and
                     DamerauLevenshtein.distance(word,term,score_cutoff=3)<=3]
            if len(matches)==1:
                suggestions[word]=matches[0]
            elif not matches:
                unresolved.append(word)
    # Do not override exact, edit or ambiguous phonetic candidates. The
    # optional statistical lexical expansion remains in this same subprocess.
    if unresolved:
        try:
            from .intelligence_lexical_similarity import suggest
            expanded=suggest(unresolved,known)
            if isinstance(expanded,dict) and all(k in unresolved and isinstance(v,str) and v in known for k,v in expanded.items()):
                suggestions.update(expanded)
        except (ImportError,OSError,RuntimeError,ValueError,TypeError,KeyError):
            pass
    remaining=[word for word in unresolved if word not in suggestions]
    if remaining:
        try:
            from .intelligence_wordnet import suggest as lexical
            matches=lexical(remaining,known,context=words)
            if isinstance(matches,dict) and all(k in remaining and isinstance(v,str) and v in known for k,v in matches.items()):
                suggestions.update(matches)
        except (ImportError,OSError,RuntimeError,ValueError,TypeError,KeyError):
            pass
    return {'suggestions':suggestions}

def advisory_terms(words,vocabulary,*,timeout=5):
    """No execution or identity resolution; preserve the original text."""
    unknown=sorted(w for w in words-vocabulary if len(w)>=5)
    if not unknown or not vocabulary:
        return set()
    from .intelligence_runtime import invoke
    try:
        result=invoke('--fuzzy-vocabulary',{'words':unknown,'vocabulary':sorted(vocabulary)},timeout=timeout)
        mapping=result.get('suggestions')
        if (not isinstance(mapping,dict) or set(mapping)-set(unknown)
                or any(not isinstance(v,str) or v not in vocabulary for v in mapping.values())):
            return set()
        return set(mapping.values())
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        return set()
