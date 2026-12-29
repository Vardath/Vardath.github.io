'''Install and verify selected pinned public language data in a disposable exact installation.'''
import json,os,sys,sqlite3
from contextlib import closing
from pathlib import Path
def main():
    install, output=map(Path,sys.argv[1:3])
    codes=set(sys.argv[3:])
    install=install.resolve(strict=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or not install.is_relative_to(temp) or not output.resolve().is_relative_to(temp) or output.exists():raise ValueError('Disposable Windows CI only')
    if not codes or not codes<= {'af','is','my','sw'}:raise ValueError('Unexpected language selection')
    sys.path.insert(0,str(install))
    from deepthort_local import translation_reference_db as d,translation_reference_grammar as g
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
    grammar=g.build(g.acquire())
    with output.open('x',encoding='utf8') as f:json.dump({'packs':records,'grammar':grammar,'lexical_entries':sum(r['entries'] for r in records if r['kind']!='unimorph'),'morphology_entries':sum(r['entries'] for r in records if r['kind']=='unimorph'),'reverse_glosses':sum(r['reverse_glosses'] for r in records)},f,indent=2)
    print('Verified language reference records:',sum(r['entries'] for r in records),flush=True)
if __name__=='__main__':main()
