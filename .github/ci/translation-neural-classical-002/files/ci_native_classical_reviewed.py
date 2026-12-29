"""Dedicated classical repair and fresh holdouts: exact ordinary attachment-advice translation.
Use the installed receptionist and real source extraction, never fixture answers.
"""
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from io import BytesIO
from unittest.mock import patch
import argparse,json,os,sys
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from reviewed_classical_source import CASES

def execute(record,proof,first,last):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified,ALL_PROFILES,MODEL_ID
    from deepthort_local.chat_capabilities import bounded_interactive_attachment,interactive_attachment_packet,attachment_advice_output_budget,answer_classical_attachment,classical_attachment_translation
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,ROOT) for role in ('receptionist','janus')):raise ValueError('Expected pinned independent native models')
    engines={role:Engine(role) for role in ('receptionist','janus')}
    results=[]
    with TemporaryDirectory(prefix='cobble-classical-translation-',dir=os.environ['RUNNER_TEMP']) as t:
        work=Path(t)
        for case in CASES[first-1:last]:
            source=work/('source-'+str(case.id)+'.txt');source.write_bytes(case.source.encode('utf8'))
            files=[str(source)];question=case.request;calls=[]
            item=dict(id=case.id,parent=case.parent,status='execution_failed',source_sha256=sha256(source.read_bytes()).hexdigest(),source=case.source,question=question)
            try:
                if not bounded_interactive_attachment(question,files) or not classical_attachment_translation(question):raise ValueError('Ordinary attachment advice route not available')
                packet=interactive_attachment_packet(question,files)
                if case.source not in packet or question not in packet:raise ValueError('Original source and request not included')
                # Only require a pinned reference pack for the two languages actually supported.
                if case.id in (1851,1855,1856):
                    from deepthort_local.classical_reference import ROOT as reference_root,PACKS,VEDIC_PACKS,pali_packs,validated
                    packs=['rigveda.csv','rigveda-griffith.txt',*VEDIC_PACKS] if case.id==1851 else list(pali_packs(question)) if case.id==1856 else ['morphhb.zip','HebrewStrong.xml','asv.json']
                    if not any(marker in packet for marker in ('Verified public reference annotations','Exact source-aligned reference excerpts')) or not all(validated(reference_root/name,name) for name in packs):raise ValueError('Pinned classical reference evidence missing')
                    item['reference_files']={name:PACKS[name][2] for name in packs}
                    if case.id==1851:
                        if 'Ṛgveda 1.3.6' not in packet or 'complete attested segmented stanza' not in packet:raise ValueError('Exact attested Vedic segmented stanza missing')
                        item['vedic_dependency_packet_verified']='exact complete annotated sentence' in packet and 'UD Sanskrit-Vedic' in packet
                        item['vedic_exact_reference_verified']=True
                from deepthort_local.classical_lexicon import ROOT as lex_root,PACKS as lex_packs,language as lex_language,valid as lex_valid
                kind=lex_language(question)
                marker=('full' if 'Source-form dictionary candidates, not a verified translation' in packet else 'compact' if 'Compact source-form dictionary candidates (partial, not context-resolved; omitted glosses unverified)' in packet else None)
                if not kind or not marker or not lex_valid(lex_root/(kind.replace(' ','-')+'.tsv'),kind):
                    raise ValueError('Pinned classical dictionary evidence missing')
                item['lexicon_files']={kind:lex_packs[kind]['sha256']}
                item['lexicon_packet_marker']=marker
                item['reference_packet_sha256']=sha256(packet.encode()).hexdigest()
                def transport(request,timeout):
                    data=json.loads(request.data);prompt=data['messages'][-1]['content']
                    role=data['triad_role']; expected=('receptionist','janus')[len(calls)] if len(calls)<2 else None
                    if role!=expected or data['model']!=MODEL_ID:raise ValueError('Unexpected native role or model')
                    if role=='receptionist' and not prompt.startswith(packet):raise ValueError('Source absent from native draft')
                    if role=='janus':
                        data_in=json.loads(prompt.split('REVIEW DATA:\n',1)[1]);
                        if data_in!={'source_packet':packet,'first_draft':calls[0]['reply']}:raise ValueError('Independent review not aligned to exact source and draft')
                    engine=engines[role]
                    reply=engine.generate(data['messages'],data['max_tokens'])
                    if engine.last_generation.get('budget_observed') is not True:raise ValueError('Native token admission not observed')
                    calls.append({'role':role,'model_revision':ALL_PROFILES[role][2],'prompt_hash':sha256(prompt.encode()).hexdigest(),'request_max_tokens':data['max_tokens'],'reply':reply,'generation':engine.last_generation.copy()})
                    return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':reply},'finish_reason':'stop'}]}).encode())
                client=LocalModelClient(work/('state-'+str(case.id))/'client.sqlite3',timeout=None,role='receptionist')
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
                    output=answer_classical_attachment(question,packet,lambda role,phase,content:client.chat_as(role,'classical-'+str(case.id)+'-'+phase,content,max_tokens=attachment_advice_output_budget(question),library_request=question))
                if len(calls)!=2 or source.read_bytes()!=case.source.encode('utf8'):raise ValueError('Native independent review missing or source changed')
                from deepthort_local.structured_source import strict_json
                review=strict_json(calls[1]['reply'])
                if review.get('status') not in ('corrected','agrees') or output!=review.get('answer','').strip():raise ValueError('Native review unresolved or final not aligned to reviewed answer')
                item.update(status='awaiting_independent_semantic_review',answer=output,native_calls=calls,source_unchanged=True)
            except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:item['error']=str(exc)[:500];item['native_calls']=calls
            with proof.with_name('Dedicated-translation-'+str(case.id)+'.json').open('x',encoding='utf8') as f:
                json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],model_revisions={role:ALL_PROFILES[role][2] for role in engines},case=item),f,ensure_ascii=False,indent=2)
            results.append({'id':case.id,'status':item['status']})
    with proof.open('x',encoding='utf8') as f:json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],platform='win32',scope='dedicated-classical-translation-execution',cases=results,semantic_cases_verified=0),f,indent=2)

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--first',type=int,default=1);p.add_argument('--last',type=int,default=4)
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if not 1<=a.first<=a.last<=len(CASES):raise ValueError("Invalid case range")
    if a.native:execute(record,proof,a.first,a.last);return
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native','--first',str(a.first),'--last',str(a.last)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
