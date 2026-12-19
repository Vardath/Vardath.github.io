"""Offline execution of the fixed Vardath origin-hypothesis website benchmark."""
from hashlib import sha256
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic

from .action_guards import confirm_open_file
from .source_security import linked

INPUTS = {
    'tools/test_original_language_origin_hypothesis.py':
        (64_000,'9b0417a94364b0ef0e61e65614ff190b794fefc41173b341d5c9c99c2e34daeb'),
    'data/phonetic-original-language-dictionary.json':
        (56_000_000,'7fd2ebb7ab61d31ad32a96f84e9a82fe8a712184016c8bc4b0ed122ecca5bc70'),
    'data/phonetic-benchmark-summary.json':
        (16_000_000,'b63acb8ff657f77c7acd3ab20a3d8d35174453a86b24bc3ef686083c7f4946c2'),
}
BASELINE='dc1d498cffac302fb8aea33616716d9dbb0d25a97b26af09cbfc84d5884e9c92'
# Same exact inputs and algorithm on the bundled hosted Windows runtime.
# The four ranking score differences did not change rank order or any other field.
WINDOWS_31216_BASELINE='7bd193916eacbdd733ee0399489255ea091b9c046cba02c8abeb6215160d7091'
SCRIPT=next(iter(INPUTS))
RESULT='data/original-language-origin-hypothesis.json'


def intent(prompt):
    """Match only a positive, specific owner command, never supplied paths."""
    text=' '.join(prompt.casefold().strip().rstrip('.!?').split())
    for prefix in ('could you please ', 'can you please ', 'could you ', 'can you ', 'please '):
        if text.startswith(prefix):
            text=text[len(prefix):]
            break
    if re.fullmatch(r'(?:run|rerun|replay) (?:the )?vardath website phonetics (?:benchmark|test)',text):
        return 'run'
    if re.fullmatch(r'(?:stop|cancel) (?:the )?vardath website phonetics (?:benchmark|test)',text):
        return 'cancel'
    return None


def _python():
    runtime=Path(sys.executable).absolute()
    if os.name=='nt':
        from .triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        if runtime.name.casefold()=='pythonw.exe':
            runtime=runtime.with_name('python.exe')
    if not runtime.is_file():
        raise ValueError('The website benchmark needs the installed Python runtime')
    return str(runtime)


def _stage(source,scratch):
    root=Path(source).absolute()
    if not root.is_dir() or linked(root) or root.resolve()!=root:
        raise ValueError('Choose an ordinary local Vardath website checkout')
    observed={}
    for member,(limit,expected) in INPUTS.items():
        path=root/member
        if path.resolve()!=path or linked(path) or not path.is_file():
            raise ValueError(f'Expected a normal local benchmark file: {member}')
        prior=path.stat()
        if not 0<prior.st_size<=limit:
            raise ValueError(f'Unexpected benchmark file size: {member}')
        dest=scratch/member
        dest.parent.mkdir(parents=True,exist_ok=True)
        digest=sha256()
        message=f'Benchmark input changed while being read: {member}'
        with path.open('rb') as handle, dest.open('xb') as writer:
            opened=confirm_open_file(path,handle,prior,message)
            remaining=prior.st_size
            while remaining:
                part=handle.read(min(1<<20,remaining))
                if not part:
                    raise ValueError(message)
                digest.update(part)
                writer.write(part)
                remaining-=len(part)
            confirm_open_file(path,handle,prior,message,expected=opened)
        observed[member]=digest.hexdigest()
        if observed[member]!=expected:
            raise ValueError(f'Benchmark file does not match the reviewed website version: {member}')
    return observed


def _run(script,args,root,deadline,cancelled):
    env={k:v for k,v in os.environ.items() if k.casefold() in
         {'systemroot','windir','temp','tmp','tmpdir','systemdrive'}}
    with subprocess.Popen([_python(),'-I','-B',str(script),*args],cwd=root,env=env,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0,
                          stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as p:
        try:
            while True:
                if cancelled():
                    raise InterruptedError('Website phonetics replay stopped')
                remaining=deadline-monotonic()
                if remaining<=0:
                    raise TimeoutError('Website phonetics replay exceeded its test budget')
                try:
                    code=p.wait(timeout=min(.25,remaining))
                except subprocess.TimeoutExpired:
                    continue
                if code:
                    raise RuntimeError(f"The reviewed benchmark failed in {' '.join(args)} (exit {code})")
                return
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)


def _canonical_result(raw):
    """Allow only the reviewed writer's uniform Windows newline conversion."""
    if b'\r' not in raw:
        return raw
    candidate=raw.replace(b'\r\n',b'\n')
    if b'\r' in candidate or candidate.replace(b'\n',b'\r\n')!=raw:
        raise ValueError('Benchmark output has mixed or invalid line endings')
    return candidate


def result_basis(digest, *, platform, python_version):
    if digest==BASELINE:
        return 'published'
    if (platform=='win32' and tuple(python_version)==(3,12,16)
            and digest==WINDOWS_31216_BASELINE):
        return 'windows-3.12.16'
    raise ValueError('The replay did not reproduce a reviewed benchmark checksum')


def replay(source,*,cancelled=lambda:False,stage=lambda message:None):
    """Run all 20 exact shards and the exact merge, with no write to the checkout."""
    if cancelled():raise InterruptedError('Website phonetics replay stopped')
    _python()
    deadline=monotonic()+1800
    with TemporaryDirectory(prefix='cobble-phonetic-origin-') as directory:
        scratch=Path(directory).resolve()
        inputs=_stage(source,scratch)
        for i in range(20):
            stage(f'Website phonetics: running original shard {i+1}/20')
            _run(scratch/SCRIPT,['shard','--id',str(i)],scratch,deadline,cancelled)
        stage('Website phonetics: merging the original 20 shards')
        _run(scratch/SCRIPT,['merge'],scratch,deadline,cancelled)
        output=scratch/RESULT
        if linked(output) or not output.is_file() or not 0<output.stat().st_size<=500_000:
            raise ValueError('Missing or oversized original benchmark output')
        raw=_canonical_result(output.read_bytes())
        result=json.loads(raw)
        digest=sha256(raw).hexdigest()
        basis=result_basis(digest, platform=sys.platform, python_version=sys.version_info[:3])
        if (result.get('shards')!=20 or result.get('dictionary_entries')!=12_000
                or len(result.get('ranking',[]))!=348 or len(result.get('heldout_family_ranking',[]))!=143):
            raise ValueError('The replay did not reproduce the published benchmark result')
        return {'benchmark':'Vardath website origin-hypothesis', 'kind':'structural-similarity-replay',
                'input_sha256':inputs,'result_sha256':digest,'matches_published_bytes':basis=='published',
                'result_basis':basis,'published_result_sha256':BASELINE,
                'shards':20,'entries':12000,'profiles':348,'held_out_families':143,
                'historical_ancestry_proven':False,'published_or_changed_website':False}
