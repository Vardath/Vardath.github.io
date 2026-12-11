"""Provision the public receptionist snapshot in an isolated fresh installation."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'Cobble.pyz'))
from cobble.model_profiles import PROFILES, provisioned
from cobble.workspace_settings import read_settings, save_selected

def setup(data, label):
    data=data.resolve()
    profile=PROFILES[label]
    if not profile.wired:
        raise RuntimeError('This optional profile is not connected in this build.')
    existing=provisioned(data,label)
    if label=='receptionist':
        work=ROOT/'workspace'
        work.mkdir(exist_ok=True)
        preferences=read_settings(data)
        if 'workspace' not in preferences:
            save_selected(data,'workspace',work)
        compiler=ROOT/'toolchain'/'zig.exe'
        if compiler.is_file() and 'compiler' not in preferences:
            save_selected(data,'compiler',compiler)
    if existing:
        print(str(existing),flush=True)
        return
    base=data/'models'
    base.mkdir(parents=True,exist_ok=True)
    partial=base/(profile.directory+'.pending')
    target=base/profile.directory
    if target.exists():
        raise RuntimeError('An incomplete published model directory already exists. It was not overwritten.')
    os.environ.setdefault('HF_HUB_DISABLE_IMPLICIT_TOKEN','1')
    from huggingface_hub import snapshot_download
    snapshot_download(repo_id=profile.repository,revision=profile.revision,
                      local_dir=str(partial),token=False,max_workers=2,
                      allow_patterns=['*.xml','*.bin','*.json','*.txt','*.model','*.jinja','*.tiktoken'])
    stems=(('openvino_language_model','openvino_vision_embeddings_model','openvino_text_embeddings_model',
            'openvino_text_embeddings_per_layer_model','openvino_tokenizer','openvino_detokenizer')
            if label=='vision' else ('openvino_model','openvino_tokenizer','openvino_detokenizer'))
    required=[n+s for n in stems for s in ('.xml','.bin')]
    if any(not (partial/f).is_file() for f in required) or (profile.core_bytes is not None and (partial/'openvino_model.bin').stat().st_size!=profile.core_bytes):
        raise RuntimeError('The downloaded files do not match the selected model profile.')
    (partial/'source-receipt.json').write_text(json.dumps({'repo':profile.repository,'revision':profile.revision}))
    partial.rename(target)
    if not provisioned(data,label):
        raise RuntimeError('The local model profile could not be verified.')
    print(str(target),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--profile',choices=('receptionist','technical','vision'),default='receptionist')
    args=p.parse_args()
    setup(args.data,args.profile)
