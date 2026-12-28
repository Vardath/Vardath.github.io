"""Conservative source-bound lexical discrepancy checks for local translation.

These are negative evidence, not translation rules. A mismatch requests a
fresh contextual review or leaves the draft uncertain; no text is substituted.
Only narrowly scoped language pairs and lexical contrasts are checked.
"""
import re

def _source_code(receipt):
    if not isinstance(receipt,dict):return None
    codes=set(receipt.get('source_language_candidates') or ())
    if receipt.get('source_language'):codes.add(receipt['source_language'])
    if not codes and '-' in receipt.get('pair',''):
        codes.add(receipt['pair'].split('-',1)[0])
    if codes and codes <= {'id','ms'}:return 'id'
    return next(iter(codes)) if len(codes)==1 else None

def lexical_conflicts(source,target,language,receipt,*,context=None):
    """Return diagnostic evidence for narrow contrasts, never a replacement."""
    code=_source_code(receipt)
    lang=language.casefold().strip()
    surrounding=' '.join((context or '',source))
    hits=[]
    def find(pattern,text):
        return re.search(pattern,text,re.I)
    def contradiction(pattern,wrong,explanation,*,except_source=None,except_context=True):
        cue=find(pattern,source)
        opposite=find(wrong,target)
        if cue and opposite and not (except_source and find(except_source,surrounding if except_context else source)):
            hits.append(f'Source {cue.group()!r} conflicts with target {opposite.group()!r}: {explanation}')
    if lang=='english':
        if code=='id':
            # Kinship terms without sex cannot support a narrower sex-specific
            # noun in the absence of another source sex marker. Restrict to
            # younger/older compounds so unrelated siblings are not flagged.
            explicit=r'\b(?:laki[- ]laki|perempuan|pria|wanita|putra|putri|lelaki|jantan|betina)\b'
            contradiction(r'\badik(?:nya|ku|mu)?\b',r'\b(?:younger|little)\s+(?:brother|sister)\b',
                          'younger sibling does not itself specify sex; check context',except_source=explicit)
            contradiction(r'\bkakak(?:nya|ku|mu)?\b',r'\b(?:older|elder|big)\s+(?:brother|sister)\b',
                          'older sibling does not itself specify sex; check context',except_source=explicit)
        elif code=='ko':
            contradiction(r'(?<![남여])동생',r'\b(?:younger|little)\s+(?:brother|sister)\b',
                          'younger sibling does not itself specify sex; check context',
                          except_source=r'남동생|여동생|남자|여자|형제|자매')
        elif code in ('tl','fil'):
            contradiction(r'\bkapatid\b',r'\b(?:brother|sister)(?:s)?\b',
                          'sibling does not itself specify sex; check context',
                          except_source=r'\b(?:lalaki|babae|ate|kuya)\b')
            neg=find(r'\bhindi\s+pa\b',source)
            if neg and not find(r"\b(?:not|never|yet\s+to|no\s+[^.!?]{0,30}yet)\b|n['’]t\b",target):
                hits.append(f'Source {neg.group()!r} requires negation or incomplete-aspect equivalent; check target')
        elif code=='tr':
            # Possessive and case suffixes do not themselves specify sex.
            # This is a review cue for a narrowed kinship noun, not a
            # rewrite, and explicit surrounding sex descriptions override it.
            contradiction(r'\bkardeş(?:im|in|i|imiz|iniz|leri)?(?:in|ın|e|a|den|dan|de|da|le|la)?\b',
                          r'\b(?:brother|sister)(?:s)?\b',
                          'sibling does not itself specify sex; check context',
                          except_source=r'\b(?:erkek|kız|kadın|adam|abi|abla|ağabey|birader)\b')
        elif code=='nl':
            contradiction(r'\b(?:gedoofd|uitgedoofd)\b',r'\b(?:dimmed|dimmer|dim)\b',
                          'extinguished is not merely reduced in brightness',
                          except_source=r'\b(?:gedimd|dimmen|zwakker)\b')
    if code=='de' and lang in ('english','french'):
        # A sentence with both document types requires human/model analysis of
        # their roles; presence/order alone cannot tell which one is negated.
        identity=r'\bPersonalausweis(?:es|e|en)?\b'
        passport=r'\bReisepass(?:es|e|en)?\b'
        if lang=='english':
            contradiction(identity,r'\bpassport(?:s)?\b','identity card is not a passport',except_source=passport,except_context=False)
            contradiction(passport,r'\bidentity\s+card(?:s)?\b','passport is not an identity card',except_source=identity,except_context=False)
        else:
            contradiction(identity,r'\bpasseport(?:s)?\b','identity card is not a passport',except_source=passport,except_context=False)
            contradiction(passport,r'\bcarte(?:s)?\s+d[’\']identit[ée]\b','passport is not an identity card',except_source=identity,except_context=False)
    return hits
