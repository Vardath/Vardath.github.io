"""Create an exact local assistant asset catalog from a reviewed set of files."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local import assistant_library as lib
from deepthort_local.action_guards import snapshot_file

SCHEMA='cobble-assistant-library-build-v1'
SCOPE='assistant'
MAX_TOTAL=24*1024*1024

def checked(spec):
    # A new catalog only: no scanning directories or changing existing libraries.
    # Explicitly name each file and its provenance. Local artifacts do not prove
    # model authorship, even when the owner describes an AI-created design.
    if not isinstance(spec,dict) or set(spec)!={'assets'} or not isinstance(spec['assets'],list) or not 1<=len(spec['assets'])<=6:
        raise ValueError('Specify 1–6 explicit assets in a new library')
    paths=set();names=set()
    for item in spec['assets']:
        if not isinstance(item,dict) or set(item)!={'name','path','category','origin'}:
            raise ValueError('Each asset needs name, path, category and origin')
        # Categories: avatar, artwork, document, audio, video, design, reference.
        # Origins: owner_import or local_artifact.
        if (not isinstance(item['category'],str) or item['category'] not in lib.TYPES or
                not isinstance(item['origin'],str) or item['origin'] not in lib.ORIGINS):
            raise ValueError('Unsupported category or provenance')
        name=lib._label(item['name']).casefold();path=lib._label(item['path'],300).casefold()
        if name in names or path in paths:raise ValueError('Duplicate asset name or path')
        names.add(name);paths.add(path)
    return spec

def paths(root,spec,exclude):
    pp=[guard.path_for(root,item['path'],exclude,lib.TYPES[item['category']],exists=True) for item in spec['assets']]
    sizes=[p.stat().st_size for p in pp]
    if min(sizes)<1 or max(sizes)>guard.MAX_INPUT or sum(sizes)>MAX_TOTAL or any(p.samefile(q) for i,p in enumerate(pp) for q in pp[:i]):
        raise ValueError('Duplicate, empty or oversized asset inputs')
    return pp

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or not 2<=len(plan['guards'])<=7:
        raise ValueError('Invalid library review')
    spec,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.db')
    pp=paths(Path(root).resolve(strict=True),spec,plan['exclude'])
    if [snapshot_file(p) for p in pp]!=plan['guards'][1:]:
        raise ValueError('Reviewed library asset changed')
    return spec,dst,pp

def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.db')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),spec,plan['exclude']))
    validate(root,plan)
    return plan,dict(spec,scope='Local catalog of exact selected assets; no upload, installation, or model authorship claim.',
                     asset_sha256=[g['expected'] for g in plan['guards'][1:]])

def execute(root,plan):
    spec,dst,pp=validate(root,plan)
    receipts=[]
    with tempfile.TemporaryDirectory(prefix='.cobble-library-',dir=dst.parent) as temp:
        dbpath=Path(temp)/'library.db'
        catalog=lib.AssistantLibrary(dbpath)
        for item,expected in zip(spec['assets'],plan['guards'][1:]):
            receipt=catalog.import_asset(SCOPE,root,item['path'],name=item['name'],category=item['category'],
                                         origin=item['origin'],exclude=plan['exclude'])
            if receipt['sha256']!=expected['expected']:
                raise ValueError('Imported bytes differ from reviewed bytes')
            receipts.append(receipt)
        with closing(sqlite3.connect(dbpath)) as db,db:
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                raise ValueError('Catalog integrity check failed')
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            db.execute('PRAGMA journal_mode=DELETE')
        payload=guard.read_bound(dbpath,32*1024*1024)
    sha=guard.publish(payload,dst,lambda:validate(root,plan),max_output=32*1024*1024)
    return {'schema':SCHEMA,'status':'local_catalog_created','output':plan['output'],'sha256':sha,
            'assets':receipts,'originals_preserved':True,'published_externally':False,'avatar_selected':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked_or_failed','error_type':type(e).__name__,'reason':str(e)[:300]}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
