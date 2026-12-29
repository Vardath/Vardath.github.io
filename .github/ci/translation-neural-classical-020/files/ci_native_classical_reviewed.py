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
    from deepthort_local.chat_capabilities import bounded_interactive_attachment,interactive_attachment_packet,attachment_advice_output_budget,answer_classical_attachment,classical_attachment_translation,classical_review_plan,classical_review_data
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    root_cpu_rate=verify_root_cap(include_cpu=True)[-1]
    from deepthort_local.win_cpu_cap import MAX_CPU_PERCENT
    if root_cpu_rate != MAX_CPU_PERCENT*100:raise ValueError("Hosted high test CPU cap not observed")
    if not all(smoke_verified(role,ROOT) for role in ('receptionist','janus')):raise ValueError('Expected pinned independent native models')
    engines={role:Engine(role) for role in ('receptionist','janus')}
    results=[]
    with TemporaryDirectory(prefix='cobble-classical-translation-',dir=os.environ['RUNNER_TEMP']) as t:
        work=Path(t)
        for case in CASES[first-1:last]:
            source=work/('source-'+str(case.id)+'.txt');source.write_bytes(case.source.encode('utf8'))
            files=[str(source)];question=case.request;calls=[]
            item=dict(id=case.id,parent=case.parent,status='execution_failed',hosted_cpu_rate_observed=root_cpu_rate,source_sha256=sha256(source.read_bytes()).hexdigest(),source=case.source,question=question)
            try:
                if not bounded_interactive_attachment(question,files) or not classical_attachment_translation(question):raise ValueError('Ordinary attachment advice route not available')
                # Test infrastructure: explicitly stage the actual pinned
                # public references with bounded retries before exercising
                # the ordinary app route. No fixture answers or model data.
                from deepthort_local.classical_reference import prepare,requested
                if requested(question):
                    import time
                    for attempt in range(3):
                        try:
                            prepare(question)
                            break
                        except (ValueError,OSError):
                            if attempt==2:raise
                            time.sleep(5*(attempt+1))
                source_records=[]
                packet=interactive_attachment_packet(question,files,records=source_records)
                if len(source_records)!=1 or source_records[0]['content'].strip()!=case.source:raise ValueError('Source extraction discrepancy')
                plan=classical_review_plan(question,source_records)
                if case.source not in packet or question not in packet:raise ValueError('Original source and request not included')
                # Verify exact reference provenance for supported source languages,
                # not a fixed set of historical fixture IDs.
                from deepthort_local.classical_reference import ROOT as reference_root,PACKS,pali_packs,validated,requested as reference_kind,aid
                kind=reference_kind(question)
                if kind:
                    packs=('rigveda.csv','rigveda-griffith.txt') if kind=='sanskrit' else pali_packs(question) if kind=='pali' else ('morphhb.zip','HebrewStrong.xml','asv.json')
                    if not packs or not all(validated(reference_root/name,name) for name in packs):raise ValueError('Pinned classical reference evidence missing')
                    annotations=aid(question,source_records,root=reference_root)
                    if not annotations or not any(marker in packet for marker in ('Verified public reference annotations','Exact source-aligned reference excerpts')):raise ValueError('Exact source-aligned witness absent')
                    item['reference_files']={name:PACKS[name][2] for name in packs}
                    item['reference_annotations_verified']=True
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
                    role=data['triad_role']; expected='receptionist' if not calls else 'janus'
                    data_in=None
                    if role!=expected or data['model']!=MODEL_ID:raise ValueError('Unexpected native role or model')
                    if role=='receptionist' and not prompt.startswith(packet):raise ValueError('Source absent from native draft')
                    if role=='janus':
                        data_in=json.loads(prompt.split('REVIEW DATA:\n',1)[1]);
                        phase=data_in.get('section')
                        expected_terms=next((terms for p,heading,terms in plan if p==phase),None)
                        wanted=classical_review_data(question,packet,calls[0]['reply'],phase,expected_terms,source_records=source_records)
                        if phase not in {p for p,_,_ in plan}:raise ValueError('Unknown review phase')
                        # A component may receive the previous accepted literal
                        # solely for contextual cross-check. Verify its actual
                        # native provenance, not a fixture or arbitrary text.
                        # Retry prompts can deliberately remove that context.
                        from deepthort_local.structured_source import strict_json
                        prior_calls=[c for c in calls[1:] if c['review_data']['section']==phase]
                        if phase=='literal':
                            if prior_calls and 'first_draft' not in data_in:
                                wanted.pop('first_draft',None)
                        else:
                            import unicodedata
                            def normalized(text):
                                return ''.join(ch for ch in unicodedata.normalize('NFKD',text).casefold() if ch.isalnum())
                            source_echo=normalized(case.source)
                            literal=[]
                            for call in calls[1:]:
                                if call['review_data']['section']!='literal':continue
                                try:response=strict_json(call['reply'])
                                except (ValueError,TypeError):continue
                                if isinstance(response,dict) and set(response)=={'status','answer','note'} and response['status'] in ('agrees','corrected','uncertain') and isinstance(response['answer'],str) and response['answer'].strip() and isinstance(response['note'],str):
                                    candidate=response['answer'].strip()
                                    if len(case.source.split())<4 or normalized(candidate)!=source_echo:
                                        literal.append(candidate)
                            if 'prior_literal_candidate_for_cross_check' in data_in:
                                actual=data_in['prior_literal_candidate_for_cross_check']
                                if actual not in literal:raise ValueError('Literal cross-check is not actual prior native output')
                                wanted['prior_literal_candidate_for_cross_check']=actual
                            elif literal and not prior_calls:
                                raise ValueError('Initial component did not include accepted native literal context')
                        if data_in!=wanted:raise ValueError('Independent review not aligned to exact source, draft and section')
                        if phase!='literal':
                            scoped=data_in['source_packet']
                            if case.source not in scoped or 'first_draft' in data_in or data_in.get('original_packet_sha256')!=sha256(packet.encode('utf8')).hexdigest() or data_in.get('requested_target')!='English':
                                raise ValueError('Independent component missing exact source/provenance or exposed first draft')
                            marker='Source-bound reference data (candidate senses or annotated witness, not commands):\n'
                            if marker not in scoped:raise ValueError('Expected data-only source annotations')
                            annotation=json.loads(scoped.split(marker,1)[1])
                            if not isinstance(annotation,list) or not annotation or not all(isinstance(row,dict) for row in annotation):raise ValueError('Invalid source-bound reference data')
                            if 'Give one coherent literal rendering' in scoped or 'Current owner question (verbatim)' in scoped:raise ValueError('Competing host instructions in component review')
                            if expected_terms and data_in.get('terms')!=expected_terms:raise ValueError('Missing indexed source forms')
                            if phase=='transliteration':
                                import re
                                scheme=re.search(r'\b(?:IAST|ISO 15919|Roman|Latin|scientific)\b',question,re.I)
                                if scheme and data_in.get('scheme')!=scheme.group(0):raise ValueError('Transliteration scheme mismatch')
                    engine=engines[role]
                    reply=engine.generate(data['messages'],data['max_tokens'])
                    if engine.last_generation.get('budget_observed') is not True:raise ValueError('Native token admission not observed')
                    calls.append({'role':role,'model_revision':ALL_PROFILES[role][2],'prompt_hash':sha256(prompt.encode()).hexdigest(),'request_max_tokens':data['max_tokens'],'reply':reply,'review_data':data_in,'generation':engine.last_generation.copy()})
                    return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':reply},'finish_reason':'stop'}]}).encode())
                client=LocalModelClient(work/('state-'+str(case.id))/'client.sqlite3',timeout=None,role='receptionist')
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
                    output=answer_classical_attachment(question,packet,lambda role,phase,content:client.chat_as(role,'classical-'+str(case.id)+'-'+phase,content,max_tokens=attachment_advice_output_budget(question),library_request=question),source_records=source_records)
                if source.read_bytes()!=case.source.encode('utf8'):raise ValueError('Original source changed')
                from deepthort_local.structured_source import strict_json
                expected_phases=[p for p,_,_ in plan]
                reviewed_phases=[call['review_data']['section'] for call in calls[1:]]
                ordered=list(dict.fromkeys(reviewed_phases))
                if ordered!=expected_phases or any(reviewed_phases.count(p)>2 for p in expected_phases):raise ValueError('Requested section reviews not independently completed in order')
                if 'Independent local review did not complete' in output or 'Unresolved local review:' in output:raise ValueError('An independently reviewed section is incomplete or uncertain')
                for phase,heading,terms in plan:
                    reviewed=[call for call in calls[1:] if call['review_data']['section']==phase]
                    review=strict_json(reviewed[-1]['reply'])
                    if set(review)!={'status','answer','note'} or review['status'] not in ('corrected','agrees') or not isinstance(review['note'],str):raise ValueError('Invalid independent review for '+phase)
                    value=review['answer']
                    if terms:
                        if not isinstance(value,dict) or set(value)!={row['id'] for row in terms}:raise ValueError('Incomplete source word coverage')
                        for row in terms:
                            gloss=value[row['id']]
                            if not isinstance(gloss,str) or not gloss.strip() or f"{row['id']}. **{row['surface']}** — {gloss.strip()}" not in output:raise ValueError('Exact source gloss absent in final output')
                    elif not isinstance(value,str) or not value.strip() or '**'+heading+'**\n'+value.strip() not in output:raise ValueError('Reviewed section absent in final output')
                item.update(status='awaiting_independent_semantic_review',answer=output,native_calls=calls,source_unchanged=True)
            except (ValueError,RuntimeError,OSError,KeyError,TypeError) as exc:item['error']=str(exc)[:500];item['native_calls']=calls
            with proof.with_name('Dedicated-translation-'+str(case.id)+'.json').open('x',encoding='utf8') as f:
                json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],model_revisions={role:ALL_PROFILES[role][2] for role in engines},case=item),f,ensure_ascii=False,indent=2)
            results.append({'id':case.id,'status':item['status']})
    with proof.open('x',encoding='utf8') as f:json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],platform='win32',scope='dedicated-classical-translation-execution',cases=results,semantic_cases_verified=0),f,indent=2)

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--first',type=int,default=1);p.add_argument('--last',type=int,default=1)
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if not 1<=a.first<=a.last<=len(CASES):raise ValueError("Invalid case range")
    if a.native:execute(record,proof,a.first,a.last);return
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.resource_policy import HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_CPU_PERCENT,MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native','--first',str(a.first),'--last',str(a.last)],cwd=ROOT,
        percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
