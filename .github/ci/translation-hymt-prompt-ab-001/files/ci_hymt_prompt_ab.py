"""Isolated comparative diagnosis of the exact installed Hy-MT3 model.
Not acceptance: no semantic case is scored by this harness.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
# Synthetic, source-only inputs. No intended translations passed to the model.
CASES=(
    ('A','de','fr','Bitte zeigen Sie Ihren Mitarbeiterausweis am Empfang. Der Termin ist am folgenden Montag.'),
    ('B','ko','en','수진은 지난주에 동생에게 우산을 빌려 주었다. 동생은 비가 그치면 우산을 돌려줄 것이다.'),
    ('C','vi','en','Minh đã gửi cho chị gái hai bản sao hôm qua. Chưa gửi bản thứ ba vì máy quét bị hỏng.'),
    ('D','ja','en','警備員は最後の客が出てから初めて門を閉めた。それまでは誰も門を閉めてはいけなかった。'),
    ('E','en','fr','Ari found the notebook that morning, but returned it only the following afternoon.'),
    ('F','tr','en','Yusuf kırık pencerenin onarımını ödedi. Pencere cuma günü dükkân açılmadan önce değiştirilmelidir.'),
    ('G','id','en','Rina sudah mengembalikan dua buku kepada adiknya, tetapi belum mengembalikan buku ketiga.'),
)
def execute(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local import translation_neural as neural
    from deepthort_local.translation_specialist import root_default
    verify_root_cap(include_cpu=True)
    neural.private_environment(offline=True)
    neural.deny_inference_network()
    pack='hymt3';base=root_default()
    model_path=neural.verify(base,pack)
    neural._runtime(base)
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    tokenizer=AutoTokenizer.from_pretrained(model_path,local_files_only=True,trust_remote_code=False)
    model=AutoModelForCausalLM.from_pretrained(model_path,local_files_only=True,trust_remote_code=False,use_safetensors=True,dtype=torch.bfloat16,device_map='cpu').eval()
    def publisher_prompt(dst,text,sample,seed):
        # Pinned publisher documents a simple target-language request without a
        # system message. Compare greediness and its recommended sampling.
        messages=[{'role':'user','content':f'Translate the following text into {neural.NAMES.get(dst,dst)}:\n{text}'}]
        inputs=tokenizer.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,return_tensors='pt',return_dict=True)
        torch.manual_seed(seed)
        kwargs=dict(max_new_tokens=768,do_sample=sample)
        if sample:kwargs.update(temperature=.7,top_p=.6,top_k=20,repetition_penalty=1.05)
        answer=model.generate(**inputs,**kwargs)
        return tokenizer.decode(answer[0,inputs['input_ids'].shape[-1]:],skip_special_tokens=True).strip()
    results=[]
    with torch.inference_mode():
        for i,(ident,src,dst,source) in enumerate(CASES):
            variants={
                'product_greedy':neural._infer_hymt(model,tokenizer,src,dst,source),
                'publisher_prompt_greedy':publisher_prompt(dst,source,False,421+i),
                'publisher_prompt_sampled':publisher_prompt(dst,source,True,421+i),
            }
            row=dict(id=ident,source_language=src,target_language=dst,source=source,source_sha256=hashlib.sha256(source.encode('utf8')).hexdigest(),variants=variants,seed=421+i)
            with proof.with_name('Dedicated-hymt-ab-'+ident+'.json').open('x',encoding='utf8') as f:
                json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],model=neural.install_receipt(pack,False),case=row),f,ensure_ascii=False,indent=2)
            results.append(ident)
            print('HYMT AB '+ident,flush=True)
    with proof.open('x',encoding='utf8') as f:
        json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],model=neural.install_receipt(pack,False),actual_model_verified=True,cases=results,semantic_cases_verified=0,scope='native-prompt-and-decoding-diagnostic-only'),f,indent=2)
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:
        execute(record,proof);return
    if a.capped:
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        from ci_translation_pack_acquisition import installed_acquisition
        from deepthort_local.triad_profiles import runtime_path
        receipt=installed_acquisition(['hymt3'])
        with proof.with_suffix('.acquisition.json').open('x',encoding='utf8') as f:json.dump(receipt,f,indent=2)
        raise SystemExit(subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native'],cwd=ROOT).returncode)
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
