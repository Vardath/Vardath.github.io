"""Exercise direct and inferred builds of trusted plain C/C++ source through the packaged app."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,compiler,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
windows=sys.platform=='win32'
suffix='.exe' if windows else ''

with TemporaryDirectory(prefix='cobble-native-source-') as raw:
    root=Path(raw).resolve()
    c=root/'C project'; cpp=root/'Cplusplus project'
    c.mkdir(); cpp.mkdir()
    (c/'include').mkdir()
    (c/'include'/'calc.h').write_text('int score(int value);\n',encoding='ascii')
    (c/'main.c').write_text('#include <stdio.h>\n#include "calc.h"\n'
                           'int main(void) { printf("%d\\n", score(6)); return 0; }\n',encoding='ascii')
    (c/'score.c').write_text('#include "calc.h"\nint score(int value) { return 7 * value; }\n',encoding='ascii')
    (c/'Makefile').write_text('all:\n\t@echo never execute project build scripts\n',encoding='ascii')
    (cpp/'main.cpp').write_text('extern "C" int printf(const char *, ...);\n'
                               'template<int N> constexpr int square() { return N*N; }\n'
                               'int main() { return printf("%d\\n", square<9>())<0; }\n',encoding='ascii')
    state=root/'test-state.sqlite'
    def ask(scope,question):
        result=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',scope,
                               '--compiler',compiler,'--ask',question],capture_output=True,encoding='utf-8',
                               timeout=350)
        assert result.returncode==0,(result.stdout,result.stderr)
        return json.loads(result.stdout)['response']
    def package(source,question,name,expected):
        original={p.relative_to(source).as_posix():p.read_bytes() for p in source.rglob('*') if p.is_file()}
        response=ask(source,question)
        assert 'without fetching dependencies or launching the output' in response,response
        out=source/(name+suffix)
        digest=sha256(out.read_bytes()).hexdigest()
        assert subprocess.check_output([out],text=True,timeout=10).strip()==expected
        assert all((source/path).read_bytes()==current for path,current in original.items())
        assert not tuple(source.glob('.cobble-native-source-*'))
        return digest
    c_request=('Build this project as native_c.exe.' if windows else 'Build this C project as native_c.')
    cpp_request=f'Can you build this C++ project as native_cpp{suffix}?'
    first=package(c,c_request,'native_c','42')
    second=package(cpp,cpp_request,'native_cpp','81')
    protected=b'do not overwrite this executable'
    (c/('protected'+suffix)).write_bytes(protected)
    assert 'did not overwrite' in ask(c,f'Build this C project as protected{suffix}.')
    assert (c/('protected'+suffix)).read_bytes()==protected
    (c/'score.c').write_text('this is not valid C',encoding='ascii')
    assert 'Job #' in ask(c,f'Build this C project as broken{suffix}.')
    assert not (c/('broken'+suffix)).exists()
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT original,state,saved,detail FROM work ORDER BY id').fetchall()
    assert [row[:3] for row in rows]==[(c_request,'waiting_verification',1),(cpp_request,'waiting_verification',1),
                                       (f'Build this C project as broken{suffix}.','failed',0)],rows
    assert all('program logic was not run or certified' in row[3] for row in rows[:2])
    assert 'Native compilation failed' in rows[2][3],rows
    data={'platform':sys.platform,'c_multiple_translation_units_reopened':True,
          'cpp_executable_reopened':True,'original_requests_preserved':True,
          'app_never_claimed_to_run_owner_code':True,'broken_source_did_not_publish':True,
          'existing_output_not_overwritten':True,'windows_native_exe_verified':windows,
          'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),'c_sha256':first,'cpp_sha256':second}
    receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print(json.dumps(data))
