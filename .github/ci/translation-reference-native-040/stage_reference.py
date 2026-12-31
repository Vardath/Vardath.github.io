'''Install and verify selected pinned public language data in a disposable exact installation.'''
import json,os,sys,sqlite3,shutil,subprocess
from contextlib import closing
from pathlib import Path
def main():
    install, output=map(Path,sys.argv[1:3])
    codes=set(sys.argv[3:])
    install=install.resolve(strict=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or not install.is_relative_to(temp) or not output.resolve().is_relative_to(temp) or output.exists():raise ValueError('Disposable Windows CI only')
    if not codes or not codes<= {'sw','mg','ceb','eo','af'}:raise ValueError('Unexpected language selection')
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
    corpus_pairs={'af':['af-en'],'sw':['en-swh','en-swh@pgv'],'mg':['en-mg','en-mg@globalvoices-cmu','en-mg@pgv'],'ceb':['ceb-en','en-hil','en-war']}
    for code in sorted(codes):
        for ident in syntax._ids(code):
            syntax.acquire(ident, reserve_bytes=15*1024**3)
            syntax.build(ident, reserve_bytes=15*1024**3)
            syntax_records.append(syntax.verify(ident))
        for pair in corpus_pairs.get(code,[]):
            if pair not in parallel.SOURCES:raise ValueError('Focused corpus missing: '+pair)
            parallel.acquire(pair)
            parallel.build(pair)
            parallel_records.append(parallel.verify(pair))
    # Complete targeted corpora, not excerpts or answer fixtures. Omitting
    # unrelated global archives is deliberate for this diagnostic native run.
    from deepthort_local import translation_reference_classical as classical
    from deepthort_local import translation_reference_freedict as freedict
    from deepthort_local import translation_reference_judson_grammar as judson
    reserve=15*1024**3
    requested={freedict._code(x) for x in codes}|{'eng'}
    complete={'classical':{},'freedict':{},'global_archives':'not staged in this focused run'}
    # Verify the exact newly integrated PanLex source archives for the
    # tested language codes. The complete global acquisition was separately
    # audited; native holdouts stage only the sources needed here.
    from deepthort_local import translation_reference_panlex as panlex
    complete['panlex']={}
    for code in sorted(codes):
        archive=panlex._code(code)
        source=panlex.acquire(archive,d.ROOT,reserve)
        if not panlex.verified(archive,d.ROOT):raise ValueError('PanLex verification failed')
        complete['panlex'][code]={'archive':archive,'source_blob':panlex.sources()[archive][1],'pair_files':len(panlex._members(archive,source))}
    for name in freedict.sources():
        if set(name.split('-'))<=requested:
            freedict.acquire(name,d.ROOT,reserve)
            complete['freedict'][name]=freedict.build(name,d.ROOT,reserve)
    targeted={
        'my':{'asian-language-treebank','tufs-asian-parallel','myanmar-open-wordnet','myanmar-written-spoken','my-wiktionary-extract'},
        'sw':{'madan-swahili-1903'},
        'ceb':{'wolff-cebuano'},
        'mg':{'malagasy-pargram','abinal-malzac-1888'},
        'is':{'is-wordweb-2106','is-idioms-2209','is-pronunciation-111'},
        'th':{'asian-language-treebank','tufs-asian-parallel','th-volubilis-mundo-263'},
    }
    for name in sorted(set.union(set(),*(targeted.get(code,set()) for code in codes))):
        print('Complete targeted corpus:',name,flush=True)
        classical.acquire(name,d.ROOT,reserve)
        classical.build(name,d.ROOT,reserve)
        complete['classical'][name]=classical.verify(name,d.ROOT)
    for edition in sorted(codes & {'ga','lt'}):
        from deepthort_local import translation_reference_dbnary as dbnary
        subprocess.run([sys.executable,'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--index-url','https://pypi.org/simple','-r',str(install/'requirements-translation-thai-win312.txt')],check=True,cwd=install)
        complete['dbnary_runtime']=dbnary.verify_runtime()
        name='dbnary-'+edition+'-'+dbnary.DATE
        classical.acquire(name,d.ROOT,reserve)
        classical.build(name,d.ROOT,reserve)
        complete['classical'][name]=classical.verify(name,d.ROOT)
    if 'th' in codes:
        subprocess.run([sys.executable,'-m','pip','--isolated','install','--only-binary=:all:','--require-hashes','--no-deps','--no-input','--index-url','https://pypi.org/simple','-r',str(install/'requirements-translation-thai-win312.txt')],check=True,cwd=install)
        from deepthort_local.translation_reference_thai_runtime import verify
        complete['thai_reference_runtime']=verify()
    if 'my' in codes:
        complete['judson_bundled_sha256']=judson.SHA256
    if 'sw' in codes:
        from deepthort_local import translation_reference_okwu as okwu
        okwu.install(d.ROOT,reserve)
        complete['okwu']=okwu.verify(d.ROOT)
    if 'eo' in codes:
        from deepthort_local import translation_reference_revo as revo
        revo.acquire(d.ROOT,reserve)
        revo.build(d.ROOT,reserve)
        complete['revo']=revo.verify(d.ROOT)
        if not revo.lookup('eo','en','promesi',d.ROOT) or not revo.lookup('en','eo','promise',d.ROOT):
            raise ValueError('Complete Revo two-way lookup failed')
    print('Disk after focused complete reference sources:',shutil.disk_usage(install),flush=True)
    grammar=g.build(g.acquire())
    with output.open('x',encoding='utf8') as f:json.dump({'packs':records,'complete_sources':complete,'grammar':grammar,'syntax':syntax_records,'parallel':parallel_records,'lexical_entries':sum(r['entries'] for r in records if r['kind']!='unimorph'),'morphology_entries':sum(r['entries'] for r in records if r['kind']=='unimorph'),'reverse_glosses':sum(r['reverse_glosses'] for r in records)},f,indent=2)
    print('Verified language reference records:',sum(r['entries'] for r in records),flush=True)
if __name__=='__main__':main()
