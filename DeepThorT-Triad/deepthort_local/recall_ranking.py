"""BM25Plus ranks already scoped candidate observations; it never grants relevance."""
import re
from importlib.metadata import version

def rank(query,records):
    from rank_bm25 import BM25Plus
    if version('rank-bm25')!='0.2.2':raise RuntimeError('Unexpected retrieval library version')
    if not isinstance(query,str) or not isinstance(records,list) or not records:raise ValueError('Expected query and records')
    ids=[];corpus=[]
    def tokens(value):return re.findall(r'[a-z0-9]{2,}',value.casefold())
    for row in records:
        if not isinstance(row,dict) or set(row)!={'id','observation'} or not all(isinstance(row[k],str) for k in row):
            raise ValueError('Invalid candidate record')
        ids.append(row['id']);corpus.append(tokens(row['observation']))
    if len(set(ids))!=len(ids):raise ValueError('Repeated candidate ID')
    words=tokens(query)
    if not words or not any(corpus):return {'order':ids}
    model=BM25Plus(corpus)
    scores=model.get_scores(words)
    # Only already eligible rows enter this process. Expand unknown query
    # tokens inside the scoped corpus, never the query or stored evidence.
    from .intelligence_vocabulary import expand
    vocabulary=set().union(*map(set,corpus))
    mapping=expand(words,sorted(vocabulary))['suggestions']
    exact=set(words)
    added=sorted(set(mapping.values())-exact)
    secondary=model.get_scores(added) if added else None
    def key(i):
        if exact.intersection(corpus[i]):
            return (0,-float(scores[i]),i)
        if secondary is not None and set(added).intersection(corpus[i]):
            return (1,-float(secondary[i]),i)
        return (2,-float(scores[i]),i)
    return {'order':[ids[i] for i in sorted(range(len(ids)),key=key)]}

def ordered_candidates(query,eligible):
    if len(eligible)<2:return eligible
    from .intelligence_runtime import invoke
    try:
        rows=[{'id':r['id'],'observation':r['observation']} for r in eligible]
        result=invoke('--rank-recall',{'query':query,'records':rows},timeout=5)
        order=result.get('order')
        by_id={r['id']:r for r in eligible}
        if not isinstance(order,list) or len(order)!=len(by_id) or any(not isinstance(i,str) for i in order) or set(order)!=set(by_id):
            return eligible
        return [by_id[i] for i in order]
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        return eligible
