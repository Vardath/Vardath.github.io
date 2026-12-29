"""Investigate and prepare one narrowly scoped repair to Cobble's own packaged source.

This release preparation never imports candidate code, changes a live install,
or starts a trial. The explicit trial approval and native smoke remain separate.
"""
import ast
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from .release_deploy import VERSION

UI='cobble/ui/chat_interface.py'
IDENTITY='cobble/build-info.json'
RGB=re.compile(r'#[0-9a-fA-F]{6}\Z')
TARGET=3.0
COLORS=('#6274a7','#7488bd','#8298ce','#94a8db')


def contrast(value,background):
    def luma(color):
        channels=[int(color[i:i+2],16)/255 for i in (1,3,5)]
        linear=[channel/12.92 if channel<=.04045 else ((channel+.055)/1.055)**2.4 for channel in channels]
        return sum(channel*weight for channel,weight in zip(linear,(.2126,.7152,.0722)))
    a,b=sorted((luma(value),luma(background)))
    return (b+.05)/(a+.05)


def dark_styles(tree):
    roots=[item.value for item in tree.body if isinstance(item,ast.Assign) and
           any(isinstance(target,ast.Name) and target.id=='PALETTE' for target in item.targets)]
    switch=[item for item in ast.walk(tree) if isinstance(item,ast.If) and
            ast.dump(item.test)==ast.dump(ast.parse("name == 'dark'",mode='eval').body)]
    if len(roots)!=1 or len(switch)!=1:
        raise ValueError('The known startup and restored dark palettes were not independently located')
    dicts=[value for item in switch[0].body if isinstance(item,ast.Expr) and
           isinstance(item.value,ast.Call) and ast.dump(item.value.func)==ast.dump(ast.parse('PALETTE.update',mode='eval').body)
           for value in item.value.args]
    if len(dicts)!=1 or not all(isinstance(node,ast.Dict) for node in (roots[0],dicts[0])):
        raise ValueError('The dark palette is not a literal data table')
    for node in (roots[0],dicts[0]):
        data={}
        for key,value in zip(node.keys,node.values):
            if not isinstance(key,ast.Constant) or not isinstance(key.value,str) or key.value in data:
                raise ValueError('Unexpected palette keys')
            data[key.value]=value
        if not all(isinstance(data.get(key),ast.Constant) and isinstance(data[key].value,str)
                   and RGB.fullmatch(data[key].value) for key in ('lattice','base')):
            raise ValueError('Expected literal lattice and background colors')
        yield data['lattice'],data['base']


def repair(content,*,select_color=None):
    tree=ast.parse(content,filename=UI)
    old=tuple(dark_styles(tree))
    if [(n.value,b.value) for n,b in old].count((old[0][0].value,old[0][1].value))!=2:
        raise ValueError('Startup and restored dark styles disagree; automated contrast repair is unsafe')
    before,bg=old[0][0].value,old[0][1].value
    if contrast(before,bg)>=TARGET:
        raise ValueError('The dark lattice already meets the checked contrast target')
    extra={}
    if select_color is None:
        color=next((entry for entry in COLORS if contrast(entry,bg)>=TARGET),None)
    else:
        color,extra=select_color(before,bg)
    if not isinstance(color,str) or not RGB.fullmatch(color) or contrast(color,bg)<TARGET:
        raise ValueError('No approved dark lattice color meets the checked contrast target')
    lines=content.splitlines(keepends=True)
    expected=ast.dump(tree)
    for node,_ in old:
        if node.lineno!=node.end_lineno:
            raise ValueError('Refusing a multi-line source replacement')
        line=lines[node.lineno-1]
        literal=line[node.col_offset:node.end_col_offset]
        if literal not in (repr(before).encode(),json.dumps(before).encode()):
            raise ValueError('The tint changed during source inspection')
        lines[node.lineno-1]=line[:node.col_offset]+literal[:1]+color.encode()+literal[-1:]+line[node.end_col_offset:]
    revised=b''.join(lines)
    test=ast.parse(revised,filename=UI)
    for node,new_bg in dark_styles(test):
        if node.value!=color or new_bg.value!=bg or contrast(node.value,new_bg.value)<TARGET:
            raise ValueError('Independent palette observations did not pass')
        node.value=before
    if ast.dump(test)!=expected:
        raise ValueError('A source change outside the dark lattice colors was detected')
    return revised,{'before':before,'after':color,'background':bg,
                   'before_ratio':round(contrast(before,bg),3),'after_ratio':round(contrast(color,bg),3),
                   'changed_source':[UI],'checked_locations':['startup','dark-mode restore'],
                   'native_window_tested':False,**extra}


def hash_bytes(data):
    return sha256(data).hexdigest()


def prepare(archive,out,version,*,publish=None,select_color=None,verify_candidate=None,
            expected_baseline=None,before_publish=None):
    archive=Path(archive)
    out=Path(out)
    if not VERSION.fullmatch(version) or out.suffix.casefold()!='.zip' or out.exists() or out.is_symlink():
        raise ValueError('Choose a fresh portable .zip output and a version such as 0.2.0')
    if expected_baseline is not None:
        # Hash and qualify the same bytes, not two separate opens of the
        # live file. Reopened installed packages have a bounded format.
        with archive.open('rb') as stream:
            baseline=stream.read(64*1024*1024+1)
        if len(baseline)>64*1024*1024 or hash_bytes(baseline)!=expected_baseline:
            raise ValueError('The original Cobble package changed; a fresh repair request is needed')
        source_file=io.BytesIO(baseline)
    else:
        source_file=archive
    with ZipFile(source_file) as source:
        names=source.namelist()
        if len(names)>512 or len(set(names))!=len(names) or sum(i.file_size for i in source.infolist())>32*1024*1024:
            raise ValueError('The running Cobble archive is not a known small packaged source')
        if not all(re.fullmatch(r'[a-zA-Z0-9_./-]+',n) and
                   all(part not in ('','.','..') for part in n.split('/')) for n in names):
            raise ValueError('Unexpected application archive paths')
        if not {UI,IDENTITY,'__main__.py'}<=set(names):
            raise ValueError('This repair must run from an actual packaged Cobble application')
        sources={name:source.read(name) for name in names}
    original=json.loads(sources[IDENTITY])
    code={name:hash_bytes(raw) for name,raw in sources.items() if name!=IDENTITY}
    def source_hash(hashes):
        return hash_bytes(json.dumps(hashes,sort_keys=True,separators=(',',':')).encode())
    if original.get('app_source_sha256')!=source_hash(code):
        raise ValueError('The running archive did not match its recorded source identity')
    sources[UI],repair_report=repair(sources[UI],select_color=select_color)
    new_code={**code,UI:hash_bytes(sources[UI])}
    identity={'format':1,'source_commit':None,'app_source_sha256':source_hash(new_code),
              'runtime_source_files':len(new_code)}
    sources[IDENTITY]=json.dumps(identity,sort_keys=True,separators=(',',':')).encode()
    for name,payload in sources.items():
        if name.endswith('.py'):
            compile(payload,name,'exec')
    result=io.BytesIO()
    with ZipFile(result,'w') as built:
        for name,data in sorted(sources.items()):
            built.writestr(ZipInfo(name),data)
    summary={**repair_report,'version':version,'original_source_sha256':original['app_source_sha256'],
             'trial_source_sha256':identity['app_source_sha256'],'activation_approved':False}
    archive_bytes=result.getvalue()
    if verify_candidate is not None:
        with TemporaryDirectory(prefix='cobble-qualify-copy-',dir=out.parent) as temp:
            stage=Path(temp)
            launcher=stage/'Cobble.pyz'
            launcher.write_bytes(archive_bytes)
            review=verify_candidate(launcher,stage)
            if launcher.read_bytes()!=archive_bytes:
                raise OSError('Candidate launcher was modified during verification')
        summary.update(review)
    payload={'Cobble.pyz':archive_bytes,'change.json':json.dumps(summary,sort_keys=True).encode()}
    outer={'version':version,'launcher':'Cobble.pyz','members':{n:hash_bytes(v) for n,v in payload.items()}}
    with TemporaryDirectory(prefix='cobble-prepared-',dir=out.parent) as stage:
        candidate=Path(stage)/'candidate.zip'
        with ZipFile(candidate,'x') as packed:
            packed.writestr('manifest.json',json.dumps(outer,sort_keys=True))
            for name,body in payload.items():
                packed.writestr(name,body)
        digest=hash_bytes(candidate.read_bytes())
        # Review the prepared archive before publishing it; opening a trial still
        # requires a distinct approval of the exact whole-archive digest.
        from .release_deploy import read_bundle
        if read_bundle(candidate,digest)!=(outer,payload):
            raise ValueError('Prepared archive did not match the reviewed release')
        import os
        if before_publish is not None:
            before_publish(digest,summary)
        link=lambda:os.link(candidate,out)
        if publish is None:
            link()
        elif not publish(link):
            raise ValueError('The repair no longer owns release publication')
    return {**summary,'archive_sha256':digest}
