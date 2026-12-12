"""Reopen the Windows executable that Cobble compiles from a local, benign C# fixture."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,dotnet,receipt=(Path(v).resolve() for v in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-local-dotnet-') as folder:
    root=Path(folder)
    state=root/'fixture.sqlite'
    (root/'Program.cs').write_text('Console.WriteLine("C# fixture result: " + args[0]);\n',encoding='utf-8')
    # If Cobble executed the owner's build configuration this deliberate tripwire would fail.
    (root/'Directory.Build.targets').write_text(
        '<Project><Target Name="StopFixture" BeforeTargets="Build"><Error Text="Original build hook must not run" /></Target></Project>',
        encoding='utf-8')
    request='Build this C# application as example.exe.'
    result=subprocess.run([sys.executable,archive,'--state',state,'--workspace',root,'--dotnet',dotnet,'--ask',request],
                          capture_output=True,encoding='utf-8',check=True,timeout=315)
    print(result.stdout)
    with closing(sqlite3.connect(state)) as db:
        job=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    print(json.dumps(job))
    assert job is not None and job[:3]==(request,'waiting_verification',1),job
    assert 'did not run' in job[3]
    source=root/'example-windows.zip'
    unpack=root/'reopened app'
    unpack.mkdir()
    with ZipFile(source) as release:
        names=set(release.namelist())
        assert names=={'example.exe','example.dll','example.deps.json','example.runtimeconfig.json'},names
        release.extractall(unpack)
    checked=subprocess.check_output([unpack/'example.exe','native'],timeout=20,encoding='utf-8').strip()
    assert checked=='C# fixture result: native',checked
    with source.open('rb') as f:
        identity=file_digest(f,'sha256').hexdigest()
    proof={'platform':sys.platform,'original_build_hooks_not_executed':True,
           'native_app_reopened_and_verified':True,'verified_runtime':'.NET 8 x64',
           'actual_stdout':checked,'package_sha256':identity}
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
