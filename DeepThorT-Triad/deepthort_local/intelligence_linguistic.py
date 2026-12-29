"""Prepared local, model-free linguistic segmentation for existing recall.

No inferred entity identity, semantic model download, or authority to execute.
Original source offsets are retained and independently checked.
"""
from importlib.metadata import version
from functools import lru_cache
import re

VERSION='3.8.15'

def validate(text):
    if not isinstance(text,str) or not text.strip():
        raise ValueError('Expected nonempty source text')
    return text

def checked(text,receipt):
    text=validate(text)
    if not isinstance(receipt,dict) or set(receipt)!={'tokens','sentences'}:
        raise ValueError('Invalid linguistic receipt')
    def spans(rows):
        if not isinstance(rows,list) or not rows:
            raise ValueError('Expected nonempty source spans')
        last=0;result=[]
        for row in rows:
            if not isinstance(row,dict) or set(row)!={'start','end','text'}:
                raise ValueError('Invalid source span')
            a,b=row['start'],row['end']
            if (type(a) is not int or type(b) is not int or not last<=a<b<=len(text)
                    or row['text']!=text[a:b] or (a>last and not text[last:a].isspace())):
                raise ValueError('Source span differs from original text')
            last=b;result.append(dict(row))
        if text[last:] and not text[last:].isspace():
            raise ValueError('Source text was omitted')
        return result
    tokens=spans(receipt['tokens']);sentences=spans(receipt['sentences'])
    starts={r['start'] for r in tokens};ends={r['end'] for r in tokens}
    if any(r['start'] not in starts or r['end'] not in ends for r in sentences):
        raise ValueError('Sentence boundary splits token')
    return {'tokens':tokens,'sentences':sentences,'source_offsets_verified':True,
            'semantic_identity_verified':False,'model_loaded':False,'authority':False}

@lru_cache(maxsize=1)
def pipeline():
    if version('spacy')!=VERSION:raise RuntimeError('Unexpected spaCy version')
    import spacy
    nlp=spacy.blank('en')
    nlp.add_pipe('sentencizer')
    return nlp

def solve(text):
    text=validate(text)
    nlp=pipeline()
    nlp.max_length=max(nlp.max_length,len(text)+1)
    doc=nlp(text)
    receipt={'tokens':[{'start':t.idx,'end':t.idx+len(t.text),'text':t.text} for t in doc],
             'sentences':[{'start':s.start_char,'end':s.end_char,'text':s.text} for s in doc.sents]}
    checked(text,receipt)
    return receipt


def sentence_overlap(text,words,*,segment=solve):
    """Tie-break with the maximum exact query-term coverage in one sentence."""
    receipt=checked(text,segment(text))
    from .recall_ranking import recall_tokens
    return max(len(words.intersection(recall_tokens(row['text'])))
               for row in receipt['sentences'])

def break_ties(order,keys,texts,words,*,segment=solve):
    """Only reorder exactly tied primary scores; never add or remove candidates.

    If segmentation is unavailable or incomplete, retain the entire baseline.
    """
    if len(words)<2:return order,'not_applicable'
    result=list(order);changed=False;used=False;i=0
    try:
        while i<len(order):
            j=i+1
            while j<len(order) and keys[order[j]]==keys[order[i]]:j+=1
            if j-i>1 and keys[order[i]][0]==0:
                group=order[i:j]
                scores={ident:sentence_overlap(texts[ident],words,segment=segment) for ident in group}
                ranked=sorted(group,key=lambda ident:-scores[ident])
                result[i:j]=ranked;used=True;changed|=ranked!=group
            i=j
    except (ImportError,OSError,RuntimeError,ValueError,TypeError,KeyError,AttributeError):
        return order,'unavailable'
    return result,('reordered_equal_scores' if changed else 'verified_equal_scores') if used else 'not_applicable'
