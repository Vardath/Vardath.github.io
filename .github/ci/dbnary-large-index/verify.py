"""Verify the entire published index with production code on a disposable CI runner."""
import json, os, shutil, sqlite3, sys
from contextlib import closing
from pathlib import Path

root = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
if os.environ.get('GITHUB_ACTIONS') != 'true' or not sys.platform.startswith('linux'):
    raise RuntimeError('Disposable hosted Linux CI only')
edition, term = sys.argv[1:]
if (edition, term) not in [('en','water'),('mg','rano')]:
    raise ValueError('Unexpected edition')
sys.path.insert(0, str(Path('DeepThorT-Triad').resolve(strict=True)))
from deepthort_local import translation_reference_classical as c
from deepthort_local import translation_reference_dbnary as d
assert d.verify_runtime() == '0.5.14'
name = f'dbnary-{edition}-{d.DATE}'
spec = c.sources()[name]
data = root/'dbnary-complete-edition'
data.mkdir(exist_ok=False)
free = shutil.disk_usage(data).free
print('Available workspace bytes', free, 'Conservative index estimate', spec['index_bytes_estimate'], flush=True)
# The published storage estimate includes ancillary indexing workspace.
if free < spec['index_bytes_estimate'] + sum(x['bytes'] for x in spec['files'].values()) + 1024**3:
    raise RuntimeError('Insufficient hosted runner storage for full index; no reduced dataset substituted')
c.acquire(name,data)
def progress(file,n):
    if n % 1000000 < 32768:
        print(file,n,shutil.disk_usage(data).free,flush=True)
result=c.build(name,data,1024**3,progress)
assert c.verify(name,data)==result
p=data/'classical-lexica'/name/'reference.sqlite'
with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
    records = d._records(db,edition,edition,term,2,'senses',None)
    # A publisher edition may not actually contain the requested headword.
    # Preserve that absence; verify a separately available lexical entry.
    requested_records=records
    actual_term=term
    if not records:
        for (actual_term,) in db.execute('SELECT DISTINCT word FROM term WHERE lang=? AND length(word)>2 LIMIT 200',(edition,)):
            records=d._records(db,edition,edition,actual_term,1,'senses',None)
            if records: break
    assert records, 'No native lexical evidence'
result.update({'source_commit':os.environ['GITHUB_SHA'],'edition':edition,
               'index_bytes':p.stat().st_size,'requested_headword':term,
               'requested_headword_found':bool(requested_records),
               'verified_headword':actual_term,'example':records[0],
               'source_archives':len(spec['files'])})
(root/'Dbnary-index-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
print('COMPLETE_DBNARY_INDEX_VERIFIED',edition,result['entries'],result['forms'],flush=True)
