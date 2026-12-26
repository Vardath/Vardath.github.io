"""Copy only verified original phrase artifacts to separate resumable output.

No links, no original writes, no re-rendering, no fake native approval records.
The extension job owns its own source-bound scope and owner lock.
"""
from __future__ import annotations
from pathlib import Path
import shutil,tempfile
from .source_binding import hash_file,safe

def _files(phrase):
    files={'receipt.json':phrase['receipt_sha256'],'section.mid':phrase['section.mid'],**phrase['audio']}
    for n in ('vocal.mid','vocal-score.json'):
        if n in phrase:files[n]=phrase[n]
    return files

def _verify(folder, expected):
    safe(folder,directory=True)
    if set(x.name for x in folder.iterdir())!=set(expected):raise ValueError('Retained original phrase inventory differs')
    for n,h in expected.items():
        if hash_file(folder/n)!=h:raise ValueError('Retained original phrase bytes differ')


def copy_verified_prefix(original_root, extension_root, evidence, *, cancelled, stage):
    original_root=Path(original_root);extension_root=Path(extension_root)
    safe(original_root,directory=True);safe(extension_root,directory=True)
    a,b=original_root.resolve(),extension_root.resolve()
    if a==b or a in b.parents or b in a.parents:raise ValueError('Extension must use a separate version directory')
    if evidence.get('semantic_musical_audit_verified') is not True:raise ValueError('Original source is not fully verified')
    copied=[]
    for i,phrase in enumerate(evidence['phrases'],1):
        if cancelled():raise ValueError('Extension cancelled; retained verified prefix stages remain')
        if phrase.get('index')!=i:raise ValueError('Original source phrase positions differ')
        name=f'phrase-{i:04d}';src=original_root/name;dst=extension_root/name
        expected=_files(phrase);_verify(src,expected)
        if dst.exists() or dst.is_symlink():
            _verify(dst,expected)
        else:
            stage('Preserve original phrase '+str(i))
            # One bounded phrase at a time, independently verified before
            # atomic publish. A killed copy cannot appear as a completed phase.
            with tempfile.TemporaryDirectory(prefix='.retain-',dir=extension_root) as t:
                staged=Path(t)/'phrase';staged.mkdir()
                for n,h in expected.items():
                    if cancelled():raise ValueError('Extension cancelled')
                    shutil.copyfile(src/n,staged/n,follow_symlinks=False)
                    if hash_file(staged/n)!=h or hash_file(src/n)!=h:raise ValueError('Original phrase changed during copy')
                _verify(staged,expected)
                if cancelled() or dst.exists() or dst.is_symlink():raise ValueError('Extension cancelled or phrase appeared')
                staged.rename(dst)
        copied.append(name)
    return copied
