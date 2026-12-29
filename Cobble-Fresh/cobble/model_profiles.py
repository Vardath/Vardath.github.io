"""Local model profile choices; models are provisioned separately."""
from dataclasses import dataclass
import json
from pathlib import Path


@dataclass(frozen=True)
class ModelProfile:
    directory: str
    repository: str
    revision: str
    core_bytes: int | None
    roles: tuple[str,...]
    wired: bool


# Re-use one checkpoint for planning and source; both recall lanes likewise
# share a checkpoint. No opaque recursive model chain.
PROFILES={
    'receptionist': ModelProfile(
        'receptionist','OpenVINO/Qwen3-4B-int4-ov',
        'b467368d16b75df14055562fe927ae8e1f15f7ef',2263625445,('chat',),True),
    'technical': ModelProfile(
        'technical','OpenVINO/Qwen2.5-Coder-7B-Instruct-int4-ov',
        '25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4',4482074192,
        ('document_worker','implementation','planning'),True),
    'recall': ModelProfile(
        'recall','OpenVINO/Qwen2.5-1.5B-Instruct-int4-ov',
        'bc0390db9d2caa08e5ab2ba4010e0bfe2f969686',909864660,('active','long_term'),True),
    'vision': ModelProfile(
        'vision','OpenVINO/gemma-4-E2B-it-int4-ov',
        '81a7dc381261ebcea9aac4849aac35496475b389',None,('image_understanding','local_illustration'),True),
}


def provisioned(root:Path,label:str):
    """Check a pinned local provisioning receipt and the expected runtime files."""
    profile=PROFILES[label]
    if not profile.wired:
        return None
    model=root/'models'/profile.directory
    try:
        receipt=json.loads((model/'source-receipt.json').read_text())
        if (receipt.get('repo'),receipt.get('revision')) != (profile.repository,profile.revision):
            return None
        names=(('openvino_language_model','openvino_vision_embeddings_model','openvino_text_embeddings_model',
                'openvino_text_embeddings_per_layer_model','openvino_tokenizer','openvino_detokenizer')
               if label=='vision' else ('openvino_model',))
        for filename in (name+suffix for name in names for suffix in ('.xml','.bin')):
            if not (model/filename).is_file():
                return None
        if profile.core_bytes is not None and (model/'openvino_model.bin').stat().st_size != profile.core_bytes:
            return None
    except (OSError,ValueError,TypeError,AttributeError):
        return None
    return model


def inventory(root:Path):
    return tuple(dict(profile=label,repository=p.repository,revision=p.revision,
                      roles=p.roles, wired_in_slice=p.wired,local_receipt_matches=provisioned(root,label) is not None)
                 for label,p in PROFILES.items())
