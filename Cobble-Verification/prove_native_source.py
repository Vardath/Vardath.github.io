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
    (cpp/'src'/'math').mkdir(parents=True)
    (cpp/'include'/'math').mkdir(parents=True)
    (cpp/'include'/'math'/'scores.hpp').write_text('int square_score(int value);\n',encoding='ascii')
    (cpp/'src'/'math'/'scores.cpp').write_text('#include "math/scores.hpp"\n'
                                             'int square_score(int value) { return value*value; }\n',encoding='ascii')
    (cpp/'src'/'main.cpp').write_text('#include "math/scores.hpp"\n'
                                     'extern "C" int printf(const char *, ...);\n'
                                     'int main() { return printf("%d\\n", square_score(9))<0; }\n',encoding='ascii')
    (cpp/'example.cpp').write_text('a source outside src must not be included',encoding='ascii')
    (cpp/'CMakeLists.txt').write_text('message(FATAL_ERROR "Must not run a project script")\n',encoding='ascii')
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
    cpp_request=('Can you build this project as native_cpp.exe?' if windows else
                 'Can you build this C++ project as native_cpp?')
    first=package(c,c_request,'native_c','42')
    second=package(cpp,cpp_request,'native_cpp','81')
    (cpp/'main.cpp').write_text('int main() { return 0; }',encoding='ascii')
    assert 'exactly one conventional main' in ask(cpp,f'Build this C++ project as ambiguous{suffix}.')
    assert not (cpp/('ambiguous'+suffix)).exists()
    (cpp/'main.cpp').unlink()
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
    assert 'No saved native executable' in ask(cpp,'Verify native job #1 returns "42".')
    assert 'Checking the saved executable' in ask(c,'Verify native job #1 returns "41".')
    with closing(sqlite3.connect(state)) as db:
        mismatch=db.execute('SELECT state,detail FROM work WHERE id=1').fetchone()
    assert mismatch[0]=='waiting_verification' and 'did not match' in mismatch[1],mismatch
    assert 'Checking the saved executable' in ask(c,'Verify native job #1 returns "42".')
    cpp_target=cpp/('native_cpp'+suffix)
    untouched=cpp_target.read_bytes()
    cpp_target.write_bytes(untouched+b'tampered')
    assert 'Checking the saved executable' in ask(cpp,'Verify native job #2 returns "81".')
    with closing(sqlite3.connect(state)) as db:
        changed=db.execute('SELECT state,detail FROM work WHERE id=2').fetchone()
    assert changed[0]=='waiting_verification' and 'No program was run' in changed[1],changed
    cpp_target.write_bytes(untouched)
    assert 'Checking the saved executable' in ask(cpp,'Verify native job #2 returns "81".')
    with closing(sqlite3.connect(state)) as db:
        completed=db.execute('SELECT id,original,state FROM work ORDER BY id').fetchall()
    assert completed[:2]==[(1,c_request,'complete'),(2,cpp_request,'complete')],completed
    assert len(completed)==3,completed
    data={'platform':sys.platform,'c_multiple_translation_units_reopened':True,
          'cpp_executable_reopened':True,'nested_src_and_include_compiled':True,
          'ambiguous_entrypoints_refused':True,'original_requests_preserved':True,
          'app_never_claimed_to_run_owner_code':True,'broken_source_did_not_publish':True,
          'existing_output_not_overwritten':True,'actual_owner_requested_runtimes_verified':True,
          'wrong_output_and_modified_artifact_never_marked_complete':True,'windows_native_exe_verified':windows,
          'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),'c_sha256':first,'cpp_sha256':second}
    receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print(json.dumps(data))
