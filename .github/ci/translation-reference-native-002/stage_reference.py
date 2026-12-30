'''Install and verify selected pinned public language data in a disposable exact installation.'''
import json,os,sys,sqlite3,shutil
from contextlib import closing
from pathlib import Path
def main():
    install, output=map(Path,sys.argv[1:3])
    codes=set(sys.argv[3:])
    install=install.resolve(strict=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or not install.is_relative_to(temp) or not output.resolve().is_relative_to(temp) or output.exists():raise ValueError('Disposable Windows CI only')
    if not codes or not codes<= {'af','is','my','sw','th','en'}:raise ValueError('Unexpected language selection')
    sys.path.insert(0,str(install))
    from deepthort_local import translation_reference_db as d,translation_reference_grammar as g,translation_reference_syntax as syntax,translation_reference_parallel as parallel, translation_reference_tatoeba as tatoeba, translation_reference_editions as editions, translation_reference_full as full, translation_reference_redirects as redirects, translation_reference_cldf as cldf
    selected={k:v for k,v in d.packs().items() if v['code'] in codes}
    if {v['code'] for v in selected.values()}!=codes:raise ValueError('Missing reference data')
    records=[]
    for k,v in selected.items():
        d.acquire(k)
        d.ensure_index(k)
        n=d.verify_index(k)
        with closing(sqlite3.connect((d.ROOT/(k+'.sqlite')).resolve().as_uri()+'?mode=ro&immutable=1', uri=True)) as db:
            reverse_count=db.execute('SELECT COUNT(*) FROM reverse_gloss').fetchone()[0]
        records.append({'id':k,'code':v['code'],'entries':n,'kind':v['kind'],'reverse_glosses':reverse_count,'source_pin':v.get('sha256',v.get('git_blob')),'license':v['license'],'revision':v['revision']})
    syntax_records=[]
    parallel_records=[]
    corpus_pairs={'af':'af-en','is':'en-is','my':'en-my','sw':'en-swh'}
    for code in sorted(codes):
        for ident in syntax._ids(code):
            syntax.acquire(ident, reserve_bytes=15*1024**3)
            syntax.build(ident, reserve_bytes=15*1024**3)
            syntax_records.append(syntax.verify(ident))
        pair=corpus_pairs.get(code)
        if pair in parallel.SOURCES:
            parallel.acquire(pair)
            parallel.build(pair)
            parallel_records.append(parallel.verify(pair))
    # Full datasets, explicitly not test-vector samples. Reserve space for models.
    print('Disk before full references:',shutil.disk_usage(install),flush=True)
    complete={}
    # Verify CLDF download/export identity before spending time on huge corpora.
    complete['cldf']={}
    for name in cldf.sources():
        print('CLDF source',name,flush=True)
        cldf.acquire(name,reserve_bytes=15*1024**3)
        complete['cldf'][name]=cldf.build(name,reserve_bytes=15*1024**3,progress=lambda k,n: print('CLDF',k,n,flush=True) if n%250000==0 else None)
    for name in tatoeba.ORDER:
        tatoeba.acquire(name,reserve_bytes=15*1024**3)
    complete['tatoeba']=tatoeba.build(reserve_bytes=15*1024**3,progress=lambda name,n: print('Tatoeba',name,n,flush=True) if n%250000==0 else None)
    # New source types appear only in exact builds that contain their modules.
    from deepthort_local import translation_reference_freedict as freedict, translation_reference_cldr as cldr
    from deepthort_local import translation_reference_apertium as apertium
    complete['freedict']={}
    requested={freedict._code(x) for x in codes}|{'eng'}
    for name,spec in freedict.sources().items():
        if set(name.split('-'))<=requested:
            freedict.acquire(name,d.ROOT,15*1024**3)
            complete['freedict'][name]=freedict.build(name,d.ROOT,15*1024**3)
    complete['cldr']=cldr.install(reserve_bytes=15*1024**3)
    complete['apertium']={}
    for name,spec in apertium.sources().items():
        if any(set(pair)<=requested for pair in spec['pairs']) or name.removeprefix('apertium-') in requested:
            apertium.acquire(name,reserve_bytes=15*1024**3)
            complete['apertium'][name]=apertium.build(name,reserve_bytes=15*1024**3)
    from deepthort_local import translation_reference_giella as giella, translation_reference_thesaurus as thesaurus, translation_reference_conceptnet as cn
    complete['giellalt']={}
    for name,spec in giella.sources().items():
        pair=name.split('-')[1:3]
        if len(pair)==2 and set(pair)<=requested:
            giella.acquire(name,reserve_bytes=15*1024**3)
            complete['giellalt'][name]=giella.build(name,reserve_bytes=15*1024**3)
    print('Open Multilingual WordNet',flush=True)
    complete['wordnet']=thesaurus.build(thesaurus.acquire())
    print('ConceptNet complete linguistic index',flush=True)
    if shutil.disk_usage(install).free < 20*1024**3:raise ValueError('Insufficient hosted storage for ConceptNet and model reserve')
    complete['conceptnet']=cn.build(cn.acquire(),reserve_bytes=15*1024**3,progress=lambda n:print('ConceptNet assertions',n,flush=True))
    complete['editions']={}
    for code in sorted(codes & set(editions.sources())):
        meta=editions.sources()[code]
        target=editions._dir(d.ROOT,code)
        source=full.acquire(target,metadata=meta)
        count=full.build(source,target,metadata=meta,reserve_bytes=15*1024**3)
        full.verify(target,metadata=meta)
        redirects.build(target,metadata=meta,reserve_bytes=15*1024**3)
        if count!=meta['records']:raise ValueError('Full edition record count mismatch')
        complete['editions'][code]=count
    # An English archive is substantially larger than the smaller editions.
    # On constrained hosted runners, explicitly report whether the full archive fit.
    complete['english_full']='not staged; runner storage reserve'
    if shutil.disk_usage(install).free > 35*1024**3:
        src=full.acquire()
        count=full.build(src,reserve_bytes=15*1024**3)
        full.verify()
        redirects.build(reserve_bytes=15*1024**3)
        complete['english_full']=count
    print('Disk after full references:',shutil.disk_usage(install),flush=True)
    grammar=g.build(g.acquire())
    with output.open('x',encoding='utf8') as f:json.dump({'packs':records,'complete_sources':complete,'grammar':grammar,'syntax':syntax_records,'parallel':parallel_records,'lexical_entries':sum(r['entries'] for r in records if r['kind']!='unimorph'),'morphology_entries':sum(r['entries'] for r in records if r['kind']=='unimorph'),'reverse_glosses':sum(r['reverse_glosses'] for r in records)},f,indent=2)
    print('Verified language reference records:',sum(r['entries'] for r in records),flush=True)
if __name__=='__main__':main()
