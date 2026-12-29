"""Source-bound multi-volume planning and continuity progress.

Each volume keeps its original ledger and chapter artifacts. A new append-only
master canon can be compared without rewriting already verified prose. Earlier
drafts become explicitly stale only when their actual bound scene facts change.
No source, accepted canon or publication is modified by this operation.
"""
from __future__ import annotations
import argparse,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon,canon_series_plan as series,canon_chapter as chapter
from deepthort_local import canon_series_assemble as assembly,long_form_writing as writing,typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file
from deepthort_local.structured_source import strict_json

SCHEMA='cobble-canon-saga-audit-v1'
MAX_VOLUMES=64
MAX_CHAPTERS=6400
LINKS=('continuity','foreshadow','callback','shared-artifact')

def sha(raw):return hashlib.sha256(raw).hexdigest()

def checked(s):
    if not isinstance(s,dict) or set(s)!={'canon','title','volumes','links','require_complete'} or not canon.string(s['canon'],300) or type(s['require_complete']) is not bool:
        raise ValueError('Expected current canon, saga title, ordered volumes, planned links and completion flag')
    writing.literal(s['title'],200)
    if not isinstance(s['volumes'],list) or not 1<=len(s['volumes'])<=MAX_VOLUMES:
        raise ValueError('One to 64 planned volumes')
    ids=set();sources=set();chapters=0
    for row in s['volumes']:
        if not isinstance(row,dict) or set(row)!={'id','plan','drafts','manuscript'} or not canon.identifier(row['id']) or row['id'] in ids or not canon.string(row['plan'],300):
            raise ValueError('Invalid volume id or exact plan path')
        ids.add(row['id'])
        if not isinstance(row['drafts'],list) or len(row['drafts'])>100 or not all(canon.string(x,300) for x in row['drafts']):
            raise ValueError('Up to 100 existing distinct draft unit paths per volume')
        if row['manuscript'] is not None and not canon.string(row['manuscript'],300):raise ValueError('Expected manuscript path or null')
        group=[row['plan'],*row['drafts']]+([row['manuscript']] if row['manuscript'] else [])
        for name in group:
            if name.casefold() in sources:raise ValueError('One exact source file cannot represent two volume roles')
            sources.add(name.casefold())
        chapters+=len(row['drafts'])
    if chapters>MAX_CHAPTERS:raise ValueError('Draft-unit ceiling exceeded')
    if not isinstance(s['links'],list) or len(s['links'])>512:raise ValueError('Too many planned cross-volume links')
    link_ids=set()
    for link in s['links']:
        if not isinstance(link,dict) or set(link)!={'id','kind','from','to','note'} or not canon.identifier(link['id']) or link['id'] in link_ids or link['kind'] not in LINKS:
            raise ValueError('Invalid narrative link')
        link_ids.add(link['id']);writing.literal(link['note'],500)
        for end in (link['from'],link['to']):
            if not isinstance(end,dict) or set(end)!={'volume','chapter','event'} or not all(canon.identifier(v) for v in end.values()) or end['volume'] not in ids:
                raise ValueError('Narrative link requires exact planned volume, chapter and scoped event IDs')
        if link['from']==link['to']:raise ValueError('A narrative link cannot refer to itself')
    return s

def paths(root,s,exclude):
    root=Path(root).resolve(strict=True);checked(s)
    result=[];seen=set();roles={}
    def add(name,suffix,role):
        path=guard.path_for(root,name,exclude,{suffix},exists=True)
        key=str(path).casefold()
        if key in seen:
            if role!='canon' or roles[key]!='canon':raise ValueError('Ambiguous source role')
            return
        seen.add(key);roles[key]=role;result.append(path)
    add(s['canon'],'.json','canon')
    for volume in s['volumes']:
        add(volume['plan'],'.json','plan')
        raw=guard.read_bound(result[-1],guard.MAX_SPEC)
        plan=series.checked(strict_json(raw.decode('utf-8-sig')))
        add(plan['canon'],'.json','canon')
        for draft in volume['drafts']:add(draft,'.json','draft')
        if volume['manuscript']:add(volume['manuscript'],'.txt','manuscript')
    return result

def is_append_only(old,new):
    canon.ledger(old);canon.ledger(new)
    a=strict_json(old.decode('utf-8-sig'));b=strict_json(new.decode('utf-8-sig'))
    return all(a[key]==b[key][:len(a[key])] for key in ('branches','events'))

def _verified_draft(raw,plan_path,plan_raw,ledger_raw,expected):
    proof=strict_json(raw.decode('utf-8-sig'))
    if not isinstance(proof,dict) or proof.get('schema')!=chapter.SCHEMA or proof.get('chapter')!=expected:
        raise ValueError('Wrong chapter artifact or plan')
    spec=dict(series_plan=plan_path,chapter_id=expected['id'],paragraphs=proof['paragraphs'],claims=proof['claims'])
    if proof.get('citation_method')=='host-literal-anchor':
        spec.update(plan_sha256=proof['plan_sha256'],ledger_sha256=proof['ledger_sha256'],citation_method='host-literal-anchor')
    if chapter.verified(spec,plan_raw,ledger_raw)!=proof:raise ValueError('Altered chapter proof')
    return proof

def audit(s,read):
    checked(s)
    master=read(s['canon'],canon.MAX_LEDGER);canon.ledger(master)
    report=[];index={};issues=[];total=0
    for volume_no,v in enumerate(s['volumes'],1):
        plan_raw=read(v['plan'],guard.MAX_SPEC)
        p=series.checked(strict_json(plan_raw.decode('utf-8-sig')))
        original=read(p['canon'],canon.MAX_LEDGER)
        old=series.resolve(p,original)
        lineage=is_append_only(original,master)
        try:current=series.resolve(p,master) if lineage else {}
        except ValueError:current={}
        if not lineage:issues.append({'volume':v['id'],'kind':'ledger_lineage_mismatch'})
        total+=len(p['chapters'])
        if total>MAX_CHAPTERS:raise ValueError('Saga exceeds chapter-unit ceiling')
        drafts={};last=-1;blobs=[]
        by_id={c['id']:(i,c) for i,c in enumerate(p['chapters'])}
        for name in v['drafts']:
            raw=read(name,guard.MAX_SPEC);data=strict_json(raw.decode('utf-8-sig'))
            if not isinstance(data,dict) or not isinstance(data.get('chapter'),dict):raise ValueError('Invalid draft artifact')
            cid=data['chapter'].get('id')
            if cid not in by_id or by_id[cid][0]<=last:raise ValueError('Drafts must be ordered unique units of their own volume')
            last,expected=by_id[cid]
            proof=_verified_draft(raw,v['plan'],plan_raw,original,expected)
            drafts[cid]={'path':name,'sha256':sha(raw),'words':sum(len(x.split()) for x in proof['paragraphs'])}
            blobs.append(raw)
        rows=[]
        for chapter_no,c in enumerate(p['chapters'],1):
            cid=c['id'];prior=old[cid];now=current.get(cid,[])
            changed=({e['id']:e for e in prior}!={e['id']:e for e in now})
            if changed:
                issues.append({'volume':v['id'],'chapter':cid,'kind':'canon_scope_changed',
                    'old_event_ids':[e['id'] for e in prior],'current_event_ids':[e['id'] for e in now]})
            record={'id':cid,'reading_order':chapter_no,'branch':c['branch'],'year':c['year'],'viewpoint':c['viewpoint'],'voice':c['voice'],
                    'original_event_ids':[e['id'] for e in prior],'current_event_ids':[e['id'] for e in now],
                    'current_compatible':lineage and not changed,'draft':drafts.get(cid),
                    'carry_forward_possible':lineage and not changed and cid in drafts and original!=master}
            rows.append(record)
            index[(v['id'],cid)]={'reading_order':(volume_no,chapter_no),'old':{e['id']:e for e in prior},
                                  'current':{e['id']:e for e in now},'compatible':record['current_compatible']}
        assembled=None
        if v['manuscript']:
            if len(blobs)!=len(p['chapters']):raise ValueError('A manuscript needs every exact draft unit in its volume')
            expected,sections,voices=assembly.assemble({'series_plan':v['plan'],'chapters':v['drafts']},plan_raw,original,blobs)
            actual=read(v['manuscript'],guard.MAX_INPUT)
            if actual!=expected:raise ValueError('Manuscript does not reopen from its exact reviewed chapters')
            assembled={'path':v['manuscript'],'sha256':sha(actual),'words':sum(x['words'] for x in sections)}
        status='stale' if not all(c['current_compatible'] for c in rows) else ('assembled' if assembled else 'draft_complete' if len(drafts)==len(rows) else 'in_progress' if drafts else 'planned')
        report.append({'id':v['id'],'reading_order':volume_no,'title':p['title'],'plan':v['plan'],'plan_sha256':sha(plan_raw),
            'original_canon':p['canon'],'original_canon_sha256':sha(original),'append_only_lineage':lineage,
            'chapters':rows,'drafted_units':len(drafts),'planned_units':len(rows),'manuscript':assembled,'status':status})
    links=[]
    for link in s['links']:
        ends=[]
        for side in ('from','to'):
            end=link[side];row=index.get((end['volume'],end['chapter']))
            if not row or end['event'] not in row['old']:raise ValueError('Link cites an event outside its planned chapter scope')
            ends.append((row,row['old'][end['event']]))
        if link['kind'] in ('foreshadow','callback') and ends[0][0]['reading_order']>=ends[1][0]['reading_order']:
            raise ValueError('Foreshadow/callback must follow reader publication order, not world chronology')
        if link['kind']=='shared-artifact':
            a,b=(entry for _,entry in ends)
            if not (a['kind']==b['kind']=='artifact' and a['subject']==b['subject'] and a['property']==b['property'] in ('origin','passage') and a['value']==b['value']):
                raise ValueError('Shared artifact link must preserve the exact identity and immutable origin/passage')
        compatible=all(row['compatible'] and row['current'].get(e['id'])==e for row,e in ends)
        if not compatible:issues.append({'link':link['id'],'kind':'linked_scope_changed'})
        links.append(dict(link,source_bound=True,current_compatible=compatible,story_payoff_verified=False))
    assembled_count=sum(v['status']=='assembled' for v in report)
    complete=assembled_count==len(report) and not issues
    return {'schema':SCHEMA,'title':s['title'],'current_canon':s['canon'],'current_canon_sha256':sha(master),
            'volumes':report,'links':links,'issues':issues,'planned_volumes':len(report),'assembled_compatible_volumes':assembled_count,
            'planned_units':total,'drafted_units':sum(v['drafted_units'] for v in report),
            'requested_complete':s['require_complete'],'source_bound_complete':complete,
            'completion_requirement_met':not s['require_complete'] or complete,'canon_changed':False,
            'literary_quality_verified':False,'unreported_claims_verified':False,'published':False}

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or not 3<=len(plan['guards'])<=MAX_CHAPTERS+MAX_VOLUMES*3+2:
        raise ValueError('Missing reviewed exact saga sources')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    root=Path(root).resolve(strict=True);pp=paths(root,s,plan['exclude'])
    if [snapshot_file(x) for x in pp]!=plan['guards'][1:]:raise ValueError('Reviewed saga source changed')
    resolved={p.relative_to(root).as_posix():(p,g) for p,g in zip(pp,plan['guards'][1:],strict=True)}
    def read(name,limit):
        p,g=resolved[name];return guard.exact(p,g,limit)
    return s,dst,read

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),s,plan['exclude']))
    _,_,read=validate(root,plan);result=audit(s,read)
    return plan,dict(s,reviewed_summary={k:result[k] for k in ('planned_volumes','assembled_compatible_volumes','planned_units','drafted_units','issues','source_bound_complete')},
        scope='Read-only exact saga continuity and readiness; no canon updates or publication.')

def execute(root,plan):
    s,dst,read=validate(root,plan);result=audit(s,read)
    digest=guard.publish(json.dumps(result,sort_keys=True,indent=2,ensure_ascii=True).encode(),dst,lambda:validate(root,plan))
    return {'status':'canon_saga_audit_recorded','output':plan['output'],'sha256':digest,
            'planned_volumes':result['planned_volumes'],'assembled_compatible_volumes':result['assembled_compatible_volumes'],
            'planned_units':result['planned_units'],'drafted_units':result['drafted_units'],'issues':len(result['issues']),
            'source_bound_complete':result['source_bound_complete'],'completion_requirement_met':result['completion_requirement_met'],
            'canon_changed':False,'literary_quality_verified':False,'published':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as err:print(json.dumps({'status':'blocked','error_type':type(err).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
