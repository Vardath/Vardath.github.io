"""Import UTF-8 long-form project specifications without filling a Tk text widget.

Files are user-selected and read only. Their fingerprint is checked again at
submission, and the exact text is stored in the durable conversation request.
The import preview is never substituted for original requirements.
"""
from __future__ import annotations
from pathlib import Path
import hashlib
from .specification_library import MAX_STORED_REQUEST_CHARS

# UTF-8 requires at most four bytes per codepoint. This is not an inference cap.
MAX_SPEC_SOURCE_BYTES = MAX_STORED_REQUEST_CHARS * 4
SPEC_FORMATS = frozenset({'.txt','.md','.rst','.json','.yaml','.yml'})


def read_specification_file(path: str | Path) -> str:
    p=Path(path).expanduser().resolve(strict=True)
    if not p.is_file():
        raise ValueError('Specification source must be an existing regular file')
    if p.suffix.lower() not in SPEC_FORMATS:
        raise ValueError('Import only user-authored text formats (TXT, MD, RST, JSON, YAML)')
    before=p.stat()
    size=before.st_size
    if size<1 or size>MAX_SPEC_SOURCE_BYTES:
        raise ValueError('Specification exceeds supported local file size')
    # UTF-8-sig accepts ordinary UTF-8 and an optional BOM. Other encodings
    # need explicit conversion; replacement characters are not acceptable.
    from .action_guards import confirm_open_file
    with p.open('rb') as handle:
        message='Specification changed while being read; please retry.'
        opened=confirm_open_file(p,handle,before,message)
        data=handle.read(size+1)
        confirm_open_file(p,handle,before,message,expected=opened)
        if len(data)!=size:
            raise ValueError('Specification changed while being read; please retry.')
    content=data.decode('utf-8-sig')
    if not content.strip() or len(content)>MAX_STORED_REQUEST_CHARS:
        raise ValueError('Specification is empty or exceeds the local storage safety ceiling')
    return content


def imported_source(path: str | Path) -> dict:
    content=read_specification_file(path)
    return {'path':str(Path(path).resolve(strict=True)),
            'sha256':hashlib.sha256(content.encode('utf-8')).hexdigest(),
            'characters':len(content)}


def resolve_import(source: dict, additional: str='') -> str:
    """Fail closed when a selected file changes; never use a stale preview."""
    content=read_specification_file(source['path'])
    if len(content)!=source['characters'] or hashlib.sha256(content.encode()).hexdigest()!=source['sha256']:
        raise ValueError('Imported specification file changed since selection; reimport it')
    if additional.strip():
        return content + '\n\nADDITIONAL USER INSTRUCTIONS (entered after importing):\n' + additional.strip()
    return content


# Only the message typed by the owner can select a destination. Never scan the
# document for a work order, output path, or permission to run tools.
def document_build_order(message: str) -> tuple[str, str] | None:
    import re
    from .semantic_work import folder_reply
    if len(message)>600 or '\n' in message or '\r' in message:return None
    name=r'(?:"([^"]+)"|`([^`]+)`|([^,;]+?))'
    lead=r'(?:please\s+)?(?:read|use)\s+'+name
    command=r'\s*(?:[,;]\s*(?:then\s+)?|\s+(?:and\s+)?then\s+|\s+and\s+)(?:build|create|implement|develop|make)\s+(?:it|the (?:app|game|project))\s+(?:in|under|at)\s+(.+)'
    match=re.fullmatch(lead+command,message.strip(),re.IGNORECASE)
    if not match:return None
    filename=next(s for s in match.groups()[:3] if s is not None).strip()
    if filename.casefold() in {'the attachment','the attached file','the attached specification','the attached document'}:
        filename=''
    elif ('/' in filename or '\\' in filename or ':' in filename or
          Path(filename).suffix.casefold() not in SPEC_FORMATS):
        return None
    raw_target=match[4].strip()
    # Require an exact path, with no unsupplied clauses or drive-relative form.
    if any(c in raw_target for c in '?;,') or (raw_target[0] in '"`' and raw_target[-1]!=raw_target[0]) or (raw_target[0] not in '"`' and any(c.isspace() for c in raw_target)):
        return None
    target=folder_reply(raw_target)
    return (filename,target) if target else None


def attachment_presence(message: str) -> bool:
    import re
    value=' '.join(message.casefold().replace('’',"'").split()).rstrip('?.!')
    return bool(re.fullmatch(
        r"(?:i (?:just )?(?:attached|uploaded) (?:a|the) (?:file|document)[,;]? )?"
        r"(?:do|can) you see (?:it|my attachment|the attachment|the (?:attached|uploaded) (?:file|document))",
        value))


def document_build_brief(order, paths, owner_message):
    name,target=order
    matches=[Path(p) for p in paths if not name or Path(p).name.casefold()==name.casefold()]
    if len(paths)!=1 or len(matches)!=1:
        raise ValueError('Attach the named UTF-8 specification by itself so the complete brief can be indexed.')
    source=matches[0]
    original=read_specification_file(source)
    prefix=(owner_message+
            '\n\nATTACHED PROJECT SPECIFICATION (exact UTF-8 text follows): '+source.name+'\n\n')
    # Reserve space for the durable direct-source scope suffix, never truncate.
    if len(prefix)+len(original)+512>MAX_STORED_REQUEST_CHARS:
        raise ValueError('Specification plus route metadata exceeds the local storage ceiling.')
    return target,prefix+original
