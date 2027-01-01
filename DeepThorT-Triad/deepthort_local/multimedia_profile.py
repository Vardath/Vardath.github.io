"""Pinned multimedia checkpoint and local install receipts (not inference proof)."""
import json
import re
from pathlib import Path
from .triad_profiles import ROOT, PROFILES, RUNTIME_VERSION, runtime_path, installed_files, smoke_verified

REPO = 'OpenVINO/stable-diffusion-v1-5-int8-ov'
REVISION = 'cb4df51ea6b332962d8df636d6a4e0209c2f51e9'
LICENSE = 'creativeml-openrail-m'
MAX_BYTES = 3_000_000_000
FILES = frozenset({
    'README.md', 'model_index.json', 'feature_extractor/preprocessor_config.json',
    'safety_checker/config.json', 'safety_checker/model.safetensors',
    'scheduler/scheduler_config.json',
    *('tokenizer/'+name for name in ('merges.txt','vocab.json','special_tokens_map.json',
        'tokenizer_config.json','openvino_tokenizer.xml','openvino_tokenizer.bin',
        'openvino_detokenizer.xml','openvino_detokenizer.bin')),
    *(part+'/'+name for part in ('text_encoder','unet','vae_encoder','vae_decoder')
      for name in ('config.json','openvino_model.xml','openvino_model.bin')),
})


def model_path(root=ROOT):
    return Path(root)/'models'/'multimedia-openvino-sd15-int8'


def validate_manifest(data):
    if data.get('sha') != REVISION:
        raise ValueError('Unexpected multimedia publisher revision')
    entries = {}
    for row in data['siblings']:
        name = row['rfilename']
        if name not in FILES:
            continue
        if name in entries:
            raise ValueError('Duplicate multimedia file')
        digest = (row.get('lfs') or {}).get('sha256') or row.get('blobId')
        size = row.get('size')
        if type(size) is not int or size <= 0 or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',digest):
            raise ValueError('Missing publisher file identity: '+name)
        entries[name] = {'size':size, 'digest':digest}
    if set(entries) != FILES or not 900_000_000 <= sum(x['size'] for x in entries.values()) <= MAX_BYTES:
        raise ValueError('Incomplete or unexpected multimedia snapshot')
    return {'repo':REPO,'revision':REVISION,'license':LICENSE,'files':entries}


def installed(root=ROOT):
    """Fast size/receipt check; full publisher digests are verified by installer."""
    base = model_path(root)
    try:
        if base.is_symlink() or base.parent.is_symlink():
            return False
        receipt = base/'verified-install.json'
        if receipt.is_symlink() or receipt.stat().st_size > 65536:
            return False
        data = json.loads(receipt.read_text('utf-8'))
        if (data['repo'],data['revision'],data['license']) != (REPO,REVISION,LICENSE):
            return False
        entries = data['files']
        if set(entries) != FILES:
            return False
        if not 900_000_000 <= sum(x['size'] for x in entries.values()) <= MAX_BYTES:
            return False
        for name, row in entries.items():
            p = base/name
            if (p.is_symlink() or p.parent.is_symlink() or not p.is_file()
                    or type(row['size']) is not int or row['size']<=0
                    or p.stat().st_size != row['size']
                    or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',row['digest'])):
                return False
        return True
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return False


def reference_setup_selection(components, selection):
    """Defer only the two large reference data stages, without touching files.

    The full plan is legacy opt-in; deferred omits its reference stages.
    Local models, runtime, safety memory and general capability libraries
    are never removed from the plan. Existing data are not deleted.
    """
    if selection not in ('full','deferred'):
        raise ValueError('Unknown translation reference installation selection')
    if selection=='full':
        return list(components)
    from .translation_reference_db import PACK as broad_pack
    from .translation_reference_full import PACK as full_pack
    return [item for item in components if not (
        item[0]=='install_translation_specialist.py' and
        tuple(item[1]) in (('--pair',broad_pack),('--pair',full_pack)))]

def translator_setup_components(root=ROOT, *, translator_ok=None):
    """Schedule the three ungated pinned local specialists, not huge corpora."""
    from . import translation_multilingual as broad, translation_indic as indic, translation_neural as neural, translation_lid as lid
    base=Path(root)/'models'/'translation-specialists'
    if translator_ok is None:
        def translator_ok(pack):
            try:
                lid.verify(base,full=False)
                if not lid.runtime_ready():return False
                if pack==broad.PACK:broad.verify(base,full=False)
                elif pack==indic.PACK:
                    if not indic.ready(base):return False
                    for direction in indic.MANIFEST:indic.verified(base,direction,full=False)
                else:
                    neural.verify(base,pack,full=False)
                    # The supervised installer verifies the exact isolated
                    # runtime before reuse. Avoid changing desktop sys.path.
                    runtime=base/neural.RUNTIME
                    if not runtime.is_dir() or runtime.is_symlink():return False
                return True
            except (OSError,ValueError,RuntimeError,TypeError,KeyError,ImportError):return False
    packs=((broad.PACK,'MADLAD multilingual local translator (~2.96 GB model data)'),
           ('hymt3','Hy-MT3 local translator (~3.59 GB model data)'),
           (indic.PACK,'IndicTrans2 local translator pair (~0.45 GB model data)'))
    return [('install_translation_specialist.py',('--pair',pack),label)
            for pack,label in packs if not translator_ok(pack)]


def install_plan(root=ROOT, *, role_ok=None, runtime_ok=None, media_ok=None, creative_ok=None, memory_ok=None, intelligence_ok=None, receptionist_ok=None, reference_ok=None, translator_ok=None, include_large_references=False):
    """Return exact missing components without disturbing valid model weights."""
    if role_ok is None:
        def role_ok(role):
            try:
                return bool(installed_files(role,root) and smoke_verified(role,root))
            except (OSError,ValueError,KeyError,TypeError):
                return False
    if runtime_ok is None:
        try:
            marker=json.loads((Path(root)/'runtime/openvino-verified.json').read_text('utf-8'))
            runtime_ok=runtime_path(root).is_file() and marker.get('version')==RUNTIME_VERSION
        except (OSError,ValueError,TypeError,AttributeError):
            runtime_ok=False
    if media_ok is None:
        media_ok=installed(root)
    commands=[]
    missing=[role for role in ('sentinel','janus','implementation') if not role_ok(role)]
    if missing:
        for role in missing:
            commands.append(('download_model.py',('--role',role),'Language model: '+role))
    elif not runtime_ok:
        commands.append(('download_model.py',('--runtime-only',),'OpenVINO runtime'))
    if intelligence_ok is None:
        from .intelligence_plugins import installed as intelligence_installed
        intelligence_ok=intelligence_installed(root)
    if not missing and runtime_ok and not intelligence_ok:
        commands.append(('download_model.py',('--intelligence-only',),'Pinned intelligence libraries and local lexical data (requirements-intelligence.txt)'))
    if creative_ok is None:
        from .creative_profile import installed as creative_installed
        creative_ok=creative_installed(root)
    if not creative_ok:
        commands.append(('download_creative.py',(),'Fourth intelligent AI: Gemma 4 E2B INT4 (~4.36 GB)'))
    if not media_ok:
        commands.append(('download_multimedia.py',(),'Optional production engine: Stable Diffusion 1.5 INT8'))
    if memory_ok is None:
        from .triad_profiles import memory_installed
        memory_ok=memory_installed(root)
    if not memory_ok:
        commands.append(('download_model.py',('--role','memory'),'Fifth intelligent AI: Qwen2.5-1.5B memory specialist (~936 MB)'))
    if receptionist_ok is None:
        from .triad_profiles import receptionist_installed
        receptionist_ok=receptionist_installed(root)
    if not receptionist_ok:
        commands.append(('download_model.py',('--role','receptionist'),
                         'Receptionist AI: Qwen3-4B INT4 (~2.26 GB of model weights)'))
    commands.extend(translator_setup_components(root,translator_ok=translator_ok))
    # Full reference downloads require a separate explicit request after
    # evidence of benefit; the ordinary installation excludes them.
    if include_large_references and reference_ok is not True:
        from .translation_reference_db import setup_components
        commands.extend(setup_components(root))
    return commands
