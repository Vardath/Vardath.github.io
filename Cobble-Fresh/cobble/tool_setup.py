"""Explicit, pinned Windows video-tool setup with no archive directory extraction."""
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from urllib.request import Request, urlopen
from zipfile import ZipFile

FFMPEG_VERSION='8.0.1'
FFMPEG_URL='https://github.com/GyanD/codexffmpeg/releases/download/8.0.1/ffmpeg-8.0.1-full_build.zip'
FFMPEG_SHA256='467cde100a47ed4b03a897988aeb4a296890c1e2b2d2864204657d002bc5fb90'
ARCHIVE_PREFIX='ffmpeg-8.0.1-full_build/bin/'
NAMES=('ffmpeg.exe','ffprobe.exe')
ARCHIVE_LIMIT=350*1024**2
BINARY_LIMIT=220*1024**2


def _write_limited(source,path,limit):
    checksum=sha256()
    total=0
    with path.open('xb') as out:
        for block in iter(lambda:source.read(1024**2),b''):
            total+=len(block)
            if total>limit:
                raise ValueError('Video tool download exceeds its expected size range')
            checksum.update(block)
            out.write(block)
    return checksum.hexdigest(),total


def _download(url):
    request=Request(url,headers={'User-Agent':'Cobble-video-tool-setup'})
    return urlopen(request,timeout=45)


def installed_video_tools(root):
    target=Path(root)/'tools'/('ffmpeg-'+FFMPEG_VERSION)
    try:
        if target.parent.is_symlink() or target.is_symlink():
            return {}
        marker=target/'verified.json'
        if marker.is_symlink() or marker.stat().st_size>4096:
            return {}
        proof=json.loads(marker.read_bytes())
        if proof['archive_sha256']!=FFMPEG_SHA256:
            return {}
        result={}
        for name in NAMES:
            path=target/name
            if path.is_symlink() or not path.is_file() or path.stat().st_size!=proof['sizes'][name]:
                return {}
            result[name[:-4]]=path.resolve()
        return result
    except (OSError,ValueError,TypeError,KeyError):
        return {}


def install_video_tools(root,download=None):
    root=Path(root).resolve()
    tools=root/'tools'
    if tools.is_symlink():
        raise ValueError('Cobble tools directory cannot be a symbolic link')
    tools.mkdir(parents=True,exist_ok=True)
    if prepared:=installed_video_tools(root):
        return prepared
    destination=tools/('ffmpeg-'+FFMPEG_VERSION)
    if destination.exists() or destination.is_symlink():
        raise ValueError('An unverified tool directory exists. No files were changed.')
    with tempfile.TemporaryDirectory(prefix='.ffmpeg-download-',dir=tools) as folder:
        stage=Path(folder)
        archive=stage/'ffmpeg.zip'
        with (download or _download)(FFMPEG_URL) as source:
            actual,_=_write_limited(source,archive,ARCHIVE_LIMIT)
        if actual!=FFMPEG_SHA256:
            raise ValueError('Downloaded video tools did not match the pinned SHA-256')
        sizes={}
        with ZipFile(archive) as bundle:
            for name in NAMES:
                exact=ARCHIVE_PREFIX+name
                if bundle.namelist().count(exact)!=1:
                    raise ValueError('The video bundle does not contain each exact Windows tool once')
                with bundle.open(exact) as entry:
                    _,sizes[name]=_write_limited(entry,stage/name,BINARY_LIMIT)
                if not sizes[name]:
                    raise ValueError('An extracted video tool is empty')
        verified=stage/'verified.json'
        verified.write_text(json.dumps({'archive_sha256':actual,'sizes':sizes}),encoding='utf-8')
        destination.mkdir(exist_ok=False)
        # A second process cannot overwrite a first installation. The receipt is linked last.
        placed=[]
        try:
            for name in (*NAMES,verified.name):
                final=destination/name
                os.link(stage/name,final)
                placed.append(final)
        except OSError:
            for output in reversed(placed):
                output.unlink()
            destination.rmdir()
            raise
    result=installed_video_tools(root)
    if not result:
        raise OSError('Installed video tools could not be reopened')
    return result
