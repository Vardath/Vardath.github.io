"""Contextual Lesk overlap ranking using only an already-open local lexicon.

No pywsd automatic corpus access, POS tagger download or information-content
pickle loading. The host supplies explicit signatures and current context.
"""
from importlib.metadata import version
import re

def tokens(text):
    return set(re.findall(r'[a-z0-9]{2,}',text.casefold()))

def choose(word,context,senses,known,rank):
    if word in known or len(senses)<2:return None
    context=set(context)-{word}
    signatures={}
    for sense in senses:
        signature=tokens(' '.join([sense.definition() or '',*sense.examples(),*sense.lemmas()]))
        signatures[sense]=signature
    if not context or not signatures:return None
    ranked=rank(sorted(context),signatures,nbest=True,keepscore=True)
    if not isinstance(ranked,list) or len(ranked)!=len(signatures):return None
    expected={s:len(context&sig) for s,sig in signatures.items()}
    # Compare every score against independent set intersection; never trust
    # library ordering as proof of intent or allow an invented sense.
    seen=set();previous=None
    for score,sense in ranked:
        if sense not in expected or sense in seen or type(score) is not int or score!=expected[sense]:return None
        if previous is not None and score>previous:return None
        previous=score;seen.add(sense)
    score,best=ranked[0]
    if score<=0 or score<=ranked[1][0]:return None
    matches={v.casefold() for v in best.lemmas() if v.casefold() in known}
    return next(iter(matches)) if len(matches)==1 else None

def ranker():
    if version('pywsd')!='1.3.0' or version('nltk')!='3.9.4':
        raise RuntimeError('Unexpected word-sense dependency version')
    from pywsd.lesk import compare_overlaps
    return compare_overlaps

def suggest(words,vocabulary,context,lookup):
    known=set(vocabulary);result={};rank=ranker()
    from pywsd.stopwords import stopwords
    current=set(context)-stopwords
    for word in sorted(set(words)-known):
        if not word.isalpha():continue
        selected=choose(word,current,lookup(word),known,rank)
        if selected is not None:result[word]=selected
    return result

def smoke():
    # Independent synthetic glosses; no other corpus or POS model.
    class Sense:
        def __init__(self,gloss,*terms):self.gloss=gloss;self.terms=terms
        def definition(self):return self.gloss
        def examples(self):return []
        def lemmas(self):return list(self.terms)
    senses=[Sense('financial account money deposit','bank','institution'),
            Sense('river water slope shore','bank','shore')]
    lookup=lambda word:senses if word=='bank' else []
    assert suggest(['bank'],['institution','shore'],{'river','water','bank'},lookup)=={'bank':'shore'}
    assert suggest(['bank'],['institution','shore'],{'deposit','money','bank'},lookup)=={'bank':'institution'}
    assert suggest(['bank'],['institution','shore'],{'money','water','bank'},lookup)=={}
    assert suggest(['bank'],['institution','shore'],{'bank'},lookup)=={}
