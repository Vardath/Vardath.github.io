"""Prepared local, model-free linguistic segmentation for existing recall.

No inferred entity identity, semantic model download, or authority to execute.
Original source offsets are retained and independently checked.
"""
from importlib.metadata import version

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

def solve(text):
    text=validate(text)
    if version('spacy')!=VERSION:raise RuntimeError('Unexpected spaCy version')
    import spacy
    nlp=spacy.blank('en')
    nlp.add_pipe('sentencizer')
    nlp.max_length=max(nlp.max_length,len(text)+1)
    doc=nlp(text)
    receipt={'tokens':[{'start':t.idx,'end':t.idx+len(t.text),'text':t.text} for t in doc],
             'sentences':[{'start':s.start_char,'end':s.end_char,'text':s.text} for s in doc.sents]}
    checked(text,receipt)
    return receipt
