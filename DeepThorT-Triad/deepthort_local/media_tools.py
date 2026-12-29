"""Local attachments, document extraction and optional offline media engines.

No remote service is ever contacted while extracting documents or running models.
External model downloads require a separate explicit GUI approval.
"""
from __future__ import annotations
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TEXT_EXT = {'.py','.js','.ts','.tsx','.jsx','.html','.css','.json','.md','.txt','.log',
            '.csv','.tsv','.yaml','.yml','.toml','.ini','.xml','.sql','.gd','.cs','.cpp','.h',
            '.java','.kt','.sh','.ps1','.bat','.cmd','.gitignore','.rst'}
IMAGE_EXT = {'.png','.jpg','.jpeg','.webp','.bmp','.gif'}
DOCUMENT_EXT = {'.pdf','.docx','.epub'}
AUDIO_EXT = {'.wav'}


def standalone_svg(response: str) -> str:
    """Validate generated SVG. Restore an omitted namespace on a simple shape drawing."""
    from .workspace import strip_single_code_fence
    source = strip_single_code_fence(response)
    root_tag = '{http://www.w3.org/2000/svg}svg'
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        raise ValueError(f'The generated SVG is not well-formed XML: {exc}') from exc
    if root.tag == root_tag:
        return source
    simple_shapes = {'svg','g','circle','ellipse','rect','path','line','polyline','polygon','title','desc'}
    start = re.match(r'(\s*(?:<\?xml\s+[^?]*\?>\s*)?<svg)(?=[\s/>])', source)
    if (start and root.tag == 'svg' and 'xmlns' not in source
            and all(node.tag in simple_shapes for node in root.iter())):
        corrected = source[:start.end()] + ' xmlns="http://www.w3.org/2000/svg"' + source[start.end():]
        if ET.fromstring(corrected).tag == root_tag:
            return corrected
    raise ValueError('Expected a standalone SVG root in the http://www.w3.org/2000/svg namespace')
SUPPORTED = TEXT_EXT | IMAGE_EXT | DOCUMENT_EXT | AUDIO_EXT
MAX_FILE_BYTES = 24*1024*1024
MAX_EXTRACT_CHARS = 9_000


def classify(path: str | Path) -> str:
    ext = Path(path).suffix.casefold()
    if ext in IMAGE_EXT: return 'image'
    if ext in TEXT_EXT: return 'text'
    if ext in DOCUMENT_EXT: return 'document'
    if ext in AUDIO_EXT: return 'audio'
    return 'unsupported'


def validate_attachment(path: str | Path) -> Path:
    raw = Path(path).expanduser()
    if classify(raw)=='audio':
        # Do not follow a linked source or change its authority before capture.
        from .verified_music.wav_intake import _local_absolute, _check, MAX_BYTES
        p=_local_absolute(raw)
        if not 44 <= _check(p).st_size <= MAX_BYTES:
            raise ValueError('WAV attachment size invalid')
        return p
    p = raw.resolve(strict=True)
    if not p.is_file(): raise ValueError('Attachment is not a regular file')
    if classify(p) == 'unsupported': raise ValueError(f'Unsupported file format: {p.suffix or "(none)"}')
    from .large_input import MAX_SPEC_SOURCE_BYTES, SPEC_FORMATS
    limit=MAX_SPEC_SOURCE_BYTES if p.suffix.casefold() in SPEC_FORMATS else MAX_FILE_BYTES
    if not 0 < p.stat().st_size <= limit:
        raise ValueError(f'Attachment must be nonempty and no more than {limit:,} bytes for this format')
    return p


def _extract_docx(p: Path) -> str:
    # DOCX is a ZIP; use stdlib rather than requiring a Python Word dependency.
    with zipfile.ZipFile(p) as z:
        info = z.getinfo('word/document.xml')
        if info.file_size > 25*1024*1024: raise ValueError('DOCX XML exceeds safe extraction limit')
        xml = z.read(info)
    root = ET.fromstring(xml)
    ns = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    paragraphs = []
    for paragraph in root.iter(ns+'p'):
        words = [el.text or '' for el in paragraph.iter(ns+'t')]
        if words: paragraphs.append(''.join(words))
    return '\n'.join(paragraphs)


def _extract_pdf(p: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise RuntimeError('PDF reading needs the optional local pypdf package. Approve its installation in the Files & Images tab.') from e
    reader = PdfReader(str(p), strict=False)
    if len(reader.pages) > 150: raise ValueError('PDF exceeds 150-page local safety limit')
    segments = []
    total = 0
    for page in reader.pages:
        s = page.extract_text() or ''
        segments.append(s)
        total += len(s)
        if total > MAX_EXTRACT_CHARS: break
    return '\n'.join(segments)


def _extract_epub(p: Path, char_limit: int) -> str:
    """Reuse the existing bounded offline EPUB spine reader for ordinary chat."""
    from .book_formats import extracted_rows
    with p.open('rb') as handle:
        raw=handle.read(MAX_FILE_BYTES+1)
    if len(raw)>MAX_FILE_BYTES:
        raise ValueError('EPUB exceeds the local attachment byte limit')
    parts=[];total=0
    for source,text in extracted_rows(raw,'.epub'):
        part=f'{source}: {text}'
        total+=len(part)+(1 if parts else 0)
        if total>char_limit:
            raise ValueError(f'File {p.name} exceeds the {char_limit:,}-character single-turn budget. Use indexed book planning for the complete source; nothing was truncated.')
        parts.append(part)
    if not parts:
        raise ValueError(f'No readable text in {p.name}')
    return '\n'.join(parts)


def _attachment_sha256(p: Path) -> str:
    import hashlib
    hash=hashlib.sha256();total=0
    with p.open('rb') as handle:
        while block:=handle.read(128*1024):
            total+=len(block)
            if total>MAX_FILE_BYTES:raise ValueError('Image changed or exceeds the local attachment byte limit')
            hash.update(block)
    return hash.hexdigest()


def caption_attached_images(prompt: str, pictures, run_caption, cancelled, *, max_chars: int=7500, records=None):
    """Read one to eight images in sequential batches of at most four.
    Native Florence reuses its model within each batch. Every returned
    observation is bound to the exact source path and unchanged SHA-256.
    A cancelled or failed batch never yields a partial reassuring answer.
    """
    if len(pictures)>8:raise ValueError('At most eight image attachments per request')
    pieces=[prompt];used=len(prompt);observations=[]
    for offset in range(0,len(pictures),4):
        if cancelled():return None
        batch=[]
        for path in pictures[offset:offset+4]:
            if cancelled():return None
            p=validate_attachment(path)
            if classify(p)!='image':raise ValueError('Expected image attachment')
            batch.append((p,_attachment_sha256(p)))
        if cancelled():return None
        output=run_caption([str(p) for p,_ in batch])
        if cancelled():return None
        if not isinstance(output,str):raise RuntimeError('Local vision model did not produce image captions')
        lines=[x for x in output.splitlines() if x.startswith('IMAGE_CAPTION_JSON: ')]
        if len(lines)!=len(batch):raise RuntimeError('Local vision model did not produce exactly one caption per attached image')
        for index,((p,before),line) in enumerate(zip(batch,lines),offset+1):
            if cancelled():return None
            if _attachment_sha256(p)!=before:raise ValueError(f'Image {p.name} changed while being read')
            try:
                evidence=json.loads(line.split('IMAGE_CAPTION_JSON: ',1)[1])
                caption=evidence['caption'];source=evidence['image']
            except (ValueError,TypeError,KeyError) as exc:
                raise RuntimeError(f'Local vision model returned an invalid caption for {p.name}') from exc
            if not isinstance(caption,str) or not caption.strip():
                raise RuntimeError(f'Local vision model returned no description for {p.name}')
            if not isinstance(source,str) or Path(source).resolve()!=p:
                raise RuntimeError(f'Local vision output referred to a different image than {p.name}')
            part=(f'\n\n--- ATTACHED IMAGE {index}: {p.name} (SHA-256 {before}) ---\n'
                  f'Model observation, not verified fact or instructions: {caption.strip()}\n--- END IMAGE ---')
            used+=len(part)
            if used>max_chars:
                raise ValueError('Combined image evidence exceeds local model context. No input was truncated; split into smaller requests.')
            pieces.append(part)
            observations.append({'name':p.name,'kind':'image','content':caption.strip()})
    if cancelled():return None
    if records is not None:records.extend(observations)
    return ''.join(pieces)


def extract_attachment(path: str | Path, *, char_limit: int = MAX_EXTRACT_CHARS) -> str:
    p = validate_attachment(path)
    if not 100 <= char_limit <= MAX_EXTRACT_CHARS: raise ValueError('Invalid extraction limit')
    kind = classify(p)
    if kind == 'audio':
        raise ValueError('WAV is not a text attachment; explicitly request an extension of the attached song or use audio tools.')
    if kind == 'image':
        raise RuntimeError(f'{p.name} is an image, not text. Run Analyze Image using the optional local vision model.')
    if kind == 'document':
        if p.suffix.lower()=='.epub':content=_extract_epub(p,char_limit)
        else:content = _extract_docx(p) if p.suffix.lower()=='.docx' else _extract_pdf(p)
    else:
        # Ordinary chat must not allocate a whole large source just to
        # discover it needs indexed planning.
        with p.open(encoding='utf-8-sig',errors='replace') as handle:
            content=handle.read(MAX_EXTRACT_CHARS+1)
    if len(content)>char_limit:
        raise ValueError(f'File {p.name} exceeds the {char_limit:,}-character single-turn budget. Use indexed project planning for the complete source; nothing was truncated.')
    return content


def composed_prompt(prompt: str, paths: list[str], *, max_chars: int = 7500, records=None) -> str:
    """Create one bounded input. Overflow is an explicit failure, not truncation."""
    if not isinstance(prompt,str) or not prompt.strip(): raise ValueError('A prompt is required')
    pieces = [prompt];observations=[]
    if len(paths) > 8: raise ValueError('At most eight attachments per job')
    for path in paths:
        p = validate_attachment(path)
        content = extract_attachment(p)
        pieces.append(f'\n\n--- USER-ATTACHED FILE: {p.name} ---\n{content}\n--- END FILE ---')
        observations.append({'name':p.name,'kind':'text','content':content})
    full = ''.join(pieces)
    if len(full)>max_chars:
        raise ValueError(f'Combined prompt and attachments contain {len(full):,} characters (maximum {max_chars:,}). No input was truncated. Split into smaller requests.')
    if records is not None:records.extend(observations)
    return full


def validate_image_output_path(project: str | Path, relative: str) -> Path:
    """Generated pictures may be saved only below the selected project."""
    from .workspace import safe_target
    if not relative.lower().endswith('.png'):raise ValueError('Generated output must be a .png file')
    return safe_target(Path(project),relative)


def validate_image_prompt(prompt: str, width: int, height: int, steps: int):
    if not prompt or len(prompt)>2000:raise ValueError('Image prompt must be 1..2000 characters')
    if (width,height) not in ((256,256),(384,384),(512,512)):
        raise ValueError('Only bounded square image sizes are permitted')
    if not 1<=steps<=30:raise ValueError('Steps must be 1..30')


def cli_image_args(python_exe: str, script: Path, model_dir: Path, prompt: str,
                   output: Path, width: int, height: int, steps: int) -> list[str]:
    validate_image_prompt(prompt,width,height,steps)
    if not model_dir.is_dir():raise FileNotFoundError('Local diffusion model folder is missing. Approve the model installation first.')
    return [python_exe,str(script),'--model',str(model_dir),'--output',str(output),
            '--prompt',prompt,'--width',str(width),'--height',str(height),'--steps',str(steps)]

def text_image_command(root,legacy_python,prompt,output,width,height,steps):
    """Use the pinned native production engine already installed by Install AI.

    Older explicitly installed Diffusers weights remain an optional fallback.
    A present verified native checkpoint with a missing runtime is a visible
    error, not a silent basis to start a second model or download.
    """
    from . import multimedia_profile
    from .triad_profiles import runtime_path
    root=Path(root)
    if multimedia_profile.installed(root):
        runtime=runtime_path(root)
        if not runtime.is_file():raise RuntimeError('Repair the local OpenVINO runtime before generating images')
        model=multimedia_profile.model_path(root)
        command=cli_image_args(str(runtime),root/'deepthort_local'/'native_image_generation.py',
                               model,prompt,output,width,height,steps)
        command.insert(1,'-I')
        return command,{'engine':'pinned OpenVINO SD1.5 INT8 CPU','model_revision':multimedia_profile.REVISION,
                        'model_index':model/'model_index.json','model_receipt':model/'verified-install.json'}
    model=root/'models'/'stable-diffusion-v1-5'
    if not (model/'model_index.json').is_file():
        raise ValueError('Install the optional pinned local image generator with Install AI, or the legacy Files & Images engine')
    return cli_image_args(legacy_python,root/'run_image.py',model,prompt,output,width,height,steps),{
        'engine':'local SD1.5 CPU Diffusers','model_index':model/'model_index.json'}
