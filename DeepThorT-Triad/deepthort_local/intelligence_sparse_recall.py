"""Sparse BM25+ comparator for already eligible local Memory observations."""
from importlib.metadata import version
import math

def score(corpus,queries):
    if version('bm25s')!='0.3.17':raise RuntimeError('Unexpected sparse retrieval library version')
    from bm25s import BM25
    vocabulary={term:i for i,term in enumerate(sorted({t for row in corpus for t in row}))}
    if not vocabulary:return [[0.0]*len(corpus) for _ in queries]
    # Explicit IDs preserve empty documents and their lengths in the corpus.
    encoded=[[vocabulary[t] for t in row] for row in corpus]
    model=BM25(k1=1.5,b=0.75,delta=1.0,method='bm25+',idf_method='bm25+',
               dtype='float64',backend='numpy',csc_backend='numpy',auto_compile=False)
    model.index((encoded,vocabulary),create_empty_token=False,show_progress=False)
    results=[]
    for query in queries:
        known=[vocabulary[t] for t in query if t in vocabulary]
        results.append([float(x) for x in model.get_scores_from_ids(known)] if known else [0.0]*len(corpus))
    return results

def compare(reference,candidate):
    if not isinstance(candidate,list) or len(candidate)!=len(reference):return False
    for a,b in zip(reference,candidate):
        if not isinstance(b,list) or len(b)!=len(a):return False
        if any(type(y) not in (float,int) or not math.isfinite(y)
               or not math.isclose(float(x),y,rel_tol=1e-7,abs_tol=1e-9)
               for x,y in zip(a,b)):return False
    return True

def verified_scores(corpus,queries,reference):
    try:candidate=score(corpus,queries)
    except Exception:
        return reference,'unavailable'
    if not compare(reference,candidate):return reference,'disagreement'
    return candidate,'verified'
