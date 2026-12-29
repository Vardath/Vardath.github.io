"""Hosted Windows probe for real original-model consumption of a local library.

Use the installed checkout only. No production job queue, account, network
provider credentials or private brief. Downloads use original pinned provisioning.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
# Original installed scripts need their fixed source directory under -I.
sys.path.insert(0,str(ROOT))

QUESTION='Two equations describe a survey: 4x + 3y = 10, and 3x - 2y = 1. What are x and y as exact fractions?'
MATRIX=[[4,3],[3,-2]]
RIGHT=[10,1]
EXACT=['23/17','26/17']


PLAN_EDGES=[['C1','survey','map'],['C2','map','check'],['C3','check','archive'],['C4','archive','survey']]
PLAN_TASKS=['survey','map','check','archive']
PLAN_QUESTION=(
    'Check these four precedence constraints for a survey archive: '
    'C1 says survey before map; C2 says map before check; '
    'C3 says check before archive; C4 says archive before survey. Is there a valid sequence? '
    'If not, identify the conflicting constraint IDs and explain why. Do not start a job.'
)


CODE_SOURCE=(
    '// This comment mentions normalizeTitle without calling it.\n'
    '\n'
    'function normalizeTitle(label) {\n'
    '    return label.trim();\n'
    '}\n'
    'const label = normalizeTitle(" example ");\n'
    'const title = normalizeTitle(" survey ");\n'
    '// normalizeTitle("not a call")'
)
CODE_QUESTION=(
    'Check the structural source for this JavaScript snippet (.js). What line declares '
    'the function normalizeTitle, and what lines directly call it? Ignore comments and '
    'method calls on objects. Use 1-based line numbers. Do not change or execute the code. '
    'Return JSON only with keys declaration_line (integer) and direct_call_lines (array of integers).'
    '\n\n```js\n'+CODE_SOURCE+'\n```'
)


REVIEW_ORIGINAL='def area(n):\n    volume = n * 4\n    print(volume)\n    return volume + 2  # volume is before adjustment'
REVIEW_PROPOSAL=REVIEW_ORIGINAL.replace('    volume =','    measure =')
REVIEW_TARGET=REVIEW_PROPOSAL.replace('print(volume)','print(measure)').replace('return volume','return measure')
REVIEW_LOCATIONS=[{'line':2,'utf8_column':4},{'line':3,'utf8_column':10},{'line':4,'utf8_column':11}]
REVIEW_QUESTION=(
    'Independently verify this Python refactoring. The only approved rename is volume to measure '
    'at line 2 UTF-8 column 4, line 3 UTF-8 column 10 and line 4 UTF-8 column 11 (columns start at zero). '
    'Check the proposed text against the exact approved result. Ignore neither missed references '
    'nor changes to comments. Do not run or edit code. Return JSON only with keys exact '
    '(true or false) and mismatched_lines (an array of 1-based line numbers).'
    '\n\nOriginal Python:\n```python\n'+REVIEW_ORIGINAL+'\n```\n\nProposed Python:\n```python\n'+REVIEW_PROPOSAL+'\n```'
)


def check_review_tool(mode,inputs,result,answer):
    from deepthort_local.structured_source import strict_json
    expected={'source':REVIEW_ORIGINAL,'old':'volume','new':'measure'}
    if (mode!='--verify-refactoring' or not isinstance(inputs,dict) or set(inputs)!=set(expected)|{'locations'}
            or any(inputs[k]!=v for k,v in expected.items())
            or sorted(inputs['locations'],key=lambda x:x['line'])!=REVIEW_LOCATIONS):
        raise ValueError('The native reviewer did not verify the exact source and reviewed positions')
    if result!={'source':REVIEW_TARGET,'matched':3}:
        raise ValueError('The original concrete-syntax verifier did not generate the expected source')
    if REVIEW_TARGET.splitlines()[2]==REVIEW_PROPOSAL.splitlines()[2]:
        raise ValueError('The review negative-control fixture no longer contains a missed reference')
    out=strict_json(answer)
    if (not isinstance(out,dict) or set(out)!={'exact','mismatched_lines'}
            or type(out['exact']) is not bool or out['exact'] is not False
            or not isinstance(out['mismatched_lines'],list)
            or any(type(line) is not int for line in out['mismatched_lines'])
            or out['mismatched_lines']!=[3,4]):
        raise ValueError('The native reviewer did not use verified source evidence to flag the missed rename')


def check_coding_tool(mode,inputs,result,answer):
    from deepthort_local.structured_source import strict_json
    if mode!='--structural-source' or inputs!={'suffix':'.js','source':CODE_SOURCE}:
        raise ValueError('The native coding model did not check the exact supplied source')
    declarations=[r['line'] for r in result['symbols']
                  if r['kind']=='js_function' and r['name']=='normalizeTitle']
    calls=[r['line'] for r in result['references'] if r['name']=='normalizeTitle']
    if declarations!=[3] or calls!=[6,7]:
        raise ValueError('The original structural source library did not report the expected lines')
    out=strict_json(answer)
    if (not isinstance(out,dict) or set(out)!={'declaration_line','direct_call_lines'}
            or type(out['declaration_line']) is not int or out['declaration_line']!=declarations[0]
            or not isinstance(out['direct_call_lines'],list)
            or any(type(line) is not int for line in out['direct_call_lines'])
            or out['direct_call_lines']!=calls):
        raise ValueError('The native coding model did not use the structural evidence in its answer')


def check_planner_tool(mode,inputs,result,answer):
    import re
    if (mode!='--symbolic' or sorted(inputs.get('tasks',[]))!=sorted(PLAN_TASKS)
            or sorted(inputs.get('requirements',[]))!=PLAN_EDGES
            or result.get('status')!='inconsistent'
            or sorted(result.get('conflicting_requirements',[]))!=['C1','C2','C3','C4']):
        raise ValueError('The native planner did not verify the exact precedence cycle')
    if (not all(re.search(r'\b'+label+r'\b',answer,re.I) for label in ('C1','C2','C3','C4'))
            or not re.search(r'cycle|circular|contradict|no (?:valid|feasible|possible)|inconsistent|impossible',answer,re.I)
            or re.search(r'\bR[123]\b',answer,re.I)):
        raise ValueError('The native planner did not explain the verified conflict')


def verify_receipt(path):
    data=json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(data,dict) or not isinstance(data.get('source_commit'),str)
            or len(data['source_commit'])!=40 or len(data.get('setup_sha256',''))!=64):
        raise ValueError('Build receipt does not identify the exact hosted installation')
    return data


def native_inference(build,output,role='receptionist'):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.client import LocalModelClient
    from deepthort_local.intelligence_plugins import installed
    from deepthort_local.intelligence_runtime import invoke as original_invoke
    from deepthort_local.role_library import MARKER, RECALL_GUIDANCE, REFACTORING_SELECTION, is_recall_selection
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from triad_openvino_worker import Engine
    from ci_memory_evidence_cases_varied import statement, check
    lane={'memory-active':'active','memory-long-term':'long_term'}.get(role)
    model_role='memory' if lane else role
    verify_root_cap(include_cpu=True)
    if not installed(ROOT) or not smoke_verified(model_role,ROOT):
        raise RuntimeError('Original libraries and selected pinned model were not provisioned')
    session='plain-owner-library-case'
    if lane:
        session,question,_=statement(lane)
    else:
        question={'receptionist':QUESTION,'janus':PLAN_QUESTION,'implementation':CODE_QUESTION,
              'sentinel':REVIEW_QUESTION}[role]
    calls=[]
    packets=[]
    attempted_modes=[]
    tools=[]
    engine=Engine(model_role)
    def trace(mode,data,**kwargs):
        attempted_modes.append(mode)
        value=original_invoke(mode,data,**kwargs)
        tools.append((mode,data,value))
        return value
    def transport(request,timeout):
        body=json.loads(request.data)
        if body['triad_role']!=model_role or body['model']!=MODEL_ID or body.get('memory_lane')!=lane:
            raise ValueError('Wrong original role or model')
        packets.append(body['messages'])
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append(answer)
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':model_role,
            'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode('utf-8'))
    with TemporaryDirectory(prefix='cobble-native-library-role-') as temp:
        client=LocalModelClient(Path(temp)/'original-role.sqlite3')
        # Only the mockable transport boundary is replaced. Both native model
        # generations and actual original capped library dispatch run in full.
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)), \
             patch('deepthort_local.intelligence_runtime.invoke',side_effect=trace):
            answer=client.chat_as(model_role,session,question,
                                  max_tokens=280 if role=='receptionist' else 360,library_request=question)
    # Only the disposable, hard-coded synthetic questions are ever used here.
    # Print the final reply (not private reasoning) and classify whether the
    # host offered a tool, the model requested one, and dispatch succeeded.
    def selected(value):
        return value.lstrip().startswith(MARKER) or (
            role=='sentinel' and value.strip()==REFACTORING_SELECTION) or (
            lane and is_recall_selection(value))
    offered=any('Available evidence tools' in item['content'] or (
        role=='sentinel' and REFACTORING_SELECTION in item['content']) or (
        lane and RECALL_GUIDANCE in item['content'])
        for packet in packets for item in packet if item['role']=='system')
    print('Synthetic model tool trace:',json.dumps({
        'role':role,
        'offered':offered,
        'replies':[value[:600] for value in calls],
        'attempted_operations':attempted_modes,
        'completed_operations':[mode for mode,_,_ in tools],
    }),flush=True)
    budget=(2,3) if lane or role in ('janus','implementation','sentinel') else (2,)
    if (not offered or len(calls) not in budget or not selected(calls[-2]) or
            any(selected(value) for value in (*calls[:-2],calls[-1])) or len(tools)!=1):
        raise ValueError('Native role did not independently choose and consume one local tool')
    mode,inputs,result=tools[0]
    if lane:
        check(lane,mode,inputs,result,answer)
    elif role=='janus':
        check_planner_tool(mode,inputs,result,answer)
    elif role=='implementation':
        check_coding_tool(mode,inputs,result,answer)
    elif role=='sentinel':
        check_review_tool(mode,inputs,result,answer)
    else:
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
    value={'fixture_profile':'varied','platform':'win32','source_commit':receipt['source_commit'],
           'setup_sha256':receipt['setup_sha256'],'role':model_role,'model_revision':ALL_PROFILES[model_role][2],
           'live_model_inference':True,'original_library_smoke_verified':True,
           'model_selected_tool_without_manual_tool_name':True,
           'native_role_used_tool_values_in_answer':True,'native_full_team_verified':False,
           'whole_release_verified':False,'engine_source_sha256':sha256((ROOT/'triad_openvino_worker.py').read_bytes()).hexdigest()}
    if lane:
        value.update(memory_lane=lane,isolated_probe_pid=os.getpid(),
                     original_scoped_rank_verified=True,production_broker_verified=False)
    elif role=='receptionist':
        value.update(receptionist_revision=ALL_PROFILES[role][2],original_math_substitution_verified=True)
    elif role=='janus':
        value.update(original_precedence_cycle_verified=True)
    elif role=='implementation':
        value.update(original_structural_source_verified=True)
    else:
        value.update(original_refactoring_discrepancy_verified=True)
    output.write_text(json.dumps(value,indent=2),encoding='utf-8')
    print(json.dumps(value))


def provision_and_verify(build,output,role):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import runtime_path
    from ci_hosted_model_download import download_command
    model_role='memory' if role in ('memory-active','memory-long-term') else role
    from contextlib import redirect_stderr,redirect_stdout
    import traceback
    # The production supervisor starts this child without a console and does
    # not inherit standard handles. Save each phase before starting it so an
    # early failure or a killed worker can still be diagnosed from the parent.
    path=output.with_suffix('.diagnostics.log')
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
                                    ('pinned '+model_role,['--role',model_role])):
                run(phase,download_command(arguments,root=ROOT))
            run('live original library choice and answer',
                [str(runtime_path(ROOT)),'-I',__file__,'--phase','infer','--role',role,str(build),str(output)])
        except BaseException:
            traceback.print_exc(file=log)
            raise


def main():
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
    p=argparse.ArgumentParser()
    p.add_argument('--phase',choices=('launch','provision','infer'),default='launch')
    p.add_argument('--role',choices=('receptionist','janus','implementation','sentinel','memory-active','memory-long-term'),default='receptionist')
    p.add_argument('build',type=Path)
    p.add_argument('proof',type=Path)
    args=p.parse_args()
    build=args.build.resolve(strict=True)
    proof=args.proof.absolute()
    verify_receipt(build)
    if sys.platform!='win32':raise SystemExit('This test requires an installed hosted Windows checkout')
    if args.phase=='infer':native_inference(build,proof,args.role)
    elif args.phase=='provision':provision_and_verify(build,proof,args.role)
    else:
        log=proof.with_suffix('.diagnostics.log')
        if log.exists():raise ValueError('Use a new hosted run directory for diagnostics')
        print('Starting capped installed native proof',flush=True)
        try:
            status=run_capped([sys.executable,'-E',__file__,'--phase','provision','--role',args.role,str(build),str(proof)],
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
