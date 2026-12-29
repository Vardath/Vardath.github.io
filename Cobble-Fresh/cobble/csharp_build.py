"""Compile standard-library C# on Windows using a new trusted project, not user build hooks."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event,Thread
from zipfile import ZIP_DEFLATED,ZipFile

from .go_build import RESERVED,binary_kind
from .work_receipt import Submitted

REQUEST=re.compile(r'(?i)(?:please )?(?:build|compile) (?:this |the |my )?(?:local )?C[#] '
                   r'(?:application|program|executable) (?:as|into) ["\']?([a-z][a-z0-9_-]{0,38})\.exe["\']?[.!?]?')
PROJECT='''<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup>
    <TargetFramework>net8.0</TargetFramework>
    <AssemblyName>{name}</AssemblyName>
    <OutputType>Exe</OutputType>
    <RuntimeIdentifier>win-x64</RuntimeIdentifier>
    <SelfContained>false</SelfContained>
    <UseAppHost>true</UseAppHost>
    <ImplicitUsings>enable</ImplicitUsings>
    <EnableDefaultItems>true</EnableDefaultItems>
    <Nullable>enable</Nullable>
    <NuGetAudit>false</NuGetAudit>
  </PropertyGroup>
</Project>'''
OFFLINE='<configuration><packageSources><clear /></packageSources></configuration>'
OFFLINE_FLAGS=['-p:ImportDirectoryBuildProps=false','-p:ImportDirectoryBuildTargets=false',
               '-p:ImportDirectoryPackagesProps=false','-p:NuGetAudit=false','-noAutoResponse']


def dotnet_tool(selected=None):
    if sys.platform!='win32':
        return None
    choice=Path(selected) if selected is not None else (
        Path(os.environ['ProgramFiles'])/'dotnet'/'dotnet.exe' if os.environ.get('ProgramFiles') else None)
    if choice is None or not choice.is_absolute() or choice.name.casefold()!='dotnet.exe' or not choice.is_file():
        return None
    return choice.resolve()


def collect_cs(root,dest):
    sizes=0
    count=0
    for directory,folders,files in os.walk(root,followlinks=False):
        parent=Path(directory)
        depth=len(parent.relative_to(root).parts)
        folders[:]=[x for x in sorted(folders) if depth<8 and not x.startswith('.') and
                    x.casefold() not in ('bin','obj','dist','build','node_modules')
                    and not (parent/x).is_symlink() and not getattr(parent/x,'is_junction',lambda:False)()]
        for name in sorted(files):
            if not name.casefold().endswith('.cs'):
                continue
            origin=parent/name
            if not origin.is_file() or origin.is_symlink() or not origin.resolve(strict=True).is_relative_to(root):
                raise ValueError('A C# source file points outside the approved module')
            relative=origin.relative_to(root)
            with origin.open('rb') as f:
                raw=f.read(4*1024**2+1)
            sizes+=len(raw)
            count+=1
            if len(raw)>4*1024**2 or sizes>32*1024**2 or count>1500:
                raise ValueError('Select a smaller standalone C# source module')
            target=dest/relative
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:
                f.write(raw)
    if not count:
        raise ValueError('No C# source files were found in the selected workspace')
    return count


class CSharpWorker:
    def __init__(self,store,project,chat,root,compiler=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.compiler=dotnet_tool(compiler)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-csharp')

    def enqueue(self,request,*,original_request=None):
        pattern=REQUEST.fullmatch(request.strip())
        if pattern is None:
            return None
        if not self.compiler:
            return 'No C# build queued. Windows standard-library C# builds need a trusted .NET 8 SDK.'
        name=pattern[1].lower()
        if name in RESERVED:
            return 'No C# build queued. Choose a non-reserved output name.'
        dest=self.root/(name+'-windows.zip')
        if dest.exists() or dest.is_symlink():
            return 'No C# build queued. Cobble does not overwrite an existing Windows package.'
        token=self.store.register_work(self.project,self.chat,original_request or request,1)
        self.pool.submit(self.build,token,name)
        return Submitted(f'Job #{token} will compile the C# sources with a clean offline .NET project. It will not run the program.',token)

    def build(self,token,name):
        lease=self.store.claim_work(token)
        if not lease:
            return
        ended=Event()
        def thread():
            while not ended.wait(20):
                if not self.store.heartbeat(token,lease):
                    return
        pulse=Thread(target=thread,daemon=True)
        pulse.start()
        saved=0
        try:
            with TemporaryDirectory(prefix='cobble-csharp-build-') as raw:
                stage=Path(raw)
                clean=stage/'sources'
                clean.mkdir()
                count=collect_cs(self.root,clean)
                project=clean/'Build.csproj'
                project.write_text(PROJECT.format(name=name),encoding='ascii')
                config=clean/'Offline.NuGet.Config'
                config.write_text(OFFLINE,encoding='ascii')
                destination=stage/'binaries'
                env=dict(os.environ,DOTNET_NOLOGO='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',
                         DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='true',
                         DOTNET_CLI_HOME=str(stage/'dotnet-home'),
                         MSBuildEnableWorkloadResolver='false',NUGET_PACKAGES=str(stage/'dotnet-references'))
                for unsafe in ('MSBuildSDKsPath','MSBUILD_EXE_PATH','MSBuildExtensionsPath',
                               'DOTNET_HOST_PATH','DOTNET_MSBUILD_SDK_RESOLVER_CLI_DIR','DOTNET_STARTUP_HOOKS',
                               'DOTNET_ADDITIONAL_DEPS','DOTNET_SHARED_STORE'):
                    env.pop(unsafe,None)
                self.store.progress(token,'running','running',
                    f'Captured {count} C# source files; using a trusted local compile project and no custom hooks.',
                    0,lease=lease)
                for args in (('restore',project,'--configfile',config),
                             ('build',project,'--no-restore','--configuration','Release','--output',destination)):
                    output=subprocess.run([self.compiler,*args,*OFFLINE_FLAGS],cwd=clean,env=env,
                                          capture_output=True,text=True,timeout=150)
                    if output.returncode:
                        raise RuntimeError('Offline .NET SDK: '+(output.stderr or output.stdout).strip()[-300:])
                launch=destination/(name+'.exe')
                if not launch.is_file() or binary_kind(launch,True) is None:
                    raise RuntimeError('The .NET SDK did not emit the checked Windows x64 application launcher')
                package=stage/(name+'-windows.zip')
                with ZipFile(package,'x',ZIP_DEFLATED) as packed:
                    for suffix in ('.exe','.dll','.runtimeconfig.json','.deps.json'):
                        expected=destination/(name+suffix)
                        if not expected.is_file() or expected.is_symlink():
                            raise ValueError(f'Missing Windows runtime package member: {expected.name}')
                        packed.write(expected,expected.name)
                with ZipFile(package) as reopened:
                    if reopened.testzip() is not None or reopened.read(launch.name)!=launch.read_bytes():
                        raise ValueError('Reopened C# package does not match the compiled launcher')
                if not self.store.heartbeat(token,lease):
                    return
                final=self.root/package.name
                with TemporaryDirectory(prefix='.cobble-csharp-output-',dir=self.root) as holding:
                    temporary=Path(holding)/package.name
                    shutil.copyfile(package,temporary)
                    with package.open('rb') as source, temporary.open('rb') as staged:
                        identity=file_digest(source,'sha256').hexdigest()
                        if file_digest(staged,'sha256').hexdigest()!=identity:
                            raise OSError('C# package changed while staging its output')
                    if not self.store.publish_work(token,lease,lambda:os.link(temporary,final)):
                        return
                    with final.open('rb') as copy:
                        if file_digest(copy,'sha256').hexdigest()!=identity:
                            raise OSError('C# package changed after publishing')
                saved=1
            self.store.progress(token,'running','waiting_verification',
                f'Saved {final.name} with the compiled Windows app. It needs the .NET 8 x64 runtime. Cobble did not run the program.',
                saved,lease=lease)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:360],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            ended.set()
            pulse.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
