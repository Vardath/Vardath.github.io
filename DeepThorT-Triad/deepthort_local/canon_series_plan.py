"""Reviewed source-bound canon writing plan, reusable across separately drafted chapters."""
from __future__ import annotations
import argparse,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon,typed_project_tool as guard,long_form_writing as writing
SCHEMA='cobble-canon-series-plan-v1'
EXTRA=('canon','.json')

def checked(s):
    if not isinstance(s,dict) or set(s)!={'canon','title','chapters'} or not canon.string(s['canon'],300):
        raise ValueError('Expected selected canon, series title and chapter plan')
    writing.literal(s['title'],200)
    chapters=s['chapters'];ids=set()
    if not isinstance(chapters,list) or not 1<=len(chapters)<=100:raise ValueError('Plan up to 100 chapter units per volume')
    for row in chapters:
        if not isinstance(row,dict) or set(row)!={'id','heading','branch','year','viewpoint','voice','directive','min_words','facts'}:
            raise ValueError('Invalid chapter plan unit')
        if not isinstance(row['id'],str) or not writing.ID.fullmatch(row['id']) or row['id'] in ids or not canon.identifier(row['branch']) or not canon.year(row['year']):
            raise ValueError('Invalid chapter identity or scope')
        ids.add(row['id'])
        for k,n in [('heading',200),('viewpoint',120),('voice',160),('directive',800)]:writing.literal(row[k],n)
        if type(row['min_words']) is not int or not 20<=row['min_words']<=600:raise ValueError('Bounded draft unit word minimum 20–600; larger chapters use multiple units')
        facts=row['facts']
        if not isinstance(facts,list) or not 1<=len(facts)<=8:raise ValueError('Require scoped canon identities')
        keys=set()
        for f in facts:
            if not isinstance(f,dict) or set(f)!={'kind','subject','property'} or f['kind'] not in canon.KINDS or not canon.identifier(f['subject']) or not canon.identifier(f['property']):
                raise ValueError('Invalid required chapter fact')
            key=tuple(f[k] for k in ('kind','subject','property'))
            if key in keys:raise ValueError('Repeated chapter fact')
            keys.add(key)
    return s

def resolve(s,raw):
    checked(s);branches,events=canon.ledger(raw);result={}
    for chapter in s['chapters']:
        rows=[]
        for fact in chapter['facts']:
            event=canon.at(branches,events,dict(fact,branch=chapter['branch'],year=chapter['year']))
            if event is None:raise ValueError('Unresolved required chapter fact '+chapter['id'])
            rows.append(event)
        result[chapter['id']]=rows
    return result

def planning_context(raw,request):
    """Retrieve a bounded exact planning view, not a replacement canon ledger."""
    import re
    branches,events=canon.ledger(raw)
    records=[r for rs in events.values() for r in rs]
    full={'branches':list(branches.values()),'records':records}
    if len(records)<=40 and len(json.dumps(full,ensure_ascii=True,separators=(',',':')))<=5000:
        return full
    words=set(re.findall(r'[a-z0-9]+',re.sub(r'[A-Za-z0-9_./-]+\.json\b',' ',request,flags=re.I).casefold()))
    words-={'plan','the','a','an','of','and','or','from','using','with','for','in','to','on','by','canon','ledger','series','chapter','chapters','book','volume','novel','json','save','output','branch','year','years','draft','drafts','write','create','make'}
    if not words:return None
    anchors=[];viewpoints={}
    anchor_pattern=r'\bbranch\s+([A-Za-z0-9][A-Za-z0-9._-]{0,79})\s*(?:[,;:]?\s*(?:at\s+)?)year\s+(-?\d+)\b'
    locations=list(re.finditer(anchor_pattern,request,re.I))
    for i,location in enumerate(locations):
        name,year=location.groups()
        if name not in branches or not canon.year(int(year)):raise ValueError('Unknown or invalid requested planning era')
        item=(name,int(year))
        if item not in anchors:anchors.append(item)
        # Capture an explicit single locally-scoped perspective; do not
        # infer a viewpoint from character, body or narrator identity.
        end=locations[i+1].start() if i+1<len(locations) else len(request)
        clause=request[location.end():end]
        perspectives=set(re.findall(r'\b(first|second|third)[ -]person\b',clause,re.I))
        if len(perspectives)==1:viewpoints[item]=next(iter(perspectives)).casefold()+' person'
    if len(anchors)>8:raise ValueError('Select up to eight planning eras at a time')
    requested_count=None
    explicit_count=re.search(r'\bexactly\s+(\d{1,3}|one|two|three|four|five|six|seven|eight|nine|ten)\s+chapters?\b',request,re.I)
    if explicit_count:
        num=explicit_count[1].casefold()
        requested_count=int(num) if num.isdigit() else ('one','two','three','four','five','six','seven','eight','nine','ten').index(num)+1
        if not 1<=requested_count<=100:raise ValueError('Plan up to 100 chapter units per volume')
    words-={part for name in branches for part in re.findall(r'[a-z0-9]+',name.casefold())}
    words-={str(year) for _,year in anchors}
    if not words:return None
    if anchors:
        identities={key[1:] for key in events};projected={}
        for branch,year in anchors:
            for kind,subject,prop in identities:
                event=canon.at(branches,events,dict(branch=branch,year=year,kind=kind,subject=subject,property=prop))
                if event is not None:projected[event['id']]=event
        candidates=list(projected.values())
    else:
        candidates=records
    def terms(value):return set(re.findall(r'[a-z0-9]+',str(value).casefold()))
    def scored(row):
        identity=terms(row['subject'])|terms(row['property'])
        value=terms(row['value'])
        return 8*len(words&identity)+3*len(words&value)
    ranked=sorted((row for row in candidates if scored(row)>0),
                  key=lambda row:(-scored(row),row['branch'],row['subject'],row['property'],row['year'],row['id']))
    if not ranked:return None
    selected=[];names={name for name,_ in anchors}
    def include_ancestors(name,target):
        while name is not None:
            target.add(name);name=branches[name]['parent']
    initial=set()
    for name in names:include_ancestors(name,initial)
    def snapshot(rows,branch_names):
        era_ids=[]
        for branch,year in anchors:
            found=[]
            for row in rows:
                effective=canon.at(branches,events,dict(branch=branch,year=year,kind=row['kind'],subject=row['subject'],property=row['property']))
                if effective is not None and effective['id']==row['id']:found.append(row['id'])
            era=dict(branch=branch,year=year,event_ids=found)
            if (branch,year) in viewpoints:era['requested_viewpoint']=viewpoints[(branch,year)]
            era_ids.append(era)
        scope={'master_event_count':len(records),'selected_event_count':len(rows),'requested_eras':[dict(branch=x,year=y) for x,y in anchors],
                'era_event_ids':era_ids,'source_subset_only':True}
        if requested_count is not None:scope['requested_chapter_count']=requested_count
        return {'branches':[b for name,b in branches.items() if name in branch_names],'records':rows,'scope':scope}
    for row in ranked:
        trial_names=set(initial);include_ancestors(row['branch'],trial_names)
        trial=selected+[row]
        if len(trial)>32:break
        if len(json.dumps(snapshot(trial,trial_names),ensure_ascii=True,separators=(',',':')))>5000:continue
        selected=trial;initial=trial_names
    return snapshot(selected,initial) if selected else None

def validate_planning_view(s,raw,context):
    """Model must choose facts whose effective source was actually offered."""
    resolved=resolve(s,raw)
    if context.get('scope',{}).get('source_subset_only'):
        seen={r['id'] for r in context['records']}
        allowed={r['id'] for r in context['branches']}
        anchors={(r['branch'],r['year']) for r in context['scope']['requested_eras']}
        count=context['scope'].get('requested_chapter_count')
        if count is not None and len(s['chapters'])!=count:raise ValueError('Volume plan changed explicitly requested chapter count')
        if anchors and not anchors<={(c['branch'],c['year']) for c in s['chapters']}:
            raise ValueError('Volume plan omitted an explicitly requested era')
        branches,events=canon.ledger(raw)
        missing_passages=[]
        for chapter in s['chapters']:
            selected=resolved[chapter['id']]
            era=next((r for r in context['scope'].get('era_event_ids',[]) if (r['branch'],r['year'])==(chapter['branch'],chapter['year'])),{})
            wanted=era.get('requested_viewpoint')
            if wanted and wanted not in chapter['viewpoint'].casefold().replace('-',' '):
                raise ValueError('Chapter '+chapter['id']+' omitted explicitly requested '+wanted+' viewpoint')
            if chapter['branch'] not in allowed or (anchors and (chapter['branch'],chapter['year']) not in anchors) or any(r['id'] not in seen for r in selected):
                raise ValueError('Volume plan selected canon outside the retrieved planning view; choose the missing subject or era')
            # A scene explicitly reading an approved passage must bind its
            # effective original source, not merely name the passage in prose.
            import re
            directive=chapter['directive'].casefold()
            if re.search(r'\bpassage\b',directive):
                offered=[]
                for r in context['records']:
                    if r['kind']!='artifact' or r['property']!='passage':continue
                    effective=canon.at(branches,events,dict(branch=chapter['branch'],year=chapter['year'],kind=r['kind'],subject=r['subject'],property=r['property']))
                    if effective is not None and effective['id']==r['id']:offered.append(r)
                terms=lambda text:set(re.findall(r'[a-z0-9]+',text.casefold()))-{'the','a','an','and','to','in','of','on','it','he','she','they','passage'}
                matching=[r for r in offered if len(terms(directive)&terms(r['value']))>=2]
                required=matching if matching else offered if len(offered)==1 else []
                if len(required)==1 and required[0]['id'] not in {r['id'] for r in selected}:
                    missing_passages.append('Chapter '+chapter['id']+' references a passage but omitted its exact effective event '+required[0]['id'])
        if missing_passages:raise ValueError('; '.join(missing_passages))
    return resolved

def validate(root,plan):return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
    _,_,p=validate(root,plan);resolved=resolve(s,guard.exact(p,plan['guards'][1],canon.MAX_LEDGER))
    return plan,dict(s,required_event_ids={k:[e['id'] for e in v] for k,v in resolved.items()},scope='Drafting plan, not accepted new canon.')
def execute(root,plan):
    s,dst,p=validate(root,plan);raw=guard.exact(p,plan['guards'][1],canon.MAX_LEDGER);resolved=resolve(s,raw)
    payload=json.dumps(s,sort_keys=True,ensure_ascii=True).encode()
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return dict(status='canon_series_plan_recorded',output=plan['output'],sha256=digest,ledger_sha256=hashlib.sha256(raw).hexdigest(),
        chapters=len(resolved),canon_changed=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
