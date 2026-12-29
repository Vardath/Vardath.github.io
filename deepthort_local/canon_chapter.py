"""Generate/review one durable canon-bound manuscript unit, never rewrite prior chapters."""
from __future__ import annotations
import argparse,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon,typed_project_tool as guard,long_form_writing as writing,canon_series_plan as series
from deepthort_local.action_guards import snapshot_file
from deepthort_local.structured_source import strict_json
SCHEMA='cobble-canon-chapter-v1'
def checked(s):
    if not isinstance(s,dict) or set(s) not in ({'series_plan','chapter_id','paragraphs','claims'},{'series_plan','chapter_id','paragraphs','claims','plan_sha256','ledger_sha256'},{'series_plan','chapter_id','paragraphs','claims','plan_sha256','ledger_sha256','citation_method'}) or not canon.string(s['series_plan'],300) or not isinstance(s['chapter_id'],str) or not writing.ID.fullmatch(s['chapter_id']):
        raise ValueError('Expected exact series plan, chapter ID, paragraphs and cited claims')
    if 'plan_sha256' in s:
        import re
        if any(not isinstance(s[k],str) or not re.fullmatch('[0-9a-f]{64}',s[k]) for k in ('plan_sha256','ledger_sha256')):raise ValueError('Invalid exact source digest')
    if 'citation_method' in s and s['citation_method']!='host-literal-anchor':raise ValueError('Unknown citation method')
    paragraphs=s['paragraphs']
    if not isinstance(paragraphs,list) or not 1<=len(paragraphs)<=12:raise ValueError('Draft one bounded chapter unit')
    for p in paragraphs:writing.literal(p,3000)
    if sum(len(p) for p in paragraphs)>12000:raise ValueError('Chapter unit exceeds bounded text')
    claims=s['claims']
    if not isinstance(claims,list) or not 1<=len(claims)<=8:raise ValueError('Missing required canon citations')
    ids=set()
    for c in claims:
        if not isinstance(c,dict) or set(c)!={'event','quote','value'} or not canon.identifier(c['event']) or c['event'] in ids or not canon.string(c['quote'],1200) or not canon.string(c['value'],1200):
            raise ValueError('Invalid or repeated canon citation')
        ids.add(c['event'])
    return s
def check_narrative_view(paragraphs,chapter):
    """Conservative surface check for explicitly requested grammatical perspective.
    Not a literary/semantic assessment; dialogue can legitimately use any person.
    """
    import re
    viewpoint=chapter['viewpoint'].casefold()
    story=' '.join(paragraphs)
    # Exclude straightforward quoted dialogue before testing narrator pronouns.
    narrator=re.sub(r'["“][^"”]*["”]',' ',story)
    words=re.findall(r"[A-Za-z]+(?:'[A-Za-z]+)?",narrator)
    lower=[w.casefold() for w in words]
    if re.search(r'\bfirst[- ]person\b',viewpoint):
        if sum(w in ('i','me','my','mine','myself',"i'm","i'd","i've","i'll") for w in lower)<3:
            raise ValueError('First-person viewpoint missing: narrator must tell the story using I, me and my, not she/he')
    elif re.search(r'\bthird[- ]person\b',viewpoint):
        if sum(w in ('i','me','my','mine','myself',"i'm","i'd","i've","i'll") for w in lower)>max(1,len(lower)//25):
            raise ValueError('Third-person viewpoint missing: use named character and third-person narrator outside dialogue')

def check_generated_passage_placement(paragraphs,events):
    """Require the single generated source quotation without a near-copy.

    Literal matching alone misses a second copy with a comma in place of the
    final period. Compare only long exact normalized word sequences, not
    thematic echoes or ordinary recurring vocabulary.
    """
    import re
    def words(text):
        return ' '.join(re.findall(r"\w+(?:['’]\w+)?",text.casefold()))
    passages=[e['value'] for e in events if e['kind']=='artifact' and e['property']=='passage']
    if len(passages)!=1:return
    exact=passages[0]
    needle=words(exact)
    if len(needle.split())<8:return
    joined=' '.join(words(p) for p in paragraphs)
    count=len(re.findall(r'(?<!\w)'+re.escape(needle)+r'(?!\w)',joined))
    literal=sum(p.count(exact) for p in paragraphs)
    if count!=1 or literal!=1:
        raise ValueError('Use the full source passage exactly once; remove repeated or punctuation-altered copies. Develop new prose around it.')


def anchored_draft(paragraphs,context,plan_name):
    """Independent exact literal citations from real model prose, not invented claim text."""
    if not isinstance(paragraphs,list) or not 1<=len(paragraphs)<=12:
        raise ValueError('Invalid model-authored draft paragraphs')
    for p in paragraphs:writing.literal(p,3000)
    check_narrative_view(paragraphs,context['chapter'])
    required=context['events']
    paragraphs=list(paragraphs)
    # An author's explicit placeholder gives the reviewed book passage a
    # deliberate insertion location. The host never paraphrases or appends it.
    for e in required:
        if e['kind']!='artifact' or e['property']!='passage':continue
        marker='[[PASSAGE:'+e['id']+']]'
        count=sum(p.count(marker) for p in paragraphs)
        if count:
            if count!=1 or any(e['value'] in p for p in paragraphs):raise ValueError('Passage placement must be unique')
            paragraphs=[p.replace(marker,e['value']) for p in paragraphs]
    if any('[[PASSAGE:' in p for p in paragraphs):raise ValueError('Unknown passage insertion marker')
    missing=[e['value'] for e in required if not any(e['value'] in p for p in paragraphs)]
    if missing:raise ValueError('Draft lacks required exact text: '+repr(missing))
    check_generated_passage_placement(paragraphs,required)
    s=dict(series_plan=plan_name,chapter_id=context['chapter']['id'],paragraphs=paragraphs,
           claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in required],
           plan_sha256=context['plan_sha256'],ledger_sha256=context['ledger_sha256'],citation_method='host-literal-anchor')
    if sum(len(p.split()) for p in paragraphs)<context['chapter']['min_words']:raise ValueError('Draft below word minimum')
    return checked(s)

def check_direct_fate_binding(paragraphs,events):
    """Narrow guard for explicit literal death events, not semantic proof.

    A cited person who died is not interchangeable with their soul, body,
    another person or a hypothetical future death. For simple named subjects
    require a direct literal positive clause; the author can revise naturally.
    """
    import re
    prose=' '.join(paragraphs)
    for event in events:
        subject=event.get('subject','')
        if (event.get('kind')!='fact' or event.get('property')!='fate' or event.get('value')!='died'
                or not re.fullmatch(r'[A-Za-z]+(?: [A-Za-z]+){0,3}',subject)):
            continue
        if not re.search(r"(?<![\w’'])"+re.escape(subject)+r'\s+(?:(?:had|has|recently|just|already|finally)\s+){0,3}died\b',prose,re.I):
            raise ValueError('State the death of the actual subject directly, not the death of a possession, soul or another person: '+subject)

def checked_opening(answer,context):
    """Require actual model-authored introduction to bind non-quotation facts."""
    if not isinstance(answer,dict) or set(answer)!={'opening'}:
        raise ValueError('Expected only an opening paragraph')
    opening=writing.literal(answer['opening'],1500)
    if not 10<=len(opening.split())<=120:
        raise ValueError('Write a natural opening of 10–120 words')
    check_narrative_view([opening],context['chapter'])
    required=[e['value'] for e in context['events'] if not (e['kind']=='artifact' and e['property']=='passage')]
    missing=[v for v in required if v not in opening]
    if missing:raise ValueError('Opening lacks exact literal: '+repr(missing))
    check_no_new_quotation(opening)
    check_no_meta_prose(opening)
    check_direct_fate_binding([opening],context['events'])
    # The mere presence of a person's name does not establish the narrator's
    # identity. For explicit first-person named-soul plans, require the
    # author's actual prose to identify the narrator, not a companion.
    import re
    pov=context['chapter']['viewpoint']
    if re.search(r'\bfirst[- ]person\b',pov,re.I):
        for e in context['events']:
            if e['kind']!='fact' or e['property']!='soul' or e['value'].casefold() not in pov.casefold():continue
            name=re.escape(e['value'])
            if not re.search(r"(?:\bI (?:am|was|have been)\s+|\bI['’]m\s+|\bI,\s*|\bmy name (?:is|was)\s+|\bcall(?:ed|s)? me\s+)"+name+r'(?=\W|$)',opening,re.I):
                raise ValueError('The named viewpoint soul must be the first-person narrator, not a different character: '+e['value'])

    return opening

def check_no_meta_prose(text):
    import re
    if re.search(r'\b(?:approved (?:text|quotation|passage)|required (?:text|string|quotation|passage)|canon ledger|chapter directive|exact manuscript passage)\b',text,re.I):
        raise ValueError('Story prose must not mention writing or verification instructions')

def check_no_new_quotation(text):
    import re
    if re.search(r'''["“”]|‘[^’]+’''',text) or re.search(r"(?<![A-Za-z])'[^'\n]{2,}'(?![A-Za-z])",text):
        raise ValueError('Do not invent or quote additional text around the approved quotation')

def draft_from_answer(answer,context,plan_name,opening=None):
    """For an explicitly required single passage, model writes the prose
    before and after it. The tool inserts only that approved source text
    at the declared boundary, not fabricated prose.
    """
    passages=[e for e in context['events'] if e['kind']=='artifact' and e['property']=='passage']
    if len(passages)==1:
        if opening is not None and isinstance(answer,dict) and set(answer)=={'after'}:
            if not isinstance(answer['after'],list) or not 1<=len(answer['after'])<=6:
                raise ValueError('Write original continuation paragraphs')
            checked_opening({'opening':opening},context)
            from difflib import SequenceMatcher
            import re
            exact=passages[0]['value']
            occurrences=sum(p.count(exact) for p in answer['after'])
            if occurrences>1:raise ValueError('Approved quotation occurs more than once')
            if exact in opening:raise ValueError('Opening must precede the approved quotation')
            for p in answer['after']:
                writing.literal(p,3000)
                check_no_new_quotation(p.replace(exact,''))
                check_no_meta_prose(p.replace(exact,''))
                # The full-paragraph ratio misses a copied sentence block
                # followed by new words. Compare contiguous word spans, not
                # thematic overlap; the exact source passage is exempt.
                prior_words=re.findall(r"\w+(?:['’]\w+)?",opening.casefold())
                later_words=re.findall(r"\w+(?:['’]\w+)?",p.replace(exact,'').casefold())
                longest=SequenceMatcher(None,prior_words,later_words,autojunk=False).find_longest_match(0,len(prior_words),0,len(later_words)).size
                if opening in p or SequenceMatcher(None,opening.casefold(),p.casefold(),autojunk=False).ratio()>=.8 or longest>=16:
                    raise ValueError('Do not repeat the accepted opening or copy a long sentence block from it; advance the scene with new action')
            # Preserve the actual author's placement if it supplied the exact existing
            # passage once; otherwise insert the same source text at the boundary.
            return anchored_draft([opening]+([] if occurrences else [exact])+answer['after'],context,plan_name)
        if opening is not None:raise ValueError('Expected only original ending paragraphs after accepted opening')
        if not isinstance(answer,dict) or set(answer)!={'before','after'}:
            raise ValueError('Expected original before/after prose around one approved quote')
        if not all(isinstance(answer[k],list) and 1<=len(answer[k])<=3 for k in ('before','after')):
            raise ValueError('Write both surrounding prose sections')
        value=passages[0]['value']
        paragraphs=([opening] if opening is not None else [])+answer['before']+[value]+answer['after']
        if opening is not None:
            checked_opening({'opening':opening},context)
            if any(opening in p for p in answer['before']+answer['after']):raise ValueError('Do not repeat the accepted opening')
        if any(value in p for p in answer['before']+answer['after']):raise ValueError('Do not duplicate the inserted quote')
        return anchored_draft(paragraphs,context,plan_name)
    if not isinstance(answer,dict) or set(answer)!={'paragraphs'}:
        raise ValueError('Expected model-authored prose paragraphs')
    return anchored_draft(answer['paragraphs'],context,plan_name)

def paths(root,s,exclude):
    p=guard.path_for(root,s['series_plan'],exclude,{'.json'},exists=True)
    plan=series.checked(strict_json(guard.read_bound(p,guard.MAX_SPEC).decode('utf-8-sig')))
    return [p,guard.path_for(root,plan['canon'],exclude,{'.json'},exists=True)]
def context(root,plan_file,chapter,exclude):
    p=guard.path_for(root,plan_file,exclude,{'.json'},exists=True);raw=guard.read_bound(p,guard.MAX_SPEC)
    plan=series.checked(strict_json(raw.decode('utf-8-sig')))
    ledger=guard.read_bound(guard.path_for(root,plan['canon'],exclude,{'.json'},exists=True),canon.MAX_LEDGER)
    result=series.resolve(plan,ledger)
    row=next((r for r in plan['chapters'] if r['id']==chapter),None)
    if row is None:raise ValueError('Unknown chapter ID')
    return dict(chapter=row,events=result[chapter],plan_sha256=hashlib.sha256(raw).hexdigest(),ledger_sha256=hashlib.sha256(ledger).hexdigest())
def verified(s,raw_plan,raw_ledger):
    checked(s)
    if 'plan_sha256' in s and (s['plan_sha256']!=hashlib.sha256(raw_plan).hexdigest() or s['ledger_sha256']!=hashlib.sha256(raw_ledger).hexdigest()):
        raise ValueError('Canon or plan changed after model drafting')
    plan=series.checked(strict_json(raw_plan.decode('utf-8-sig')))
    chapter=next((r for r in plan['chapters'] if r['id']==s['chapter_id']),None)
    if chapter is None:raise ValueError('Unknown chapter ID')
    check_narrative_view(s['paragraphs'],chapter)
    rows=series.resolve(plan,raw_ledger)[chapter['id']]
    events={e['id']:e for e in rows}
    if set(events)!={c['event'] for c in s['claims']}:raise ValueError('Every required scoped event must be cited exactly once')
    for c in s['claims']:
        event=events[c['event']]
        if c['value']!=event['value'] or not any(c['quote'] in p for p in s['paragraphs']):
            raise ValueError('Claim not literally anchored to exact approved value and draft')
        if event['kind']=='artifact' and event['property']=='passage':
            if c['quote']!=event['value']:raise ValueError('Artifact passage must appear verbatim')
        elif event['value'] not in c['quote']:
            raise ValueError('Declared value must occur literally in its cited draft quote')
    words=sum(len(p.split()) for p in s['paragraphs'])
    if words<chapter['min_words']:raise ValueError('Chapter unit below requested word minimum')
    return dict(schema=SCHEMA,chapter=chapter,paragraphs=s['paragraphs'],claims=s['claims'],words=words,
        plan_sha256=hashlib.sha256(raw_plan).hexdigest(),ledger_sha256=hashlib.sha256(raw_ledger).hexdigest(),
        declared_claims_verified=True,citation_method=s.get('citation_method','provided-literal-anchor'),
        unreported_claims_verified=False,literary_quality_verified=False,canon_changed=False)
def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards'])!=3:raise ValueError('Missing reviewed chapter/plan/ledger')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    p=paths(Path(root).resolve(strict=True),s,plan['exclude'])
    if [snapshot_file(x) for x in p]!=plan['guards'][1:]:raise ValueError('Chapter plan or canon changed')
    return s,dst,guard.exact(p[0],plan['guards'][1],guard.MAX_SPEC),guard.exact(p[1],plan['guards'][2],canon.MAX_LEDGER)
def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),s,plan['exclude']))
    _,_,raw,ledger=validate(root,plan);proof=verified(s,raw,ledger)
    return plan,dict(s,chapter=proof['chapter'],words=proof['words'],draft_only=True)
def execute(root,plan):
    s,dst,raw,ledger=validate(root,plan);proof=verified(s,raw,ledger)
    payload=json.dumps(proof,sort_keys=True,ensure_ascii=True).encode()
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return dict(status='canon_chapter_drafted',output=plan['output'],sha256=digest,plan_sha256=proof['plan_sha256'],
        ledger_sha256=proof['ledger_sha256'],words=proof['words'],declared_claims_verified=True,canon_changed=False,literary_quality_verified=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
