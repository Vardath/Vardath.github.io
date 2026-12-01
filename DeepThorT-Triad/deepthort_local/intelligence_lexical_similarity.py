"""Local character TF-IDF discovery for unresolved vocabulary, not intent proof."""
from importlib.metadata import version
import math

def choose(scores):
    """Reject ambiguous or weak lexical similarity. No authorization."""
    pairs=list(scores)
    if any(not isinstance(term,str) or type(score) not in (int,float)
           or not math.isfinite(score) or not 0<=score<=1.0000000001
           for term,score in pairs):
        return None
    if len({term for term,score in pairs})!=len(pairs):return None
    ranked=sorted(pairs,key=lambda pair:(-pair[1],pair[0]))
    if not ranked or ranked[0][1]<.60:return None
    if len(ranked)>1 and ranked[0][1]-ranked[1][1]<.15:return None
    return ranked[0][0]

def suggest(words,vocabulary):
    """Reuse the current vocabulary; no persisted model or external corpus."""
    def valid(term):
        return isinstance(term,str) and len(term)>=5 and term.isascii() and term.isalpha() and term==term.casefold()
    known=sorted({v for v in vocabulary if valid(v)})
    unresolved=sorted({w for w in words if valid(w) and w not in known})
    if not known or not unresolved:return {}
    if (version('scikit-learn'),version('joblib'),version('threadpoolctl'))!=('1.7.2','1.5.3','3.6.0'):
        raise RuntimeError('Unexpected lexical similarity dependencies')
    from sklearn.feature_extraction.text import TfidfVectorizer
    # Fit on the offered vocabulary and unresolved words together so unseen
    # suffixes remain visible to cosine similarity. Sparse normalized rows.
    vectors=TfidfVectorizer(analyzer='char',ngram_range=(2,3),dtype=__import__('numpy').float64).fit_transform(known+unresolved)
    corpus=vectors[:len(known)]
    suggestions={}
    for i,word in enumerate(unresolved):
        row=(vectors[len(known)+i] @ corpus.T).tocsr()
        scores=[(known[j],float(score)) for j,score in zip(row.indices,row.data)]
        term=choose(scores)
        if term is not None:suggestions[word]=term
    return suggestions
