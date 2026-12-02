"""Disposable Windows CI: compare pinned pyAgrum wheel and installed RECORD.

Read metadata only; never extract archives, follow RECORD paths, import pyagrum,
or modify production receipts. Evidence is diagnostic, not an integrity pass.
"""
import csv
import hashlib
import io
import json
import os
import re
import sys
import zipfile
from collections import Counter
from pathlib import Path
from importlib import metadata

ROOT=Path(__file__).resolve().parent

def pin(requirements):
    rows=[line for line in requirements.splitlines() if line.startswith('pyagrum==')]
    if len(rows)!=1:raise ValueError('Expected one pyagrum pin')
    match=re.fullmatch(r'pyagrum==([0-9]+\.[0-9]+\.[0-9]+) --hash=sha256:([0-9a-f]{64})',rows[0])
    if not match:raise ValueError('Unexpected pyagrum pin format')
    return match.groups()

def rows(raw):
    result=[]
    for number,row in enumerate(csv.reader(io.StringIO(raw,newline=''),strict=True),1):
        if len(row)!=3:
            result.append((number,'','malformed',False,False))
            continue
        name,digest,size=row
        normal=name.replace('\\','/')
        parts=normal.split('/')
        if not name or '\x00' in name:kind='invalid'
        elif normal.startswith('/') or ':' in normal:kind='absolute_or_drive'
        elif '..' in parts:kind='parent_relative'
        elif '\\' in name:kind='backslash_relative'
        else:kind='relative'
        result.append((number,normal,kind,bool(digest),bool(size)))
    return result

def summarize(raw):
    data=rows(raw)
    counts=Counter(kind for _,_,kind,_,_ in data)
    anomalies=[]
    for number,name,kind,hashed,sized in data:
        pyc=name.endswith('.pyc') and '__pycache__' in name.split('/')
        self_row=name.endswith('.dist-info/RECORD')
        if kind!='relative' or (not hashed and not pyc and not self_row):
            # Never expose original absolute/parent paths, even in disposable CI.
            anomalies.append({'row':number,'path_kind':kind,'hashed':hashed,'size_present':sized,
                              'relative_name':name if kind in ('relative','backslash_relative') else None})
    return {'rows':len(data),'path_kinds':dict(counts),'hashed_rows':sum(r[3] for r in data),
            'unhashed_rows':sum(not r[3] for r in data),'anomalies':anomalies[:40]}

def compare(wheel,expected_hash,installed_record):
    wheel=Path(wheel)
    if wheel.stat().st_size>64*1024**2:raise ValueError('Unexpected wheel size')
    if hashlib.sha256(wheel.read_bytes()).hexdigest()!=expected_hash:raise ValueError('Wheel hash mismatch')
    with zipfile.ZipFile(wheel) as archive:
        records=[n for n in archive.namelist() if n.endswith('.dist-info/RECORD') and n.count('/')==1]
        if len(records)!=1:raise ValueError('Expected exactly one wheel RECORD')
        entry=archive.getinfo(records[0])
        if entry.file_size>2*1024**2:raise ValueError('Unexpected wheel RECORD size')
        original=archive.read(entry).decode('utf-8')
    source=rows(original);installed=rows(installed_record)
    # Compare only safe relative identities; never resolve or open their paths.
    def relative(data):
        return {name:hashed for _,name,kind,hashed,_ in data if kind in ('relative','backslash_relative')}
    a,b=relative(source),relative(installed)
    common=a.keys()&b.keys()
    return {'wheel_sha256_matches_pin':True,'wheel':summarize(original),'installed':summarize(installed_record),
            'common_relative_paths':len(common),'wheel_hashed_installed_unhashed':sum(a[k] and not b[k] for k in common),
            'wheel_only_relative_paths':len(a.keys()-b.keys()),'installed_only_relative_paths':len(b.keys()-a.keys()),
            'production_receipts_written':False,'integrity_override':False}

def main():
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':raise RuntimeError('Disposable Windows CI required')
    if len(sys.argv)!=2:raise ValueError('Expected downloaded wheel directory')
    version,digest=pin((ROOT/'requirements-intelligence.txt').read_text('utf-8'))
    wheels=list(Path(sys.argv[1]).glob('pyagrum-'+version+'-*-win_amd64.whl'))
    if len(wheels)!=1:raise ValueError('Expected one pinned Windows wheel')
    dist=metadata.distribution('pyagrum')
    if dist.version!=version:raise ValueError('Installed version differs from pin')
    record=dist.read_text('RECORD')
    if not isinstance(record,str) or not record:raise ValueError('Installed RECORD unavailable')
    print('PYAGRUM_RECORD_COMPARISON '+json.dumps(compare(wheels[0],digest,record),sort_keys=True),flush=True)

if __name__=='__main__':main()
