"""Filter local repair proposals and independently qualify a separate Cobble copy."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from contextlib import closing

from .theme_repair import COLORS, RGB, TARGET, contrast


def proposals(engine,before,bg):
    if engine is None:
        return (), 'Local technical model was not configured.'
    question=(f'Current application color {before} is the dark lattice foreground on {bg}. '
              'Suggest up to five distinct blue-gray replacement foreground colors that are visibly legible on the '
              'dark background. Return a JSON array of six-digit hex colors, e.g. ["#cfd4e0"], and nothing else. '
              'This is a color choice only. Do not propose source or instructions.')
    try:
        reply=engine.answer((),question,system='Propose color data only. No code and no tool requests.',max_tokens=160)
        quoted=re.fullmatch(r'\s*```(?:json)?\s*(.*?)\s*```\s*',reply,re.S)
        value=json.loads(quoted[1] if quoted else reply)
        if type(value) is not list or not 1<=len(value)<=5:
            raise ValueError('Malformed color proposal')
        return value,''
    except (RuntimeError,ValueError,TypeError,OSError,RecursionError,ImportError):
        return (), 'The model produced no usable color list.'


def choose(engine,before,bg):
    proposed,issue=proposals(engine,before,bg)
    rejected=[]
    clean=[]
    for value in proposed:
        if type(value) is not str or not RGB.fullmatch(value):
            rejected.append({'reason':'Not a six-digit color'})
            continue
        code=value.lower()
        ratio=contrast(code,bg)
        if code==before.lower():
            rejected.append({'color':code,'reason':'Unchanged from baseline'})
        elif ratio<TARGET:
            rejected.append({'color':code,'reason':'Below independent contrast target','ratio':round(ratio,3)})
        elif code not in clean:
            clean.append(code)
    selected=clean[0] if clean else next((color for color in COLORS if contrast(color,bg)>=TARGET),None)
    return selected,dict(inspection='Measured known lattice contrast on the running package',
                         selected_origin='local_model' if clean else 'checked_local_default',
                         rejected_proposals=rejected,model_note=issue)


def qualify(launcher,stage):
    """Only call this after exact source-scope checks have validated the repair."""
    environment={k:v for k,v in os.environ.items()
                 if k.upper() in {'SYSTEMROOT','SYSTEMDRIVE','WINDIR','PATH','TEMP','TMP','LANG','LC_ALL'}}
    workspace=stage/'isolated-job'
    workspace.mkdir()
    state=stage/'qualification.sqlite'
    (workspace/'sample.csv').write_text('item,total\nLantern,27\n',encoding='utf-8')
    base=[sys.executable,'-I',str(launcher),'--state',str(state),'--workspace',str(workspace)]
    def call(*arguments,timeout=90):
        proc=subprocess.run([*base,*arguments],cwd=stage,env=environment,
                            capture_output=True,encoding='utf-8',timeout=timeout)
        if proc.returncode:
            raise ValueError(f'Candidate did not pass a clean process check (exit {proc.returncode})')
        return json.loads(proc.stdout)
    initial=call('--ask','Progress?')
    if 'no recorded work' not in initial.get('response','').casefold():
        raise ValueError('Candidate failed the separate fresh-state check')
    reply=call('--ask','Build a local web report from sample.csv.')
    if 'Job #1' not in reply.get('response',''):
        raise ValueError('Candidate did not produce a tracked local job')
    output=workspace/'sample-report.html'
    if not output.is_file() or b'<td>27</td>' not in output.read_bytes():
        raise ValueError('Candidate report did not reopen with the expected source data')
    check=call('--ask','What is the status of job #1?')
    if 'is complete' not in check.get('response',''):
        raise ValueError('Candidate did not report its saved artifact after restart')
    with closing(sqlite3.connect(state)) as db:
        if db.execute('SELECT COUNT(*) FROM work').fetchone()!=(1,):
            raise ValueError('Candidate created unexpected work during qualification')
    window=False
    if sys.platform=='win32':
        # Use a separate state file; the window check must not inherit the
        # previous report or be mistaken for the ordinary chat check.
        result=subprocess.run([sys.executable,'-I',str(launcher),'--state',str(stage/'window.sqlite'),
                               '--gui-smoke'],cwd=stage,env=environment,capture_output=True,encoding='utf-8',timeout=100)
        if result.returncode or not json.loads(result.stdout).get('gui_verified'):
            raise ValueError('Candidate did not pass the native Windows window check')
        window=True
    return dict(independent_checks=['fresh process starts','real scoped report saved and reopened',
                                    'job status survives process restart without queuing'],
                native_window_tested=window, verification_platform=sys.platform,
                verified_launcher_sha256=sha256(launcher.read_bytes()).hexdigest())
