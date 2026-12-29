"""BM25Plus ranks already scoped candidate observations; it never grants relevance."""
import unicodedata
from importlib.metadata import version

def recall_tokens(value):
    """Canonical Unicode word runs for ranking only; never rewrite evidence."""
    text=unicodedata.normalize('NFC',value.casefold())
    words=[];current=[]
    def flush():
        if current:
            word=''.join(current)
            if len(word)>=2:words.append(word)
            current.clear()
    for char in text:
        kind=unicodedata.category(char)[0]
        if kind in ('L','N') or (kind=='M' and current):current.append(char)
        else:flush()
    flush()
    return words

def expanded_terms(words,vocabulary):
    from .intelligence_vocabulary import expand
    # Existing operation vocabulary expects alphanumeric strings. Combining
    # marks remain usable for exact recall but are not sent to that API.
    valid={w for w in vocabulary if w.isalnum()}
    query=[w for w in words if w.isalnum()]
    mapping=expand(query,sorted(valid))['suggestions']
    short=sorted({w for w in query if 3<=len(w)<5 and w.isascii() and w.isalpha()
                  and w not in valid and w not in mapping})
    if short:
        try:
            from .intelligence_wordnet import suggest
            extra=suggest(short,valid,context=query)
            if isinstance(extra,dict) and all(k in short and isinstance(v,str) and v in valid for k,v in extra.items()):
                mapping.update(extra)
        except (ImportError,OSError,RuntimeError,ValueError,TypeError,KeyError):pass
    return sorted(set(mapping.values())-set(words))

def rank(query,records):
    from rank_bm25 import BM25Plus
    if version('rank-bm25')!='0.2.2':raise RuntimeError('Unexpected retrieval library version')
    if not isinstance(query,str) or not isinstance(records,list) or not records:raise ValueError('Expected query and records')
    ids=[];corpus=[]
    for row in records:
        if not isinstance(row,dict) or set(row)!={'id','observation'} or not all(isinstance(row[k],str) for k in row):
            raise ValueError('Invalid candidate record')
        ids.append(row['id']);corpus.append(recall_tokens(row['observation']))
    if len(set(ids))!=len(ids):raise ValueError('Repeated candidate ID')
    words=recall_tokens(query)
    if not words or not any(corpus):return {'order':ids,'sparse_comparison':'not_applicable'}
    model=BM25Plus(corpus)
    scores=model.get_scores(words)
    # Only already eligible rows enter this process. Expand unknown query
    # tokens inside the scoped corpus, never the query or stored evidence.
    vocabulary=set().union(*map(set,corpus))
    exact=set(words)
    added=expanded_terms(words,vocabulary)
    secondary=model.get_scores(added) if added else None
    # Compare the sparse backend in this same capped process, with the
    # same lexical and phonetic query terms. No new candidates or routes.
    from .intelligence_sparse_recall import verified_scores
    queries=[words]+([added] if added else [])
    reference=[scores]+([secondary] if added else [])
    native,status=verified_scores(corpus,queries,reference)
    def order(primary,extra):
        def key(i):
            if exact.intersection(corpus[i]):
                return (0,-float(primary[i]),i)
            if extra is not None and set(added).intersection(corpus[i]):
                return (1,-float(extra[i]),i)
            return (2,-float(primary[i]),i)
        return [ids[i] for i in sorted(range(len(ids)),key=key)]
    baseline_order=order(scores,secondary)
    candidate_order=order(native[0],native[1] if added else None)
    if status=='verified' and candidate_order!=baseline_order:
        status='ordering_disagreement'
        candidate_order=baseline_order
    # Sentence-local term co-occurrence only resolves exact score ties among
    # already eligible exact-match rows. Keep both BM25 backends and fallback.
    linguistic_status='not_applicable'
    if len(exact)>1:
        from .intelligence_linguistic import break_ties
        primary=native[0] if status=='verified' else scores
        extra=(native[1] if added else None) if status=='verified' else secondary
        keys={ident:(0,-float(primary[i])) if exact.intersection(corpus[i]) else
              (1,-float(extra[i])) if extra is not None and set(added).intersection(corpus[i]) else
              (2,-float(primary[i])) for i,ident in enumerate(ids)}
        texts={row['id']:row['observation'] for row in records}
        candidate_order,linguistic_status=break_ties(candidate_order,keys,texts,exact)
    return {'order':candidate_order,'sparse_comparison':status,'linguistic_comparison':linguistic_status}

COMPARISON_STATES=frozenset(('verified','unavailable','disagreement','ordering_disagreement','not_applicable'))

def ranked_candidates(query,eligible):
    """Return only eligible records plus a fixed, non-authoritative observation."""
    if len(eligible)<2:return eligible,'not_applicable'
    from .intelligence_runtime import invoke
    try:
        rows=[{'id':r['id'],'observation':r['observation']} for r in eligible]
        result=invoke('--rank-recall',{'query':query,'records':rows},timeout=5)
        order=result.get('order')
        by_id={r['id']:r for r in eligible}
        if (len(by_id)!=len(eligible) or not isinstance(order,list) or len(order)!=len(by_id)
                or any(not isinstance(i,str) for i in order) or set(order)!=set(by_id)):
            return eligible,'invalid_receipt'
        exact=set(recall_tokens(query))
        matched=[bool(exact.intersection(recall_tokens(by_id[i]['observation']))) for i in order]
        if matched!=sorted(matched,reverse=True):
            return eligible,'invalid_receipt'
        status=result.get('sparse_comparison','not_reported')
        if not isinstance(status,str) or (status not in COMPARISON_STATES and status!='not_reported'):
            return eligible,'invalid_receipt'
        return [by_id[i] for i in order],status
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,AttributeError):
        return eligible,'rank_unavailable'

def ordered_candidates(query,eligible):
    return ranked_candidates(query,eligible)[0]
