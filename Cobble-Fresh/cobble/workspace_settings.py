"""Locally persisted, user-selected workspace and tool paths; never model-editable."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

SETTINGS='workspace-settings.json'
KEYS={'workspace','compiler','windows_cross_compiler','ffmpeg','ffprobe','nsis','go','dotnet'}


def read_settings(root):
    file=Path(root)/SETTINGS
    if not file.exists():
        return {}
    if file.is_symlink() or file.stat().st_size>16384:
        raise ValueError('Cobble workspace settings must be an ordinary small local file')
    data=json.loads(file.read_bytes())
    if type(data) is not dict or set(data)-KEYS:
        raise ValueError('Unrecognized workspace settings')
    for value in data.values():
        if not isinstance(value,str) or not Path(value).is_absolute():
            raise ValueError('Saved workspace settings require absolute paths')
    return data


def save_selected(root,field,selected):
    if field not in KEYS:
        raise ValueError('Unknown setting')
    home=Path(root)
    home.mkdir(parents=True,exist_ok=True)
    current=read_settings(home)
    if selected is None:
        current.pop(field,None)
    else:
        path=Path(selected).resolve(strict=True)
        if (field=='workspace' and not path.is_dir()) or (field!='workspace' and not path.is_file()):
            raise ValueError('Selected item has the wrong type')
        if field!='workspace' and os.name!='nt' and not os.access(path,os.X_OK):
            raise ValueError('Selected compiler is not executable')
        current[field]=str(path)
    with NamedTemporaryFile(prefix='.cobble-settings-',suffix='.json',dir=home,delete=False) as f:
        temp=Path(f.name)
        f.write(json.dumps(current,sort_keys=True).encode())
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp,home/SETTINGS)
    finally:
        temp.unlink(missing_ok=True)
    return current


def effective(root,*,workspace=None,compiler=None,windows_cross_compiler=None,ffmpeg=None,ffprobe=None,nsis=None,go=None,dotnet=None,
              installed_root=None):
    saved=read_settings(root)
    defaults={}
    if installed_root is not None:
        install=Path(installed_root).resolve(strict=True)
        if not (install/'Cobble.pyz').is_file() or not (install/'Launch-Cobble.cmd').is_file():
            raise ValueError('Fresh-install defaults must come from a Cobble installation')
        if workspace is None and 'workspace' not in saved:
            fresh=install/'workspace'
            if fresh.is_symlink() or (fresh.exists() and not fresh.is_dir()):
                raise ValueError('The fresh Cobble workspace must be a directory in the installation')
            fresh.mkdir(exist_ok=True)
            defaults['workspace']=fresh
        built_in=install/'toolchain'/'zig.exe'
        if built_in.is_file() and not built_in.is_symlink() and not built_in.parent.is_symlink():
            defaults['compiler']=built_in
        packaging=install/'toolchain'/'nsis'/'makensis.exe'
        if (packaging.is_file() and not packaging.is_symlink() and not packaging.parent.is_symlink()
                and not packaging.parent.parent.is_symlink()):
            defaults['nsis']=packaging
    return {k:(given if given is not None else Path(saved[k]) if k in saved else defaults.get(k))
            for k,given in (('workspace',workspace),('compiler',compiler),
                            ('windows_cross_compiler',windows_cross_compiler),('ffmpeg',ffmpeg),('ffprobe',ffprobe),('nsis',nsis),('go',go),('dotnet',dotnet))}
