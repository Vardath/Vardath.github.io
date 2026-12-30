"""Explicit approved installation of fixed local translation capability.

No arbitrary model URL, executable, credentials, or account access.
"""
from __future__ import annotations
from pathlib import Path
import json,re,sys,tempfile,threading,time
from .translation_specialist import PACKS
from . import translation_multilingual as broad
from . import translation_indic as indic
from . import translation_modern_morphology as grammar
from . import translation_neural as neural
from . import translation_reference_db as reference
from . import translation_reference_full as full_reference

def intent(prompt):
    if not isinstance(prompt,str) or len(prompt)>160 or '\n' in prompt or '\r' in prompt:return None
    raw=prompt.strip().casefold()
    if raw.endswith('?') or raw.startswith(('"',"'",chr(96))):return None
    raw=raw.rstrip('.!')
    if full_reference.spec() and (raw=='/action install_translation_reference_full' or re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:the |a )?full (?:translation reference library|translation reference database)',raw)):return full_reference.PACK
    if raw=='/action install_translation_reference' or re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:the |a )?(?:translation reference library|translation reference database)',raw):return reference.PACK
    if raw=='/action install_translation_multilingual' or re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:the |a )?(?:multilingual translation pack|translation pack multilingual)',raw):return broad.PACK
    if raw=='/action install_translation_indic' or re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:the |an? )?indic translation pack',raw):return indic.PACK
    if raw=='/action install_translation_morphology' or re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:the |a )?(?:modern morphology|translation morphology|translation grammar) pack',raw):return grammar.PACK
    for pair in neural.PACKS:
        if raw=='/action install_translation_'+pair or re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:the |a )?'+('hy-mt3' if pair=='hymt3' else 'translategemma')+r' (?:translation pack|translator)',raw):return pair
    for pair,row in PACKS.items():
        if raw=='/action install_translation_'+pair.replace('-','_'):return pair
        if re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:an? |the )?translation pack '+re.escape(pair),raw):return pair
        source=re.escape(row['source'].casefold());target=re.escape(row['target'].casefold())
        if re.fullmatch(r'(?:cobble[, ]+)?(?:please )?install (?:an? |the )?'+source+r'[ -](?:to[ -])?'+target+r' translation pack',raw):return pair
    return None

LID_NOTICE=(' Includes the pinned offline GlotLID v4 language identifier (approximately 782 MB once, '
            '2,581 language/script labels; Apache 2.0 plus notices). It identifies source languages, not translation accuracy. '
            'Verified local files are reused; no source texts are transmitted.')

def approval_text(pair):
    if pair==full_reference.PACK:return f"Install the full structured multilingual Wiktionary extracts and linked Tatoeba sentence corpus? About {full_reference.install_receipt(False)['bytes']/1e9:.2f} GB compressed sources plus much larger SQLite indexes. Import can take hours and resumes from saved batches. Varying language/field coverage; CC BY-SA / GFDL attribution retained. No translation text is sent online, no payment. Proceed?"
    if pair==reference.PACK:
        from .translation_reference_classical import sources
        from .translation_reference_panlex import sources as panlex_sources
        panlex=panlex_sources();panlex_gb=sum(v[0] for v in panlex.values())/1e9
        editions=[v for v in sources().values() if v["format"]=="dbnary-ontolex"]
        archive_count=sum(len(v["files"]) for v in editions)
        compressed=sum(f["bytes"] for v in editions for f in v["files"].values())/1e9
        disk=sum(v.get("index_bytes_estimate",0) for v in editions)/1e9
        return (f"Install the offline linguistic reference collection? Includes {len(reference.packs())} dictionary packs; complete FreeDict, "
                f"DBnary ({len(editions)} editions, {archive_count} source archives, {compressed:.2f} GB compressed), grammar, morphology, phonology, "
                f"etymology, thesaurus, and parallel corpora. PanLex adds {len(panlex):,} compressed source archives ({panlex_gb:.2f} GB). "
                f"The DBnary indexes alone need an estimated {disk:.1f} GB of additional storage before reuse; "
                "other data and indexes need additional space. Import is resumable. The full multilingual Wiktionary and name archives are also part of normal AI setup. "
                "Coverage varies by language. Source-specific licences and attribution are retained. No translation text is sent online and no payment. Proceed?")
    if pair in neural.PACKS:
        row=neural.MANIFEST[pair];size=sum(f['size'] for f in row['files'].values())
        msg=f"Install optional {row['repo']}? Approximately {size/10**9:.2f} GB model download plus pinned CPU dependencies. Local inference only; telemetry disabled, no subscription. Official model: https://huggingface.co/{row['repo']}\nLicence: {row['license']}."
        if row['gated']:
            msg+="\nYou must personally accept Google's terms on the official page and authenticate to Hugging Face before downloading. Cobble will not accept terms on your behalf. Read https://gemma.ai/resources/terms/ and https://gemma.ai/resources/prohibited-use/. Use your own Hugging Face read access after accepting; see TRANSLATION_NEURAL.md for sign-in instructions."
        return msg+LID_NOTICE+'\nProceed with this exact optional installation?'

    if pair==grammar.PACK:return f"Install the pinned MIT English, German, Norwegian Bokmål, Ukrainian and Mandarin Chinese source-grammar models plus Apache-2.0 Japanese Janome (with MeCab-IPADIC notices), Spanish GPL-3.0, French LGPL-LR, and Portuguese CC BY-SA 4.0 source-grammar data? Official separate model data downloads retain their license and attribution files; no model weights are bundled with Cobble. Approximately {grammar.TOTAL_ARCHIVES//1_000_000+1} MB download and {grammar.TOTAL_BYTES//1_000_000+1} MB installed data. Includes approximately 4 MB of pinned Chinese tokenization and pronunciation dependencies plus 20 MB Japanese dictionary/tokenizer download. Uses the existing spaCy intelligence runtime locally; no source text uploaded. Advisory linguistic evidence, not a translation-quality guarantee. Manifest SHA-256: {grammar.MANIFEST_SHA256}. Proceed?"
    if pair==indic.PACK:return f"Install the pinned MIT IndicTrans2 model pair and isolated dependencies? Approximately 450 MB of model data; hash-verified, local CPU translation, no customer text is sent online. Manifest SHA-256: {indic.MANIFEST_SHA256}."+LID_NOTICE+' Proceed?'
    if pair==broad.PACK:
        return (f'Install the pinned MADLAD-400 multilingual translation model?\n\nPublisher: {broad.REPO}\nRevision: {broad.REVISION}\nData manifest SHA-256: {broad.MANIFEST_SHA256}\nLicense: {broad.LICENSE}\nApproximately 3 GB of verified model data will download once. Local CPU inference; no customer text is sent online, no new subscription or charge. Existing verified data is reused.'+LID_NOTICE+'\n\nProceed?')
    row=PACKS[pair]
    return (f"Install {row['source']} to {row['target']} translation pack?\n\n"
        f"Publisher archive: {row['url']}\nSHA-256: {row['archive_sha256']}\n"
        f"Data license: {row['license']}\n"
        f"Downloads the reviewed archive (under 320 MB) and pinned conversion packages; the converted pack is approximately {sum(f['bytes'] for f in row['files'].values())//1_000_000+1} MB. "
        "Uses Cobble's existing capped native runtime. No user text is uploaded, no new subscription or charge is required. "
        "Existing valid packs are reused."+LID_NOTICE+"\n\nProceed with this exact pack?")

class InstallHandle:
    def __init__(self):
        self.cancelled=threading.Event();self.pid=None;self._code=None
    def poll(self):return self._code
    def terminate(self):self.cancelled.set()
    def finish(self,code):self._code=code

def checked_receipt(pair,row):
    if pair==full_reference.PACK:
        if not isinstance(row,dict) or type(row.get("downloaded")) is not bool or row!=full_reference.install_receipt(row["downloaded"]):raise ValueError("Full reference install receipt mismatch")
        return row
    if pair==reference.PACK:
        if not isinstance(row,dict) or type(row.get("downloaded")) is not bool or row!=reference.install_receipt(row["downloaded"]):raise ValueError("Reference install receipt mismatch")
        return row
    if pair in neural.PACKS:
        if not isinstance(row,dict) or type(row.get('downloaded')) is not bool or row!=neural.install_receipt(pair,row['downloaded']):raise ValueError('Neural install receipt mismatch')
        return row

    if pair==grammar.PACK:
        if not isinstance(row,dict) or type(row.get('downloaded')) is not bool or row!=grammar.install_receipt(row['downloaded']):raise ValueError('Morphology install receipt mismatch')
        return row
    if pair==indic.PACK:
        if not isinstance(row,dict) or type(row.get('downloaded')) is not bool or row!=indic.install_receipt(row['downloaded']):raise ValueError('Indic install receipt mismatch')
        return row
    if pair==broad.PACK:
        if not isinstance(row,dict) or type(row.get('downloaded')) is not bool or row!=broad.install_receipt(row['downloaded']):raise ValueError('Multilingual install receipt mismatch')
        return row
    expected=PACKS[pair]
    if (not isinstance(row,dict) or set(row)!={'pair','archive_sha256','model_sha256','license','downloaded'}
            or row['pair']!=pair or row['archive_sha256']!=expected['archive_sha256']
            or row['model_sha256']!=expected['files']['model.bin']['sha256']
            or row['license']!=expected['license'] or type(row['downloaded']) is not bool):
        raise ValueError('Specialist install receipt mismatch')
    return row

INSTALL_STAGES=frozenset(('resource_admission','installation_lock','existing_pack_verification',
                         'runtime_compatibility','pinned_dependencies','storage_and_safety',
                         'publisher_archive','publisher_model_data','native_conversion','native_conversion_dependency',
                         'native_conversion_config_json','native_conversion_model_bin','native_conversion_shared_vocabulary_json',
                         'native_conversion_source_spm','native_conversion_target_spm','native_conversion_license',
                         'native_conversion_readme_md','completed'))


def installer_failure_stage(log):
    """Read the last known fixed installer stage, never raw subprocess text."""
    try:
        with Path(log).open('rb') as stream:
            stream.seek(max(0,stream.seek(0,2)-65536))
            lines=stream.read(65536).decode('utf-8',errors='replace').splitlines()
        for line in reversed(lines):
            if line.startswith('COBBLE_PACK_STAGE ') and line[18:] in INSTALL_STAGES:
                return line[18:]
    except OSError:pass
    return 'unknown'


def supervised(root,state,pair,handle,quitting):
    from .triad_job import child_server,verify_root_cap
    from .source_security import linked
    root=Path(root).resolve(strict=True);state=Path(state).absolute()
    if (pair not in PACKS and pair not in (broad.PACK,indic.PACK,grammar.PACK,*neural.PACKS,reference.PACK,*((full_reference.PACK,) if full_reference.spec() else ()))) or linked(state) or state.resolve(strict=True)!=state or state.parent!=root:raise ValueError('Unreviewed installation state')
    verify_root_cap(include_cpu=True)
    with tempfile.TemporaryDirectory(prefix='translation-install-',dir=state) as folder:
        log=Path(folder)/'install.log'
        if handle.cancelled.is_set() or quitting():raise InterruptedError('Installation cancelled')
        with child_server([sys.executable,'-E',str(root/'install_translation_specialist.py'),'--pair',pair],root,log) as (pid,alive):
            handle.pid=pid
            if not alive.member(pid):raise RuntimeError('Installer is outside its cleanup job')
            while alive():
                if handle.cancelled.is_set() or quitting():raise InterruptedError('Installation cancelled')
                if log.exists() and log.stat().st_size>2_000_000:raise ValueError('Installer output exceeded log bound')
                time.sleep(.2)
            if alive.code()!=0:
                stage=installer_failure_stage(log)
                raise RuntimeError('Approved installation failed at '+stage+' (exit '+str(alive.code())+')')
            if log.stat().st_size>2_000_000:raise ValueError('Installer output exceeded log bound')
            lines=log.read_text(encoding='utf8',errors='strict').strip().splitlines()
            if not lines:raise ValueError('Missing install receipt')
            row=checked_receipt(pair,json.loads(lines[-1]))
        # The nested job must have been closed successfully before success.
    return row

def start(ui,root,state,prompt,pair,*,approve=None,run=None):
    if intent(prompt)!=pair:raise ValueError('Exact fixed-pack request required')
    if ui.installing or (ui.install_process and ui.install_process.poll() is None):
        ui._direct_chat_notice(prompt,'An installation is already running. No second install was started.');return
    if approve is None:
        from tkinter import messagebox
        approve=lambda text:messagebox.askyesno('Review local translation pack',text,parent=ui)
    if not approve(approval_text(pair)):
        ui._direct_chat_notice(prompt,'Translation pack installation declined. No download or changes.');return
    ident=ui.conversations.submit(ui.current_chat,ui._project_key(),'chat',prompt)
    ui.conversations.change(ident,'running','Installing exact reviewed translation pack',allowed=('pending',))
    ui.input.delete('1.0','end');ui._clear_imported_specification();ui._reload_chat()
    handle=InstallHandle();ui.installing=True;ui.install_process=handle
    run=run or supervised
    def work():
        try:
            row=checked_receipt(pair,run(root,state,pair,handle,lambda:ui._quitting))
            label='full structured reference library' if pair==full_reference.PACK else 'multilingual reference library' if pair==reference.PACK else neural.MANIFEST[pair]['repo'] if pair in neural.PACKS else 'source morphology (English, German, Norwegian Bokmål, Ukrainian, Mandarin Chinese, Japanese)' if pair==grammar.PACK else 'IndicTrans2' if pair==indic.PACK else 'multilingual MADLAD-400' if pair==broad.PACK else f"{PACKS[pair]['source']} to {PACKS[pair]['target']}"
            answer=f"Verified {label} local translation pack: "+('installed.' if row['downloaded'] else 'already installed; no download needed.')+" The pack is available for model-selected local translation."
            handle.finish(0);ui.events.put(('translation_pack_reply',ident,answer,True,handle))
        except InterruptedError:
            handle.finish(1);ui.events.put(('translation_pack_reply',ident,'Installation cancelled. No completion was claimed; retry verifies any existing pack.',False,handle))
        except (OSError,RuntimeError,ValueError,TypeError,KeyError):
            handle.finish(1);ui.events.put(('translation_pack_reply',ident,('TranslateGemma installation did not verify. Check free space and your own official model access at https://huggingface.co/google/translategemma-4b-it. Accept the terms yourself and authenticate with Hugging Face, then retry.' if pair=='translategemma' else 'Translation pack installation did not complete or verify. Check the installed runtime, free space, and connectivity, then retry.'),False,handle))
    threading.Thread(target=work,daemon=True,name='CobbleTranslationPackInstaller').start()
    return handle

