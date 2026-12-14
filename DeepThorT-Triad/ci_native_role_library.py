"""Hosted Windows probe for real original-model consumption of a local library.

Use the installed checkout only. No production job queue, account, network
provider credentials or private brief. Downloads use original pinned provisioning.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
# Original installed scripts need their fixed source directory under -I.
sys.path.insert(0,str(ROOT))

QUESTION='Two equations describe a bill: 3x - y = 7, and 2x + 5y = 8. What are x and y as exact fractions?'
MATRIX=[[3,-1],[2,5]]
RIGHT=[7,8]
EXACT=['43/17','10/17']


def verify_receipt(path):
    data=json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(data,dict) or not isinstance(data.get('source_commit'),str)
            or len(data['source_commit'])!=40 or len(data.get('setup_sha256',''))!=64):
        raise ValueError('Build receipt does not identify the exact hosted installation')
    return data


def native_inference(build,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.client import LocalModelClient
    from deepthort_local.intelligence_plugins import installed
    from deepthort_local.intelligence_runtime import invoke as original_invoke
    from deepthort_local.role_library import MARKER
    from deepthort_local.triad_profiles import RECEPTIONIST_PROFILE,MODEL_ID,smoke_verified
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not installed(ROOT) or not smoke_verified('receptionist',ROOT):
        raise RuntimeError('Original libraries and pinned native receptionist were not provisioned')
    calls=[]
    packets=[]
    attempted_modes=[]
    tools=[]
    engine=Engine('receptionist')
    def trace(mode,data,**kwargs):
        attempted_modes.append(mode)
        value=original_invoke(mode,data,**kwargs)
        tools.append((mode,data,value))
        return value
    def transport(request,timeout):
        body=json.loads(request.data)
        if body['triad_role']!='receptionist' or body['model']!=MODEL_ID:
            raise ValueError('Wrong original role or model')
        packets.append(body['messages'])
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append(answer)
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'receptionist',
            'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode('utf-8'))
    with TemporaryDirectory(prefix='cobble-native-library-role-') as temp:
        client=LocalModelClient(Path(temp)/'original-role.sqlite3')
        # Only the mockable transport boundary is replaced. Both native model
        # generations and actual original capped library dispatch run in full.
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)), \
             patch('deepthort_local.intelligence_runtime.invoke',side_effect=trace):
            answer=client.chat_as('receptionist','plain-owner-equations',QUESTION,
                                  max_tokens=280,library_request=QUESTION)
    # Only this disposable, hard-coded synthetic question is ever used here.
    # Print the final reply (not private reasoning) and classify whether the
    # host offered a tool, the model requested one, and dispatch succeeded.
    print('Synthetic model tool trace:',json.dumps({
        'offered':any('Available evidence tools' in item['content'] for packet in packets for item in packet),
        'replies':[value[:600] for value in calls],
        'attempted_operations':attempted_modes,
        'completed_operations':[mode for mode,_,_ in tools],
    }),flush=True)
    if len(calls)!=2 or not calls[0].lstrip().startswith(MARKER) or len(tools)!=1:
        raise ValueError('Native front model did not independently choose and consume one local tool')
    mode,inputs,result=tools[0]
    coefficients=inputs.get('coefficients',())
    constants=inputs.get('constants',())
    equations=sorted((tuple(row),value) for row,value in zip(coefficients,constants))
    expected=sorted((tuple(row),value) for row,value in zip(MATRIX,RIGHT))
    if (mode!='--mathematical' or len(coefficients)!=2 or len(constants)!=2 or equations!=expected or
            result.get('values')!=EXACT or result.get('verified_by_substitution') is not True):
        raise ValueError('The model-selected tool did not check the owner’s actual equations')
    if any(value not in answer.replace(' ','') for value in EXACT):
        raise ValueError('The native model did not use the checked result in its answer')
    receipt=verify_receipt(build)
    value={'platform':'win32','source_commit':receipt['source_commit'],
           'setup_sha256':receipt['setup_sha256'],'receptionist_revision':RECEPTIONIST_PROFILE[2],
           'live_model_inference':True,'original_library_smoke_verified':True,
           'model_selected_tool_without_manual_tool_name':True,'original_math_substitution_verified':True,
           'native_role_used_tool_values_in_answer':True,'native_full_team_verified':False,
           'whole_release_verified':False,'engine_source_sha256':sha256((ROOT/'triad_openvino_worker.py').read_bytes()).hexdigest()}
    output.write_text(json.dumps(value,indent=2),encoding='utf-8')
    print(json.dumps(value))


def provision_and_verify(build,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import runtime_path
    from contextlib import redirect_stderr,redirect_stdout
    import traceback
    # The production supervisor starts this child without a console and does
    # not inherit standard handles. Save each phase before starting it so an
    # early failure or a killed worker can still be diagnosed from the parent.
    path=output.with_name('Native-receptionist-library-diagnostics.log')
    with path.open('x',encoding='utf-8',buffering=1) as log, redirect_stderr(log), redirect_stdout(log):
        try:
            print('Verifying inherited CPU and memory cap',flush=True)
            verify_root_cap(include_cpu=True)
            def run(phase,argv):
                print('START '+phase,flush=True)
                status=subprocess.run(argv,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT).returncode
                print(f'END {phase}: {status} (0x{status&0xffffffff:08x})',flush=True)
                if status:
                    raise RuntimeError(f'{phase} failed with process status {status}')
            for phase,arguments in (('runtime and original libraries',['--runtime-only']),
                                    ('pinned receptionist',['--role','receptionist'])):
                run(phase,[sys.executable,'-E',str(ROOT/'download_model.py'),*arguments])
            run('live original library choice and answer',
                [str(runtime_path(ROOT)),'-I',__file__,'--phase','infer',str(build),str(output)])
        except BaseException:
            traceback.print_exc(file=log)
            raise


def main():
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
    p=argparse.ArgumentParser()
    p.add_argument('--phase',choices=('launch','provision','infer'),default='launch')
    p.add_argument('build',type=Path)
    p.add_argument('proof',type=Path)
    args=p.parse_args()
    build=args.build.resolve(strict=True)
    proof=args.proof.absolute()
    verify_receipt(build)
    if sys.platform!='win32':raise SystemExit('This test requires an installed hosted Windows checkout')
    if args.phase=='infer':native_inference(build,proof)
    elif args.phase=='provision':provision_and_verify(build,proof)
    else:
        log=proof.with_name('Native-receptionist-library-diagnostics.log')
        if log.exists():raise ValueError('Use a new hosted run directory for diagnostics')
        print('Starting capped installed native proof',flush=True)
        try:
            status=run_capped([sys.executable,'-E',__file__,'--phase','provision',str(build),str(proof)],
                              cwd=str(ROOT),percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
                              free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
                              policy_event=lambda message: print(message,flush=True))
        finally:
            if log.is_file():
                with log.open('rb') as stream:
                    stream.seek(max(0,log.stat().st_size-30000))
                    print(stream.read(30000).decode('utf-8',errors='replace'),flush=True)
            else:
                print('Capped child produced no diagnostics file.',flush=True)
        print(f'Capped proof exit status {status} (0x{status&0xffffffff:08x})',flush=True)
        raise SystemExit(status)

if __name__=='__main__':main()
