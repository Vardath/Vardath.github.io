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
    for word in sorted(set(words)-known):
        if len(word)<5:
            continue
        close=[term for term in known if len(term)>=5 and abs(len(term)-len(word))<=1
               and DamerauLevenshtein.distance(word,term,score_cutoff=1)==1]
        # Ambiguous spellings are not rewritten or treated as identified actions.
        if len(close)==1:
            suggestions[word]=close[0]
    return {'suggestions':suggestions}

def advisory_terms(words,vocabulary):
    """No execution or identity resolution; preserve the original text."""
    unknown=sorted(w for w in words-vocabulary if len(w)>=5)
    if not unknown or not vocabulary:
        return set()
    from .intelligence_runtime import invoke
    try:
        result=invoke('--fuzzy-vocabulary',{'words':unknown,'vocabulary':sorted(vocabulary)},timeout=5)
        mapping=result.get('suggestions')
        if (not isinstance(mapping,dict) or set(mapping)-set(unknown)
                or any(not isinstance(v,str) or v not in vocabulary for v in mapping.values())):
            return set()
        return set(mapping.values())
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        return set()
