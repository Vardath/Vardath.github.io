"""Repeated-source prompt ablation, never translation acceptance."""
from pathlib import Path
import json, os, sys, subprocess, time, hashlib

CASES = (
    (2491, 'sw', 'Tuliona mbuzi wawili. Baadaye tuliwalisha.'),
    (2492, 'sw', 'Nilishona shati. Kesho nitalivaa.'),
    (2493, 'ceb', 'Gihimo ni Lani ang pagkaon, apan wala niya kan-a.'),
)

def main():
    install, build, output = map(Path, sys.argv[1:4])
    install=install.resolve(strict=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if not (os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
            and install.is_relative_to(temp) and output.resolve().is_relative_to(temp)):
        raise ValueError('Disposable Windows diagnosis only')
    sys.path.insert(0,str(install))
    from deepthort_local.github_self_workspace import verify_installed_source_origin
    record=json.loads(build.read_text('utf-8-sig'))
    def verify_origin():
        if not verify_installed_source_origin(install,expected_commit=record['source_commit'],expected_tree=record['source_tree']):
            raise ValueError('Production source origin verification failed')
    verify_origin()
    mode=sys.argv[4] if len(sys.argv)>4 else ''
    if not mode:
        from deepthort_local.resource_policy import HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_CPU_PERCENT,MAX_RAM_PERCENT,run_capped
        if output.exists():raise ValueError('New diagnostic required')
        code=run_capped([sys.executable,'-E','-X','utf8',__file__,str(install),str(build),str(output),'--capped'],
            cwd=install,percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
            fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
        raise SystemExit(code)
    if mode=='--capped':
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.triad_profiles import runtime_path
        from ci_translation_pack_acquisition import installed_acquisition
        verify_root_cap(include_cpu=True)
        acquisition=installed_acquisition(['hymt3'])
        output.with_suffix('.acquisition.json').write_text(json.dumps(acquisition,ensure_ascii=False,indent=2),encoding='utf8')
        result=subprocess.run([str(runtime_path(install)),'-I',__file__,str(install),str(build),str(output),'--native'],cwd=install)
        raise SystemExit(result.returncode)
    if mode!='--native':raise ValueError('Unknown diagnostic mode')
    from deepthort_local import translation_neural as n
    from deepthort_local.translation_specialist import root_default
    n.private_environment(offline=True)
    path=n.verify(root_default(),'hymt3')
    n._runtime(root_default())
    n.deny_inference_network()
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    tokenizer=AutoTokenizer.from_pretrained(path,local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(path,local_files_only=True,trust_remote_code=False,use_safetensors=True,dtype=torch.bfloat16,device_map='cpu').eval()
    status=dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                model=n.install_receipt('hymt3',False),scope='repeated-source prompt diagnosis, not fresh acceptance',
                semantic_cases_verified=0,completed=False,cases=[])
    def save():
        partial=output.with_suffix('.tmp')
        partial.write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding='utf8')
        partial.replace(output)
    def generate(prompt, sampling=False):
        tokens=tokenizer.apply_chat_template([{'role':'user','content':prompt}],tokenize=True,
            add_generation_prompt=True,return_tensors='pt',return_dict=True)
        kw=dict(max_new_tokens=160,do_sample=sampling)
        if sampling:
            torch.manual_seed(20270101)
            kw.update(temperature=0.7,top_p=0.6,top_k=20,repetition_penalty=1.05)
        result=model.generate(**tokens,**kw)
        return tokenizer.decode(result[0,tokens['input_ids'].shape[-1]:],skip_special_tokens=True).strip()
    with torch.inference_mode():
        for ident,src,source in CASES:
            terms=n.specialist_terminology(source,src,'en')
            dictionary=n.dictionary_candidates(source,src,'en')
            context=n.initial_contextual_candidates(source,src,'en',(src,))
            memory=n.initial_memory_candidates(source,src,'en',source_confirmed=True)
            parallel=n.parallel_candidates(source,src,'en')
            row=dict(id=ident,source_language=src,source=source,terms=terms,dictionary=dictionary,
                     contextual=context,memory=memory,parallel=parallel,outputs={})
            status['cases'].append(row);save()
            base='Translate the following text into English. Note that you should only output the translated result without any additional explanation:\n'+source
            # Native glossary format uses exact or already source-licensed
            # single equivalent lexical evidence, not a gold sentence.
            pairs=tuple(dict.fromkeys((*terms,*((r[0],r[1]) for r in dictionary))))
            prefix='Reference the following translations:\n'+''.join(f'{a} translates to {b}\n' for a,b in pairs)+'\n' if pairs else ''
            # Keep ambiguity explicit rather than forcing a possible root.
            short='\n'.join(f'{r[1]}: {r[2]}' for r in context)
            methods=[
                ('card_plain_greedy',lambda:generate(base)),
                ('card_plain_sampled',lambda:generate(base,True)),
                ('card_glossary_greedy',lambda:generate(prefix+base)),
                ('concise_source_evidence',lambda:generate(prefix+('Possible lexical readings, only where they fit the source:\n'+short+'\n\n' if short else '')+base)),
                ('current_product_guided',lambda:n._infer_hymt(model,tokenizer,src,'en',source,terms=terms,dictionary=dictionary,parallel=parallel,contextual=context,memory=memory)),
            ]
            for name,fn in methods:
                started=time.monotonic()
                row['outputs'][name]={'draft':fn(),'seconds':round(time.monotonic()-started,2)}
                save()
                print(f'Diagnostic {ident}: {name} finished',flush=True)
    verify_origin()
    status['completed']=True;save()
if __name__=='__main__':main()
