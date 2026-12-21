"""Quote-bound script reference decoding; no invented readings or translation."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.source_credibility import load_report
from deepthort_local.action_guards import snapshot_file
from deepthort_local.gemma_inscription import photo

SCHEMA='cobble-symbol-reference-v1'
IDENTITY={'work','edition','variant','script','mode','language'}
MAX_REPORT=4*1024*1024

def text(value,n):
    return isinstance(value,str) and 0<len(value.strip())<=n and not any(ord(c)<32 for c in value)

def anchor(a):
    return (isinstance(a,dict) and set(a)=={'line','start','quote'} and type(a['line']) is int and a['line']>0
            and type(a['start']) is int and a['start']>=0 and text(a['quote'],500))

def checked(s):
    # The photo is optional. If present, signs need bounding boxes on that exact
    # image. Candidate glyph labels are supplied observations, not verified OCR.
    # Evidence is an original multi-source research report. Each reference
    # cites retrieved source id S1-S5 and exact line/start/quote anchors.
    keys_expected={'research','image','identity','references','observations','mappings','dictionary'}
    if not isinstance(s,dict) or set(s) not in (keys_expected,keys_expected|{'observation_report'}):
        raise ValueError('Expected research, optional image, identity, source references, observations, mappings and dictionary')
    if not text(s['research'],300) or (s['image'] is not None and not text(s['image'],300)):
        raise ValueError('Invalid source paths')
    if 'observation_report' in s and (not text(s['observation_report'],300) or s['image'] is None or s['observations']!=[]):
        raise ValueError('Use the exact observation report and photo, with empty inline observations')
    ident=s['identity']
    if not isinstance(ident,dict) or set(ident)!=IDENTITY or any(not text(x,80) for x in ident.values()):
        raise ValueError('Specify work, edition, variant, script, mode, and language separately')
    if not isinstance(s['references'],list) or not 1<=len(s['references'])<=10:
        raise ValueError('Choose reviewed glyph sheet or dictionary sources')
    keys=set()
    for r in s['references']:
        if (not isinstance(r,dict) or set(r)!={'source_id','kind','identity_quotes'} or not isinstance(r['source_id'],str)
            or not re.fullmatch(r'S[1-5]',r['source_id']) or r['kind'] not in ('sheet','dictionary')
            or not isinstance(r['identity_quotes'],list) or not 1<=len(r['identity_quotes'])<=6
            or not all(anchor(a) for a in r['identity_quotes'])):
            raise ValueError('Each source requires exact identity excerpts')
        key=(r['source_id'],r['kind'])
        if key in keys:raise ValueError('Duplicate reference role')
        keys.add(key)
    if not any(kind=='sheet' for _,kind in keys):raise ValueError('A source-matched glyph sheet is required')
    observations=s['observations']
    if not isinstance(observations,list) or not (0 if 'observation_report' in s else 1)<=len(observations)<=160:
        raise ValueError('Use one to 160 observed signs')
    for row in observations:
        if not isinstance(row,dict) or set(row)!={'candidates','box'} or not isinstance(row['candidates'],list) or len(row['candidates'])>5:
            raise ValueError('Each observed sign needs possible glyphs and box or null')
        if any(not text(x,40) for x in row['candidates']) or len(set(row['candidates']))!=len(row['candidates']):
            raise ValueError('Invalid duplicate candidate glyph')
        b=row['box']
        if s['image'] is None:
            if b is not None:raise ValueError('Image boxes require image')
        elif not isinstance(b,list) or len(b)!=4 or any(type(x) is not int for x in b) or min(b[:2])<0 or min(b[2:])<1:
            raise ValueError('Exact image region required')
    for kind,left,right in [('mappings','glyph','token'),('dictionary','token','gloss')]:
        rows=s[kind]
        if not isinstance(rows,list) or len(rows)>300:
            raise ValueError('Invalid reference entry list')
        for r in rows:
            if (not isinstance(r,dict) or set(r)!={left,right,'source_id','quote'} or
                    not text(r[left],80) or not text(r[right],160) or not isinstance(r['source_id'],str) or not anchor(r['quote'])
                    or (r['source_id'],'sheet' if kind=='mappings' else 'dictionary') not in keys):
                raise ValueError('Reference entry must identify a correctly scoped source and exact quote')
    return s

def paths(root,s,exclude):
    r=guard.path_for(root,s['research'],exclude,{'.json'},exists=True)
    if r.stat().st_size>MAX_REPORT:raise ValueError('Research report exceeds bound')
    if s['image'] is None:return [r]
    image=guard.path_for(root,s['image'],exclude,{'.png','.jpg','.jpeg'},exists=True)
    if image.stat().st_size>guard.MAX_INPUT:raise ValueError('Image exceeds bound')
    if 'observation_report' not in s:return [r,image]
    obs=guard.path_for(root,s['observation_report'],exclude,{'.json'},exists=True)
    if obs==r or obs.stat().st_size>MAX_REPORT:raise ValueError('Invalid observation report path')
    return [r,image,obs]

def literal_quote(source,a):
    lines=source['evidence']['text'].split('\n')
    i=a['line']-1;start=a['start'];quote=a['quote']
    if i>=len(lines) or lines[i][start:start+len(quote)]!=quote:
        raise ValueError('Reference excerpt does not match exact retrieved source')
    return quote

def contains(value,quote,*,case_sensitive=False):
    # Require literal tokens, not a substring of another alphanumeric word.
    return re.search(r'(?<![\w])'+re.escape(value)+r'(?![\w])',quote,0 if case_sensitive else re.I) is not None

def observation_rows(raw,image_raw,original):
    from .gemma_inscription import SCHEMA as OBS_SCHEMA,MAX_SIGNS
    from .structured_source import strict_json
    value=strict_json(raw.decode('utf-8'))
    if (not isinstance(value,dict) or value.get('schema')!=OBS_SCHEMA
        or value.get('image_sha256')!=hashlib.sha256(image_raw).hexdigest()
        or value.get('image_dimensions')!=original or value.get('observations_verified') is not False
        or value.get('translation_verified') is not False or not isinstance(value.get('observations'),list)
        or not 1<=len(value['observations'])<=MAX_SIGNS):
        raise ValueError('Observation report does not describe signs on this exact photo')
    return value['observations']

def decode(s,report_raw,image_raw=None,observation_raw=None):
    checked(s)
    report=load_report(report_raw)
    sources={r['id']:r for r in report['sources'] if r['status']=='retrieved'}
    verified={}
    for r in s['references']:
        src=sources.get(r['source_id'])
        if not src:raise ValueError('Source unavailable; no glyph table may be invented')
        evidence=' '.join(literal_quote(src,a) for a in r['identity_quotes'])
        fields=IDENTITY if r['kind']=='sheet' else {'language'}
        if not all(contains(s['identity'][field],evidence) for field in fields):
            raise ValueError('Reference does not match the reviewed script/edition or dictionary language')
        verified[(r['source_id'],r['kind'])]=src
    def entries(rows,kind,left,right):
        index={}
        for r in rows:
            src=verified[(r['source_id'],kind)]
            quote=literal_quote(src,r['quote'])
            if not contains(r[left],quote,case_sensitive=True) or not contains(r[right],quote,case_sensitive=True):
                raise ValueError('Proposed mapping or gloss absent from cited excerpt')
            index.setdefault(r[left],{}).setdefault(r[right],[]).append(
                {'url':src['url'],'source_id':r['source_id'],'text_sha256':src['evidence']['text_sha256'],'quote':r['quote']})
        return index
    glyphs=entries(s['mappings'],'sheet','glyph','token')
    lexicon=entries(s['dictionary'],'dictionary','token','gloss')
    dimensions=None
    if image_raw is not None:
        with photo(image_raw) as img:dimensions=list(img.size)
    if (dimensions is None)!=(s['image'] is None):raise ValueError('Reviewed image presence differs')
    if (observation_raw is not None)!=('observation_report' in s):
        raise ValueError('Reviewed observation report presence differs')
    observed=s['observations']
    if observation_raw is not None:
        observed=observation_rows(observation_raw,image_raw,dimensions)
        # Reuse every normal candidate/box validator; never trust a report
        # merely because it claims to have come from the native worker.
        inline={k:v for k,v in s.items() if k!='observation_report'}
        inline['observations']=observed
        checked(inline)
    signs=[]
    for n,obs in enumerate(observed,1):
        box=obs['box']
        if dimensions and (box[0]+box[2]>dimensions[0] or box[1]+box[3]>dimensions[1]):
            raise ValueError('Observation outside reviewed image')
        alternatives=[]
        for glyph in obs['candidates']:
            choices=glyphs.get(glyph,{})
            alternatives.append({'glyph':glyph,'tokens':[{'token':v,'references':refs,
                'dictionary_glosses':[{'gloss':g,'references':citations} for g,citations in lexicon.get(v,{}).items()]}
                for v,refs in sorted(choices.items())]})
        count=sum(len(a['tokens']) for a in alternatives)
        status='unresolved' if count==0 else 'reference_candidate' if len(alternatives)==1 and count==1 else 'ambiguous'
        signs.append({'ordinal':n,'box':box,'status':status,'alternatives':alternatives})
    reading=[row['alternatives'][0]['tokens'][0]['token'] if row['status']=='reference_candidate' else '?' for row in signs]
    return {'schema':SCHEMA,'identity':s['identity'],'source_report_sha256':hashlib.sha256(report_raw).hexdigest(),
        'image_sha256':hashlib.sha256(image_raw).hexdigest() if image_raw is not None else None,
        'image_dimensions':dimensions,'observation_report_sha256':hashlib.sha256(observation_raw).hexdigest() if observation_raw is not None else None,'signs':signs,'provisional_transliteration':' '.join(reading),
        'ambiguities':sum(r['status']=='ambiguous' for r in signs),'unresolved':sum(r['status']=='unresolved' for r in signs),
        'observations_verified':False,'reference_authenticity_independently_verified':False,
        'translation_verified':False,'dictionary_glosses_are_candidates':True,
        'limitations':'Exact literal source excerpts checked; semantic mapping and source identity require independent review. No automatic image reading, restoration, pronunciation, or complete translation.'}

def reference_context(root,relative,exclude):
    path=guard.path_for(root,relative,exclude,{'.json'},exists=True)
    report=load_report(guard.exact(path,snapshot_file(path),MAX_REPORT))
    selected=[];size=0
    for src in report['sources']:
        if src['status']!='retrieved':continue
        excerpts=[]
        for i,line in enumerate(src['evidence']['text'].split('\n')[:5],1):
            if line.strip():excerpts.append({'line':i,'start':0,'quote':line[:240]})
        for ex in src['excerpts']:
            item={'line':ex['line'],'start':ex['start'],'quote':ex['text'][:240]}
            if item not in excerpts:excerpts.append(item)
        entry={'id':src['id'],'excerpts':[]}
        for ex in excerpts:
            cost=len(json.dumps(ex,ensure_ascii=False))
            if size+cost>1750:break
            entry['excerpts'].append(ex);size+=cost
        selected.append(entry)
    return {'research':relative,'sources':selected,'scope':'Bounded excerpts only; omitted or unsupported entries remain unknown.'}

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards']) not in (2,3,4):
        raise ValueError('Invalid script reference review')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    pp=paths(Path(root).resolve(strict=True),s,plan['exclude'])
    if [snapshot_file(p) for p in pp]!=plan['guards'][1:]:raise ValueError('Reviewed evidence or image changed')
    return s,dst,pp

def result(root,plan):
    s,dst,pp=validate(root,plan)
    raws=[guard.exact(p,g,MAX_REPORT if i!=1 else guard.MAX_INPUT) for i,(p,g) in enumerate(zip(pp,plan['guards'][1:]))]
    return dst,decode(s,*raws)

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),s,plan['exclude']))
    _,r=result(root,plan)
    return plan,{'source_spec':s,'provisional_transliteration':r['provisional_transliteration'],
        'unresolved':r['unresolved'],'ambiguities':r['ambiguities'],'scope':r['limitations']}

def execute(root,plan):
    dst,r=result(root,plan)
    payload=json.dumps(r,ensure_ascii=False,indent=2).encode('utf-8')
    sha=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'schema':SCHEMA,'status':'script_reference_candidates_recorded','output':plan['output'],'sha256':sha,
            'unresolved':r['unresolved'],'ambiguities':r['ambiguities'],'translation_verified':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':str(e)[:300]}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
