"""Owned two-chapter writing/continuity fixture; no owner manuscript or publication."""
from __future__ import annotations
import hashlib,json,re
from difflib import SequenceMatcher
from deepthort_local import canon_chapter as chapter,canon_series_assemble as assemble
from deepthort_local.chat_action_router import typed_model_json
from ci_canon_quest_evidence import ledger_fixture,PASSAGE
def sha(b):return hashlib.sha256(b).hexdigest()
def fixture():
    ledger=json.loads(ledger_fixture())
    def event(id,branch,year,subject,prop,value):
        return dict(id=id,branch=branch,year=year,kind='fact',subject=subject,property=prop,value=value)
    ledger['events'].extend([event('soul-origin','origin',0,'traveller','soul','Mera'),
        event('body-origin','origin',650,'traveller','body','courier'),
        event('body-alt','divergent',150,'traveller','body','musician'),
        event('friend-origin','origin',650,'friend','fate','died')])
    def facts(body):
        return [dict(kind='fact',subject='traveller',property='soul'),dict(kind='fact',subject='traveller',property='body'),
                dict(kind='artifact',subject='copy-1',property='passage')]+([dict(kind='fact',subject='friend',property='fate')] if body=='courier' else [])
    plan=dict(canon='chronicle.json',title='The Glass River',chapters=[
        dict(id='origin-chapter',heading='The courier',branch='origin',year=650,viewpoint='first person, Mera',voice='intimate hesitant first-person, short rhythmic sentences',
             directive='A courier\'s friend has died. Show their grief through a concrete action, then they open the book seeking comfort. The narrator identifies themself as Mera, a courier. No new approved canon.',min_words=65,facts=facts('courier')),
        dict(id='alternate-chapter',heading='The musician',branch='divergent',year=150,viewpoint='close third person, Mera',voice='reflective third-person with longer melodic sentences',
             directive='Mera is now a musician. A carried copy preserves the exact passage. Show a quiet moment of recognition through sound; use the word musician. No new approved canon.',min_words=65,facts=facts('musician'))])
    return json.dumps(ledger).encode(),json.dumps(plan).encode()
LARGE_PLAN_REQUEST='Create canon series plan for exactly two chapters from master.json. First branch origin year 650, Mera courier whose friend died, first person. Second branch divergent year 150, Mera musician, third person. Both read the glass river passage. Preserve exact canon facts. Save series-plan.json.'
def large_plan_fixture():
    raw,_=fixture();master=json.loads(raw)
    for i in range(220):
        master['events'].append(dict(id='noise-'+str(i),branch='origin',year=100 if i%2 else 650,
            kind='fact',subject='widget-'+str(i),property='size',value='Unrelated industrial equipment dimension '+str(i)))
    return json.dumps(master).encode()

def verify_large_plan(raw,candidate,calls):
    from deepthort_local import canon_series_plan as series
    if raw!=large_plan_fixture() or not calls or any(c['generation'].get('budget_observed') is not True for c in calls):
        raise ValueError('Large master source or actual generation evidence mismatch')
    context=series.planning_context(raw,LARGE_PLAN_REQUEST);offered={r['id'] for r in context['records']}
    if context['scope']['master_event_count']!=232 or any(i.startswith('noise-') for i in offered):
        raise ValueError('Large master retrieval admitted irrelevant distractors')
    native=typed_model_json(calls[-1]['answer'])
    spec=series.checked(candidate['spec']);chapters=spec['chapters']
    if candidate['output']!='series-plan.json' or native['output']!=candidate['output'] or spec['canon']!='master.json' or spec['title']!=native['title']:
        raise ValueError('Model plan output or title changed')
    if [(c['branch'],c['year'],c['viewpoint'].replace('-',' ')) for c in chapters]!=[('origin',650,'first person'),('divergent',150,'third person')]:
        raise ValueError('Requested era, chapter order or perspective not preserved')
    resolved=series.validate_planning_view(spec,raw,context)
    required=[{'text-origin','friend-origin','body-origin','soul-origin'},{'text-alt','body-alt','soul-origin'}]
    if len(native['chapters'])!=len(chapters):raise ValueError('Model chapter count changed')
    for chapter,row,wanted in zip(chapters,native['chapters'],required,strict=True):
        event_ids=[r['id'] for r in resolved[chapter['id']]]
        if not wanted<=set(event_ids) or row['event_ids']!=event_ids or {k:v for k,v in row.items() if k!='event_ids'}!={k:v for k,v in chapter.items() if k!='facts'}:
            raise ValueError('Model-selected passage, narrative or branch fact mismatch')
    return dict(chapters=2,master_records=232,retrieved_records=len(offered),scope_verified=True,
        exact_passages=True,distinct_viewpoints=True,master_sha256=sha(raw))
def request(id):return 'Draft canon chapter from series-plan.json, chapter id '+id+'. Follow exact perspective, distinct voice and required facts. Save '+id+'.json.'
def verify_drafts(raw_ledger,raw_plan,results):
    ledger,plan=fixture()
    if raw_ledger!=ledger or raw_plan!=plan:raise ValueError('Synthetic sources changed')
    plan_data=json.loads(plan);proofs=[]
    if len(results)!=len(plan_data['chapters']):raise ValueError('Missing chapter unit')
    for e,row in zip(plan_data['chapters'],results,strict=True):
        draft=row['draft'];calls=row['calls']
        if not 2<=len(calls)<=4 or any(c['generation'].get('budget_observed') is not True for c in calls):
            raise ValueError('Native model output receipt missing')
        authored=typed_model_json(calls[-1]['answer'])
        from deepthort_local import canon_series_plan as series
        context=dict(chapter=e,events=series.resolve(plan_data,ledger)[e['id']],plan_sha256=sha(plan),ledger_sha256=sha(ledger))
        opening_candidates=[]
        for call in calls[:-1]:
            try:opening_candidates.append(chapter.checked_opening(typed_model_json(call['answer']),context))
            except (ValueError,TypeError,KeyError):continue
        if len(opening_candidates)!=1:raise ValueError('Exactly one accepted model-authored opening required')
        if draft!=chapter.draft_from_answer(authored,context,'series-plan.json',opening_candidates[0]):
            raise ValueError('Model prose or exact context binding changed')
        proof=chapter.verified(draft,plan,ledger)
        if proof!=row['proof'] or proof['chapter']!=e:raise ValueError('Chapter receipt mismatch')
        proofs.append(proof)
    strings=[' '.join(r['paragraphs']) for r in proofs]
    first_words=re.findall(r"[A-Za-z']+",strings[0].casefold());second_words=re.findall(r"[A-Za-z']+",strings[1].casefold())
    if first_words.count('i')<2 or second_words.count('mera')<1 or second_words.count('i')>1:
        raise ValueError('Distinct requested narrative perspectives not observed')
    if SequenceMatcher(None,first_words,second_words,autojunk=False).ratio()>=.8:
        raise ValueError('Distinct chapter prose is near-copy')
    return proofs

def verify_scene_specificity(proofs):
    # Narrow fixture-level checks, not a universal literary score. Detect
    # whether the concrete requested story elements reached the actual prose.
    first=' '.join(proofs[0]['paragraphs']).casefold()
    second=' '.join(proofs[1]['paragraphs']).casefold()
    first_end=' '.join(proofs[0]['paragraphs'][1:]).replace(PASSAGE,'').casefold()
    second_end=' '.join(proofs[1]['paragraphs'][1:]).replace(PASSAGE,'').casefold()
    if 'friend' not in first or not re.search(r'\b(?:lost|loss|missing|gone|died|dead)\b',first):
        raise ValueError('Origin scene did not depict the requested loss of a friend')
    if not re.search(r'\b(?:note|notes|melody|sound|hummed|sang|song|instrument|piano|strings)\b',second):
        raise ValueError('Alternate scene did not show sound or music')
    if not all(re.search(r'\b(?:river|name|forgotten|remembered)\b',ending) for ending in (first_end,second_end)):
        raise ValueError('Reaction does not visibly relate to the approved passage imagery')
    for proof in proofs:
        for prose in proof['paragraphs']:chapter.check_no_meta_prose(prose)
    return dict(requested_scene_elements_observed=True,passage_imagery_referenced=True,literary_quality_verified=False)
def verify_manuscript(raw,proofs,ledger,plan):
    spec={'series_plan':'series-plan.json','chapters':['origin-chapter.json','alternate-chapter.json']}
    blobs=[json.dumps(p,sort_keys=True,ensure_ascii=True).encode() for p in proofs]
    expected,sections,voices=assemble.assemble(spec,plan,ledger,blobs)
    if raw!=expected or raw.decode().count(PASSAGE)!=2 or len(sections)!=2 or len(set(voices))!=2:
        raise ValueError('Reopened chapter assembly mismatch')
    return dict(chapters=2,words=sum(r['words'] for r in sections),declared_claims_verified=True,
        verbatim_passages=2,distinct_perspectives_observed=True,source_bound_reopen_verified=True,
        literary_quality_verified=False,unreported_claims_verified=False,whole_series_verified=False)
