"""Build the exact checked-out CI revision with Cobble's installer tool."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from deepthort_local import github_self_workspace as checkout
from deepthort_local import windows_executable as exe
from deepthort_local import windows_installer as installer


def git(*args):
    return subprocess.check_output(['git',*args])


def main(output,desktop_runtime=None,webview_publish=None,mobile_wheels=None):
    source=Path(__file__).resolve().parent
    rev=git('rev-parse','HEAD').decode().strip()
    tree=git('rev-parse',rev+':DeepThorT-Triad').decode().strip()
    rows=git('ls-tree','--full-tree','-r','-l','-z',tree).split(b'\0')
    files={}
    for row in filter(None,rows):
        fields,name=row.split(b'\t',1)
        mode,kind,blob,size=fields.decode().split()
        assert kind=='blob' and mode in ('100644','100755'),name
        name=checkout.name_ok(name.decode())
        files[name]={'size':int(size),'git_sha':blob}
    assert len(files)>1000 and 'desktop_app.py' in files
    def exact(url):
        from urllib.parse import unquote
        name=unquote(url.split('/DeepThorT-Triad/',1)[1])
        path=checkout._target(source,name)
        raw=path.read_bytes()
        if checkout.git_blob(raw)==files[name]['git_sha']:return raw
        return git('show',tree+':'+name)  # Git may check out CRLF; package exact bytes.
    with tempfile.TemporaryDirectory(prefix='cobble-ci-build-') as folder:
        root=Path(folder).resolve()
        live=root/'live';live.mkdir()
        state=live/'state';state.mkdir()
        target=root/'checkout'
        with patch.object(checkout,'source_tree',return_value=(rev,tree,files)),patch.object(checkout,'_fetch',side_effect=exact):
            checkout.prepare_direct(live,state,live,target)
        launcher=exe.build(target,None,'Cobble.exe',live=live,state=state)
        setup=installer.build(live,state,target,desktop_runtime=desktop_runtime,webview_publish=webview_publish,mobile_wheels=mobile_wheels)
        output=Path(output);output.mkdir(exist_ok=False)
        for result in (setup,launcher):
            path=Path(result['output'])
            shutil.copyfile(path,output/path.name)
        (output/'SHA256.txt').write_text(''.join(
            result['sha256']+'  '+Path(result['output']).name+'\n' for result in (setup,launcher)),encoding='ascii')
        if setup['desktop_runtime'] is not None:
            import json
            (output/'Build-receipt.json').write_text(json.dumps({
                'source_commit':rev,'source_tree':tree,'setup_sha256':setup['sha256'],
                'desktop_runtime':setup['desktop_runtime'],'webview_sha256':setup['webview_sha256'],
                'source_origin_sha256':setup['source_origin_sha256'],'native_launch_verified':False,
                'library_suite_verified':False,'release_verified':False},indent=2),encoding='utf-8')
        print('Built checkout',rev,'with',setup['files'],'setup payload files.')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--desktop-runtime',type=Path)
    parser.add_argument('--webview-publish',type=Path)
    parser.add_argument('--mobile-wheels',type=Path)
    args=parser.parse_args()
    main(args.output,args.desktop_runtime,args.webview_publish,args.mobile_wheels)
