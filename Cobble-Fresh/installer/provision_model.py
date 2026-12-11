"""Provision the public receptionist snapshot in an isolated fresh installation."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'Cobble.pyz'))
from cobble.model_profiles import PROFILES, provisioned

def setup(data):
    data=data.resolve()
    profile=PROFILES['receptionist']
    existing=provisioned(data,'receptionist')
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
    required=[n+s for n in ('openvino_model','openvino_tokenizer','openvino_detokenizer') for s in ('.xml','.bin')]
    if any(not (partial/f).is_file() for f in required) or (partial/'openvino_model.bin').stat().st_size!=profile.core_bytes:
        raise RuntimeError('The downloaded files do not match the selected model profile.')
    (partial/'source-receipt.json').write_text(json.dumps({'repo':profile.repository,'revision':profile.revision}))
    partial.rename(target)
    if not provisioned(data,'receptionist'):
        raise RuntimeError('The local receptionist profile could not be verified.')
    print(str(target),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--data',type=Path,required=True)
    setup(p.parse_args().data)
