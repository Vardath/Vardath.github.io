'''Install and verify selected pinned public language data in a disposable exact installation.'''
import json,os,sys
from pathlib import Path
def main():
    install, output=map(Path,sys.argv[1:3])
    codes=set(sys.argv[3:])
    install=install.resolve(strict=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or not install.is_relative_to(temp) or not output.resolve().is_relative_to(temp) or output.exists():raise ValueError('Disposable Windows CI only')
    if not codes or not codes<= {'af','is'}:raise ValueError('Unexpected language selection')
    sys.path.insert(0,str(install))
    from deepthort_local import translation_reference_db as d,translation_reference_grammar as g
    selected={k:v for k,v in d.packs().items() if v['code'] in codes}
    if {v['code'] for v in selected.values()}!=codes:raise ValueError('Missing reference data')
    records=[]
    for k,v in selected.items():
        path=d.acquire(k)
        index=d.ROOT/(k+'.sqlite')
        if not index.exists():d.build(k,path)
        n=d.verify_index(k)
        records.append({'id':k,'code':v['code'],'entries':n,'source_pin':v.get('sha256',v.get('git_blob')),'license':v['license'],'revision':v['revision']})
    grammar=g.build(g.acquire())
    with output.open('x',encoding='utf8') as f:json.dump({'packs':records,'grammar':grammar,'entries':sum(r['entries'] for r in records)},f,indent=2)
    print('Verified language reference records:',sum(r['entries'] for r in records),flush=True)
if __name__=='__main__':main()
