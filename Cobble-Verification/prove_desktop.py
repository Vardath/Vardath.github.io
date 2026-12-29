"""Run a Windows application that Cobble built and exercise its actual form controls."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-windows-form-') as folder:
    root=Path(folder)
    spec={'name':'quote','inputs':[{'name':'hours','min':1,'max':20},
            {'name':'price','min':1,'max':50}],
          'formula':'hours * price + 13','examples':[{'args':[3,5],'expected':28},
                   {'args':[6,11],'expected':79}]}
    (root/'quote.json').write_text(json.dumps(spec),encoding='utf-8')
    dbfile=root/'state.sqlite'
    request='Build a Windows desktop calculator from quote.json.'
    cli=subprocess.run([sys.executable,archive,'--state',dbfile,'--workspace',root,
                        '--compiler',compiler,'--ask',request],
                       capture_output=True,encoding='utf-8',check=True,timeout=215)
    print(cli.stdout)
    with closing(sqlite3.connect(dbfile)) as db:
        job=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    print(json.dumps(job))
    assert job[:3]==(request,'complete',4),job
    ui=root/'quote'/'quote.exe'
    for args,wanted in [(['4','8'],'45'),(['xyz','1'],'Invalid input')]:
        action=subprocess.check_output([ui,'--gui-smoke',*args],timeout=10,text=True).strip()
        assert action==wanted,(action,wanted)
    inline=('Build a Windows desktop calculator called DirectQuote. '
            'Inputs: hours from 1 to 20, price from 1 to 50. '
            'Formula: hours * price + 13. For example (3, 5) gives 28.')
    second=subprocess.run([sys.executable,archive,'--state',dbfile,'--workspace',root,
                           '--compiler',compiler,'--ask',inline],
                          capture_output=True,encoding='utf-8',check=True,timeout=215)
    assert 'Job #2' in json.loads(second.stdout)['response'],second.stdout
    with closing(sqlite3.connect(dbfile)) as db:
        inline_job=db.execute('SELECT original,state,saved,detail FROM work WHERE id=2').fetchone()
    print(json.dumps(inline_job))
    assert inline_job[:3]==(inline,'complete',4),inline_job
    created=root/'directquote'/'directquote.exe'
    assert not (root/'directquote.json').exists()
    assert subprocess.check_output([created,'--gui-smoke','2','7'],text=True,timeout=10).strip()=='27'
    proof={'native_gui_opened':True,'entered_inputs_and_clicked_calculate':True,
           'chat_instruction_without_json_built_second_real_desktop_app':True,
           'valid_and_invalid_inputs_observed':True,'gui_executable_sha256':sha256(ui.read_bytes()).hexdigest(),
           'scope':'native Windows calculator form from typed specification'}
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
