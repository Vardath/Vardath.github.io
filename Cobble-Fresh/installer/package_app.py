"""Assemble the clean runtime into a deterministic, traceable Python archive."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
from zipfile import ZipFile,ZipInfo,ZIP_STORED

root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1])
out.parent.mkdir(parents=True,exist_ok=True)
files={'__main__.py':b'from cobble.__main__ import main\nraise SystemExit(main())\n'}
for f in sorted((root/'cobble').rglob('*.py')):
    if not f.is_file() or f.is_symlink():
        raise ValueError('Application packaging accepts only regular runtime files')
    name=f.relative_to(root).as_posix()
    source=f.read_bytes().replace(b'\r\n',b'\n')
    compile(source,name,'exec')
    files[name]=source
identities={name:sha256(contents).hexdigest() for name,contents in files.items()}
canonical=json.dumps(identities,sort_keys=True,separators=(',',':')).encode()
commit=os.environ.get('GITHUB_SHA')
if not commit or not re.fullmatch(r'[a-f0-9]{40}',commit):
    commit=None
files['cobble/build-info.json']=json.dumps(
    {'format':1,'source_commit':commit,'app_source_sha256':sha256(canonical).hexdigest(),
     'runtime_source_files':len(identities)},sort_keys=True,separators=(',',':')).encode()
with ZipFile(out,'x',compression=ZIP_STORED) as z:
    for name,source in sorted(files.items()):
        info=ZipInfo(filename=name,date_time=(1980,1,1,0,0,0))
        info.create_system=3
        info.external_attr=0o100644<<16
        z.writestr(info,source)
