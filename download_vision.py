"""Install the unchanged Florence-2 original vision capability, pinned to tested bytes."""
from pathlib import Path,PurePosixPath
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from http.client import IncompleteRead,RemoteDisconnected
from email.utils import parsedate_to_datetime
from urllib.parse import quote
import hashlib,json,os,shutil,stat,subprocess,tempfile,time,zipfile
REPO='onnx-community/Florence-2-base-ft'
REVISION='e88a44eaf3791a35eae0c5a47b3dbcd36e67eb6f'
ROOT=Path(__file__).resolve().parent
TARGET=ROOT/'models'/'onnx-community'/'Florence-2-base-ft'
# Exact publisher revision; each SHA-256 was calculated after matching the
# publisher's Git blob or LFS SHA-256 file identity.
FILES={
 'added_tokens.json':(22410,'ba67457c577895525996e7a42d7da60a05856506ea4fd25ff9a023a64662f74b'),
 'config.json':(5432,'d90c22ed72eb55291f183fcd9b98ebd3bd3d92bfcffb6c7f6e1606085e793525'),
 'generation_config.json':(292,'7b8eb17bbd6cf8a07f619ad83ae03881eff05b6b9237bab89005b40e77783c29'),
 'merges.txt':(456318,'1ce1664773c50f3e0cc8842619a93edc4624525b728b188a9e0be33b7726adc5'),
 'onnx/decoder_model_merged_quantized.onnx':(98177697,'f22f52f980c33df0efa15932c2f3db6d9d3595ce6387eca938b8cfe23dc4c641'),
 'onnx/decoder_model_quantized.onnx':(97760937,'c529b26bafce2ee76f886f3a0e374bb646b07a6d8b7640fd8a50d7a48843dd67'),
 'onnx/decoder_with_past_model_quantized.onnx':(90568893,'edb4ad2c8a65e48c3ddc840275c6cf2b916acabd04ec9cae536d346c6bf8fbea'),
 'onnx/embed_tokens_quantized.onnx':(39390433,'6b2258db1c8ee9b160576ccde3cd3814d83a2edaed0dd1c6ca9ff3c38fa62214'),
 'onnx/encoder_model_quantized.onnx':(43651493,'f4ad7a68f1fb875d3bcf735ea14a7021b7ba7e83baf7cf10289881b4ed6d9b85'),
 'onnx/vision_encoder_quantized.onnx':(93746540,'3b79d54f23f666f731549db23cb070c35a979ce19cbd9720e90e67a78dc9768c'),
 'preprocessor_config.json':(2673,'c892857e34a7082284983a7717717d39c9bf7e574f1f41d80d4c918c97502efa'),
 'special_tokens_map.json':(146627,'72ff172dc769bc1551b1b4211628ce3271643bc60379e4da45d85a9be9332c39'),
 'tokenizer.json':(2297961,'d69dcdb2323e124ac4f800cb9863ddccea0d7bb11e16125e8df3bd60f2f8aeac'),
 'tokenizer_config.json':(197658,'d8e64607233cb53b619fb46664f6cad08176c26e0e8735b2d30d888364f19600'),
 'vocab.json':(1099884,'394fdc63c71aabe0a9b97117f5d62fb5fcc4d59b2b3ea929a3929e6a53217b3c'),
}

def linked(path):
    return path.is_symlink() or (path.exists() and bool(getattr(path.stat(),'st_file_attributes',0)&0x400))

def verified(path,size,expected):
    if linked(path) or not path.is_file() or path.stat().st_size!=size:return False
    hashed=hashlib.sha256()
    with path.open('rb') as stream:
        while block:=stream.read(1024*1024):hashed.update(block)
    return hashed.hexdigest()==expected

def install_member(root,rel,size,expected,*,open_url=urlopen,delay=time.sleep):
    target=root/rel
    # All relative paths are pinned above, never taken from the server.
    if rel not in FILES or '..' in Path(rel).parts or Path(rel).is_absolute():
        raise ValueError('Unexpected vision model member')
    for path in (root.parent.parent,root.parent,root,*[root/p for p in target.relative_to(root).parents]):
        if linked(path):raise ValueError('Linked vision model folder')
    target.parent.mkdir(parents=True,exist_ok=True)
    part=target.with_name(target.name+'.part')
    if linked(target) or linked(part):raise ValueError('Linked vision model file')
    if verified(target,size,expected):
        print('Already verified:',rel,flush=True);return
    if part.exists() and (not part.is_file() or part.stat().st_size>size):
        raise ValueError('Invalid existing vision download part')
    if part.exists() and part.stat().st_size==size:
        if verified(part,size,expected):
            os.replace(part,target);return
        # Only discard the unverified download fragment, not a live model.
        part.unlink()
    url=f'https://huggingface.co/{REPO}/resolve/{REVISION}/{quote(rel)}?download=true'
    print('Fetching pinned vision member:',rel,flush=True)
    # Retry only transient transport/publisher throttling. Resume exact
    # partial bytes; never publish until full pinned size and SHA-256 match.
    # Respect Retry-After; if the publisher requests a longer pause than our
    # bounded install retry, surface it instead of retrying prematurely.
    failure=None
    for attempt in range(4):
        if part.exists() and part.stat().st_size==size:
            if verified(part,size,expected):
                os.replace(part,target);break
            part.unlink()
            raise RuntimeError(f'Vision model member hash mismatch: {rel}; reinstall to retry')
        offset=part.stat().st_size if part.exists() else 0
        req=Request(url,headers={'Range':f'bytes={offset}-'} if offset else {})
        wait=10*(2**attempt)
        try:
            with open_url(req,timeout=90) as response:
                if response.status==206:
                    expected_range=f'bytes {offset}-{size-1}/{size}'
                    if not offset or response.headers.get('Content-Range')!=expected_range:
                        raise RuntimeError('Vision download range did not match the exact model member')
                    mode='ab';received=offset
                elif response.status==200:mode='wb';received=0
                else:raise RuntimeError('Unexpected vision model download response')
                with part.open(mode) as stream:
                    while block:=response.read(256*1024):
                        received+=len(block)
                        if received>size:raise RuntimeError('Vision download exceeds pinned file size')
                        stream.write(block);delay(.05)
        except HTTPError as exc:
            if exc.code not in (408,429,500,502,503,504):raise
            failure=exc
            header=exc.headers.get('Retry-After') if exc.headers else None
            if header:
                try:
                    requested=int(header) if header.isdigit() else parsedate_to_datetime(header).timestamp()-time.time()
                    wait=max(wait,requested)
                except (ValueError,TypeError,OverflowError):pass
            exc.close()
            if wait>300:raise RuntimeError(f'Vision publisher asks to retry in {wait:.0f}s; wait before resuming installation') from exc
        except (URLError,TimeoutError,IncompleteRead,RemoteDisconnected,ConnectionError) as exc:
            failure=exc
        else:
            if part.stat().st_size==size:
                if not verified(part,size,expected):
                    part.unlink()
                    raise RuntimeError(f'Vision model member hash mismatch: {rel}; reinstall to retry')
                os.replace(part,target);break
            failure=RuntimeError(f'Incomplete vision model member: {rel}')
        if attempt==3:raise RuntimeError(f'Pinned vision download remained unavailable: {rel}; verified partial data retained') from failure
        print(f'Vision publisher/transport unavailable; retry {attempt+2}/4 in {wait:.0f}s',flush=True)
        delay(wait)
    else:raise RuntimeError('Vision model download did not verify')
    print('Verified:',rel,flush=True)

NODE_VERSION='22.16.0'
NODE_ARCHIVE_PREFIX='node-v22.16.0-win-x64'
NODE_ARCHIVE_SIZE=35466975
NODE_ARCHIVE_SHA='21c2d9735c80b8f86dab19305aa6a9f6f59bbc808f68de3eef09d5832e3bfbbd'
NODE_EXE=(85119640,'c5ff4c736112dd483c750fd4149d30c8a116db1a49b8b3ec88be4b65e6c86c19')
NODE_NPM_CLI=(56,'3ce7cba6f5128dd5f54c98b6a5036b0f850496878cc2e21044b675fe3c594e3e')

def portable_folder(root):return Path(root)/'runtime'/'vision-node'

def portable_ready(root):
    folder=portable_folder(root)
    return (not linked(folder.parent) and not linked(folder)
        and verified(folder/'node.exe',*NODE_EXE)
        and verified(folder/'node_modules'/'npm'/'bin'/'npm-cli.js',*NODE_NPM_CLI))

def local_vision_node(root=ROOT):
    """Prefer the explicitly installed, verified portable runtime, not PATH changes."""
    folder=portable_folder(root)
    if folder.exists() and portable_ready(root):return str(folder/'node.exe')
    return shutil.which('node')

def stage_portable_node(root,archive=None,*,open_url=urlopen):
    folder=portable_folder(root)
    if portable_ready(root):return folder
    if folder.exists() or linked(folder) or linked(folder.parent):
        raise RuntimeError('Existing portable Node runtime is invalid; preserve it and repair the app runtime before retrying')
    folder.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cobble-vision-node-',dir=folder.parent) as tmp:
        work=Path(tmp)
        if archive is None:
            archive=work/'node.zip'
            url=f'https://nodejs.org/dist/v{NODE_VERSION}/{NODE_ARCHIVE_PREFIX}.zip'
            with open_url(Request(url),timeout=90) as src,archive.open('xb') as out:
                total=0
                while block:=src.read(1024*1024):
                    total+=len(block)
                    if total>NODE_ARCHIVE_SIZE:raise RuntimeError('Portable Node download exceeds pinned size')
                    out.write(block)
        archive=Path(archive)
        if not verified(archive,NODE_ARCHIVE_SIZE,NODE_ARCHIVE_SHA):raise RuntimeError('Official portable Node package digest mismatch')
        candidate=work/'runtime';candidate.mkdir()
        with zipfile.ZipFile(archive) as z:
            entries=z.infolist()
            if len(entries)>4000 or sum(i.file_size for i in entries)>120*1024*1024:
                raise RuntimeError('Unexpected portable Node archive expansion')
            seen=set()
            for info in entries:
                name=PurePosixPath(info.filename);parts=name.parts
                if (not parts or parts[0]!=NODE_ARCHIVE_PREFIX or name.is_absolute()
                        or '..' in parts or '\\' in info.filename or ':' in info.filename
                        or stat.S_ISLNK(info.external_attr>>16)):
                    raise RuntimeError('Invalid portable Node archive member')
                if len(parts)==1:
                    if info.is_dir():continue
                    raise RuntimeError('Unexpected archive root file')
                dest=candidate.joinpath(*parts[1:]);key=str(dest.relative_to(candidate)).casefold()
                if key in seen:raise RuntimeError('Ambiguous portable Node archive member')
                seen.add(key)
                if info.is_dir():dest.mkdir(parents=True,exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(info) as src,dest.open('xb') as out:shutil.copyfileobj(src,out,1024*1024)
        if not verified(candidate/'node.exe',*NODE_EXE) or not verified(candidate/'node_modules'/'npm'/'bin'/'npm-cli.js',*NODE_NPM_CLI):
            raise RuntimeError('Staged portable Node runtime bytes do not match the official archive')
        if folder.exists() or linked(folder):raise RuntimeError('Portable Node destination changed')
        os.replace(candidate,folder)
    if not portable_ready(root):raise RuntimeError('Portable Node verification failed')
    print('Verified official portable Node.js '+NODE_VERSION+'.',flush=True)
    return folder

def find_runtime(root,run,prefer_portable):
    if prefer_portable or portable_ready(root):
        if os.name!='nt':raise RuntimeError('Portable Node installation is Windows x64 only')
        folder=stage_portable_node(root)
        return folder/'node.exe',folder/'node_modules'/'npm'/'bin'/'npm-cli.js'
    node=shutil.which('node');npm=shutil.which('npm.cmd' if os.name=='nt' else 'npm')
    if node and npm:
        node=Path(node).resolve(strict=True);npm=Path(npm).resolve(strict=True)
        candidates=(npm,npm.parent/'node_modules'/'npm'/'bin'/'npm-cli.js',
                    node.parent/'node_modules'/'npm'/'bin'/'npm-cli.js',
                    node.parent.parent/'lib'/'node_modules'/'npm'/'bin'/'npm-cli.js')
        cli=next((p for p in candidates if p.name=='npm-cli.js' and p.is_file()),None)
        if cli:
            version=run([str(node),'--version'],capture_output=True,text=True,check=True,timeout=20).stdout.strip()
            try:major=int(version.removeprefix('v').split('.')[0])
            except (ValueError,TypeError):major=0
            if major>=20:return node,cli
    if os.name=='nt':
        folder=stage_portable_node(root)
        return folder/'node.exe',folder/'node_modules'/'npm'/'bin'/'npm-cli.js'
    raise RuntimeError('Node.js 20 or newer and npm are required for the offline vision model.')

def install_runtime(root=ROOT,*,run=subprocess.run,prefer_portable=False):
    """Provision the actual local vision JS dependency from the reviewed lock."""
    node,cli=find_runtime(root,run,prefer_portable)
    lock=json.loads((root/'package-lock.json').read_text('utf8'))
    packages=lock.get('packages',{})
    if packages.get('node_modules/@huggingface/transformers',{}).get('version')!='3.8.1':
        raise RuntimeError('Unexpected pinned vision runtime lock')
    # No package lifecycle scripts, cloud inference, user project or shell.
    with tempfile.TemporaryDirectory(prefix='cobble-vision-npm-') as cache:
        run([str(node),str(cli),'ci','--cache',cache,'--ignore-scripts','--no-audit','--no-fund',
             '--registry=https://registry.npmjs.org'],cwd=root,check=True,timeout=600)
    installed=json.loads((root/'node_modules'/'@huggingface'/'transformers'/'package.json').read_text('utf8'))
    if installed.get('version')!='3.8.1':raise RuntimeError('Pinned vision package did not install')
    run([str(node),'--input-type=module','-e',
         "import {Florence2ForConditionalGeneration,AutoProcessor} from '@huggingface/transformers'; if (!Florence2ForConditionalGeneration || !AutoProcessor) process.exit(1)"],
        cwd=root,check=True,timeout=60)
    print('Pinned local vision runtime imported successfully.',flush=True)

def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--portable-node',action='store_true')
    install_runtime(prefer_portable=parser.parse_args().portable_node)
    for rel,(size,expected) in FILES.items():
        install_member(TARGET,rel,size,expected)
    print('Local Florence vision files verified at pinned revision '+REVISION+'.',flush=True)
if __name__=='__main__':main()
