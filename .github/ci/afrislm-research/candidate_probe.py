"""Isolated experiment only, not part of Cobble's installed product."""
import hashlib, json, os, pathlib, sys, time
MANIFEST = json.loads(pathlib.Path(__file__).with_name("manifest.json").read_text("utf-8"))
CASES = [
    ("old-sw-2432", "Swahili", "Dada alinunua machungwa matatu juzi. Aliweka mawili kwenye kikapu na akala moja."),
    ("old-mg-2433", "Malagasy", "Nividy akanjo vaovao i Lova omaly. Tsy nentiny tany an-tsena ilay akanjo satria mbola lena."),
    ("new-sw-a","Swahili","Amina alifunga dirisha kabla ya mvua kuanza. Hakulifungua tena mpaka asubuhi iliyofuata."),
    ("new-sw-b","Swahili","Hassan alikopesha jirani yake shilingi mia tano, lakini jirani alimrudishia mia mbili tu."),
    ("new-mg-a","Malagasy","Nametraka boky roa teo ambony latabatra i Hery fa tsy tao anaty kitapo."),
    ("new-mg-b","Malagasy","Raha tsy avy ny orana rahampitso dia handeha eny an-tsena izahay amin'ny maraina."),
    ("new-af-a","Afrikaans","Lina sal die pakket môre voor middagete by die biblioteek aflaai, nie daar afhaal nie."),
    ("new-zu-a","Zulu","USipho uthenge izinkwa ezintathu izolo, kodwa wanika umakhelwane esisodwa."),
]
def verify(root):
    for name,row in MANIFEST["files"].items():
        p=root/name
        assert p.is_file() and not p.is_symlink() and p.stat().st_size==row["size"],name
        h=hashlib.sha256() if "sha256" in row else hashlib.sha1(f"blob {row['size']}\0".encode())
        with p.open("rb") as f:
            for block in iter(lambda:f.read(8388608),b""):h.update(block)
        assert h.hexdigest()==row.get("sha256",row.get("git_blob_sha1")),name
def main():
    install,weights,out=map(pathlib.Path,sys.argv[1:])
    sys.path.insert(0,str(install.resolve()))
    from deepthort_local import translation_neural as runtime
    from deepthort_local.github_self_workspace import verify_installed_source_origin
    commit="b9802d7417a0a25ff68b607f0220909b6247737d"
    tree="0bba9472215aeb915b7efbe9fa296b22b77c59dc"
    if not verify_installed_source_origin(install,expected_commit=commit,expected_tree=tree):raise ValueError("Installed source identity failed")
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.name!="nt": raise ValueError("Disposable hosted diagnostic only")
    runtime.private_environment(offline=False)
    runtime._runtime(install/"models"/"translation-specialists")
    if not weights.exists():
        from huggingface_hub import snapshot_download
        snapshot_download(repo_id=MANIFEST["repo"],revision=MANIFEST["revision"],local_dir=weights,allow_patterns=list(MANIFEST["files"]),token=False)
    verify(weights)
    runtime.private_environment()
    runtime.deny_inference_network()
    import torch,transformers
    from transformers import AutoTokenizer, AutoModelForImageTextToText
    torch.set_num_threads(min(4,os.cpu_count() or 1))
    tok=AutoTokenizer.from_pretrained(weights,local_files_only=True,trust_remote_code=False)
    model=AutoModelForImageTextToText.from_pretrained(weights,local_files_only=True,trust_remote_code=False,use_safetensors=True,dtype=torch.float32).eval()
    receipt=dict(experiment_only=True,model_repo=MANIFEST["repo"],revision=MANIFEST["revision"],weight_sha256=MANIFEST["files"]["model.safetensors"]["sha256"],runtime=transformers.__version__,source_commit=commit,source_tree=tree,cases=[])
    out.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),"utf-8")
    for cid,sl,source in CASES:
        t=time.monotonic()
        try:
            messages=[{"role":"system","content":f"You are a professional {sl} to English translator. Your goal is to accurately convey the meaning and nuances of the original {sl} text while adhering to English grammar, vocabulary, and cultural sensitivities. Produce only the English translation, without any additional explanations or commentary."},{"role":"user","content":f"Please translate the following {sl} text into English: {source}\n\nTranslation:"}]
            inputs=tok.apply_chat_template(messages,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_tensors="pt",return_dict=True)
            with torch.inference_mode(): ids=model.generate(**inputs,max_new_tokens=128,do_sample=False,use_cache=True)
            draft=tok.decode(ids[0][inputs["input_ids"].shape[1]:],skip_special_tokens=True)
            row=dict(id=cid,language=sl,source=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),draft=draft)
        except Exception as e:row=dict(id=cid,language=sl,source=source,error=f"{type(e).__name__}: {e}")
        row["elapsed_seconds"]=round(time.monotonic()-t,3);receipt["cases"].append(row)
        temp=out.with_suffix(".tmp");temp.write_text(json.dumps(receipt,ensure_ascii=False,indent=2),"utf-8");temp.replace(out)
if __name__=="__main__": main()
