"""Owner-selected foreground programs can reduce, never raise, Cobble’s CPU ceiling."""
import json
import ntpath
from pathlib import Path
from tempfile import NamedTemporaryFile
import os


def _key(path):
    return ntpath.normcase(ntpath.normpath(path))


def executable_keys(selected):
    keys=set()
    for game in selected:
        keys.add(_key(game))
        # The generated game opens its window in a private bundled runtime,
        # not in the system Python executable or any similarly named process.
        launch=Path(game)
        runtime=launch.parent/'runtime'/'python.exe'
        if launch.is_file() and runtime.is_file() and (launch.parent/'application.pyz').is_file():
            keys.add(_key(str(runtime)))
    return keys


def gaming_for(manual,foreground,selected):
    return manual or bool(foreground and _key(foreground) in executable_keys(selected))


def wanted_game_mode(manual,selected,current,observe=None):
    """Use exact configured executable paths; keep the cap if observation fails."""
    if manual:
        return True
    if not selected:
        return False
    if observe is None:
        from .windows_resources import selected_game_window
        observe=selected_game_window
    match=observe(executable_keys(selected))
    return current if match is None else match


def configured_games(root):
    path=Path(root)/'gaming-programs.json'
    if not path.exists():
        return ()
    if path.is_symlink() or path.stat().st_size>32768:
        raise ValueError('Gaming settings must be an ordinary small local file')
    names=json.loads(path.read_bytes())
    if (type(names) is not list or len(names)>64 or
            any(type(x) is not str or not ntpath.isabs(x) or not x.lower().endswith('.exe') for x in names)):
        raise ValueError('Gaming settings need exact local executable paths')
    return tuple(names)


def set_game(root,selected=None):
    root=Path(root)
    root.mkdir(exist_ok=True,parents=True)
    names=configured_games(root)
    if selected is None:
        updated=()
    else:
        exact=Path(selected).resolve(strict=True)
        if exact.suffix.casefold()!='.exe' or not exact.is_file():
            raise ValueError('Choose the exact game executable')
        if _key(str(exact)) in {_key(name) for name in names}:
            return names
        updated=(*names,str(exact))
    if len(updated)>64:
        raise ValueError('Clear out old gaming selections before adding more')
    with NamedTemporaryFile(prefix='gaming-',suffix='.json',dir=root,delete=False) as f:
        temp=Path(f.name)
        f.write(json.dumps(updated).encode())
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(temp,root/'gaming-programs.json')
    finally:
        temp.unlink(missing_ok=True)
    return updated
