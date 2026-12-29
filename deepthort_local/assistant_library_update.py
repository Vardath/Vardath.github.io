"""Make a new, validated revision of an existing local assistant catalog."""
from __future__ import annotations
import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local import assistant_library as lib
from deepthort_local import assistant_library_build as build
from deepthort_local.action_guards import snapshot_file, MAX_HASH_BYTES

SCHEMA='cobble-assistant-library-update-v1'
SCOPE=build.SCOPE
MAX_CATALOG=MAX_HASH_BYTES
MAX_RECORDS=1024

def _key(item):
    return (isinstance(item,dict) and set(item)=={'id','version'} and
            isinstance(item['id'],str) and re.fullmatch('[0-9a-f]{32}',item['id']) and
            type(item['version']) is int and 1<=item['version']<=MAX_RECORDS)

def checked(spec):
    # Input catalog is a previously created .db, output is a NEW .db.
    # Each import adds an asset or revises an explicit existing id/version.
    # The optional select field identifies an existing exact avatar revision;
    # null preserves the old selection. Review output never changes the original.
    if not isinstance(spec,dict) or set(spec)!={'catalog','assets','select'}:
        raise ValueError('Expected catalog, assets and select')
    lib._label(spec['catalog'],300)
    items=spec['assets']
    if not isinstance(items,list) or not 0<=len(items)<=5 or not items and spec['select'] is None:
        raise ValueError('Specify at most five changes or one selection')
    additions=[]
    keys=set()
    for item in items:
        if not isinstance(item,dict) or set(item)!={'name','path','category','origin','previous'}:
            raise ValueError('Each update needs source, name, category, origin and previous revision or null')
        if item['previous'] is not None:
            if not _key(item['previous']) or item['previous']['id'] in keys:
                raise ValueError('Invalid or duplicate prior revision')
            keys.add(item['previous']['id'])
        additions.append({k:v for k,v in item.items() if k!='previous'})
    if additions:build.checked({'assets':additions})
    if spec['select'] is not None and not _key(spec['select']):
        raise ValueError('Select an exact existing avatar ID and revision')
    return spec

def paths(root,spec,exclude):
    prior=guard.path_for(root,spec['catalog'],exclude,{'.db'},exists=True)
    for tail in ('-wal','-shm','-journal'):
        p=Path(str(prior)+tail)
        if p.exists() or p.is_symlink():raise ValueError('Close the catalog before making an exact revision')
    if not 0<prior.stat().st_size<=MAX_CATALOG:
        raise ValueError('Source catalog exceeds the exact review size bound')
    others=build.paths(root,{'assets':[{k:v for k,v in item.items() if k!='previous'} for item in spec['assets']]},exclude) if spec['assets'] else []
    if others and prior.stat().st_size+sum(p.stat().st_size for p in others)>MAX_CATALOG-1024*1024:
        raise ValueError('Combined catalog and new assets exceed current copy bound')
    return [prior,*others]

def _schema(db):
    return tuple(db.execute("SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"))

def _verified(path):
    """Validate the app-owned catalog schema, all revisions and exact bytes.
    The input is always an exact local temporary copy, never a live database.
    """
    expected=path.with_name('empty-reference.db')
    lib.AssistantLibrary(expected)
    with closing(sqlite3.connect(expected)) as fresh,closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF')
        if _schema(db)!=_schema(fresh):
            raise ValueError('Catalog schema differs from the assistant library')
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or db.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise ValueError('Catalog integrity or references invalid')
        if any(db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]>MAX_RECORDS for table in ('asset','revision','blob')):
            raise ValueError('Catalog exceeds current revision count bound')
        assets={}
        for scope,ident,name,category in db.execute('SELECT scope,id,name,category FROM asset'):
            if scope!=SCOPE or not isinstance(ident,str) or not re.fullmatch('[0-9a-f]{32}',ident) or category not in lib.TYPES:
                raise ValueError('Invalid catalog asset identity or scope')
            lib._label(name)
            assets[ident]=[category,0]
        known={}
        for digest,content in db.execute('SELECT digest,content FROM blob'):
            if not isinstance(content,bytes) or not 0<len(content)<=guard.MAX_INPUT or lib._sha(content)!=digest:
                raise ValueError('Catalog content failed byte integrity')
            known[digest]=content
        referenced=set();avatar_frames={}
        for scope,ident,version,digest,source,origin,frames in db.execute(
                'SELECT scope,id,version,digest,source,origin,frames FROM revision ORDER BY id,version'):
            if (scope!=SCOPE or ident not in assets or version!=assets[ident][1]+1 or digest not in known or
                    origin not in lib.ORIGINS or not isinstance(source,str) or Path(source).suffix.casefold() not in lib.TYPES[assets[ident][0]]):
                raise ValueError('Catalog revision metadata invalid')
            valid_frames=0
            if assets[ident][0]=='avatar':
                if digest not in avatar_frames:avatar_frames[digest]=lib._avatar(known[digest])
                valid_frames=avatar_frames[digest]
            if type(frames) is not int or frames!=valid_frames:
                raise ValueError('Avatar frame metadata differs from decoded asset')
            assets[ident][1]=version;referenced.add(digest)
        if referenced!=set(known) or any(not v[1] for v in assets.values()):
            raise ValueError('Unreferenced content or empty asset')
        selection=None
        for scope,ident,version in db.execute('SELECT scope,id,version FROM avatar_selection'):
            if scope!=SCOPE or ident not in assets or assets[ident][0]!='avatar' or not 1<=version<=assets[ident][1]:
                raise ValueError('Catalog avatar selection invalid')
            selection={'id':ident,'version':version}
        return selection

def _copy_source(prior,expected,directory):
    path=Path(directory)/'catalog.db'
    path.write_bytes(guard.exact(prior,expected,MAX_CATALOG))
    return path

def _check_operations(catalog,spec):
    current={x['id']:x for x in catalog.list_assets(SCOPE)}
    for item in spec['assets']:
        prior=item['previous']
        if prior is not None:
            old=current.get(prior['id'])
            if not old or old['version']!=prior['version'] or old['name']!=lib._label(item['name']) or old['category']!=item['category']:
                raise ValueError('Revised asset identity or revision is stale')
    desired=spec['select']
    if desired is not None:
        old=current.get(desired['id'])
        if not old or old['category']!='avatar' or desired['version']>old['version']:
            raise ValueError('Select an existing avatar revision')
        catalog.read_asset(SCOPE,desired['id'],desired['version'])

def metadata(root,relative,exclude,request):
    """Read only the explicitly named catalog; give the model bounded metadata, not asset content."""
    pp=paths(root,{'catalog':relative,'assets':[]},exclude)
    pinned=snapshot_file(pp[0])
    with tempfile.TemporaryDirectory(prefix='cobble-catalog-metadata-') as temp:
        copy=_copy_source(pp[0],pinned,temp)
        selection=_verified(copy)
        rows=lib.AssistantLibrary(copy).list_assets(SCOPE)
    query=request.casefold()
    rows.sort(key=lambda row:(not (row['name'].casefold() in query or row['id'] in query),row['name']))
    selected=[];size=0
    for r in rows:
        item={k:r[k] for k in ('id','name','category','version','origin','frames')}
        size+=len(json.dumps(item,ensure_ascii=True))
        if size>1700:break
        selected.append(item)
    return {'catalog':relative,'assets':selected,'asset_count':len(rows),'selected_avatar':selection,
            'remaining_not_shown':len(rows)-len(selected)}

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or not 2<=len(plan['guards'])<=7:
        raise ValueError('Invalid catalog revision review')
    spec,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.db')
    pp=paths(Path(root).resolve(strict=True),spec,plan['exclude'])
    if [snapshot_file(p) for p in pp]!=plan['guards'][1:]:
        raise ValueError('Reviewed catalog or asset changed')
    return spec,dst,pp

def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.db')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),spec,plan['exclude']))
    _,_,pp=validate(root,plan)
    with tempfile.TemporaryDirectory(prefix='cobble-catalog-review-') as temp:
        copy=_copy_source(pp[0],plan['guards'][1],temp)
        selection=_verified(copy)
        cat=lib.AssistantLibrary(copy)
        _check_operations(cat,spec)
        visible=cat.list_assets(SCOPE)
    return plan,dict(spec,scope='New catalog copy preserves previous catalog and revisions; explicit selection only.',
                     observed_assets=visible,previous_avatar=selection)

def execute(root,plan):
    spec,dst,pp=validate(root,plan)
    receipts=[]
    with tempfile.TemporaryDirectory(prefix='.cobble-library-update-',dir=dst.parent) as temp:
        copy=_copy_source(pp[0],plan['guards'][1],temp)
        selection=_verified(copy)
        catalog=lib.AssistantLibrary(copy)
        _check_operations(catalog,spec)
        for item,expected in zip(spec['assets'],plan['guards'][2:]):
            prior=item['previous']
            receipt=catalog.import_asset(SCOPE,root,item['path'],name=item['name'],category=item['category'],
                origin=item['origin'],asset_id=prior['id'] if prior else None,expected_version=prior['version'] if prior else None,exclude=plan['exclude'])
            if receipt['sha256']!=expected['expected']:raise ValueError('New content differs from reviewed bytes')
            receipts.append(receipt)
        if spec['select'] is not None:
            catalog.select_avatar(SCOPE,**{'asset_id':spec['select']['id'],'version':spec['select']['version']})
            selection=spec['select']
        if catalog.selected_avatar(SCOPE)!=selection:raise ValueError('Selection did not persist exactly')
        with closing(sqlite3.connect(copy)) as db:
            db.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            db.execute('PRAGMA journal_mode=DELETE')
        if _verified(copy)!=selection:raise ValueError('Revised catalog integrity differs')
        payload=guard.read_bound(copy,MAX_CATALOG)
    sha=guard.publish(payload,dst,lambda:validate(root,plan),max_output=MAX_CATALOG)
    return {'schema':SCHEMA,'status':'local_catalog_revised','output':plan['output'],'sha256':sha,
        'assets':receipts,'selected_avatar':selection,'previous_catalog_preserved':True,'published_externally':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked_or_failed','error_type':type(e).__name__,'reason':str(e)[:300]}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
