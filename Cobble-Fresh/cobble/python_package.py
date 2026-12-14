"""Create an ordinary Windows launcher and ZIP for a local standard-library Python app."""
from concurrent.futures import ThreadPoolExecutor
from csv import Error as CSVError
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event,Lock,Thread
from zipfile import ZIP_DEFLATED, ZipFile
from .go_build import binary_kind, RESERVED
from .work_receipt import Submitted
from .memory_game import TOKEN as GAME_SMOKE_PASS, author_game, memory_game_request
from .record_app import author_records, record_request, record_csv_request, WRITE_PASS, READ_PASS

REQUEST=re.compile(r'''(?ix)(?:please\ )?(?:package|build)\ (?:this\ |the\ |my\ )?(?:local\ )?python\ 
          (?:application|program)\ (?:as|into)\ ["']?([a-z][a-z0-9_-]{0,38})\.exe["']?[.!?]?''')
INSTALL_REQUEST=re.compile(r'(?i)[.!]? +(?:and (?:make|build|create|include) an installer|with an installer)[.!]?$')

LAUNCHER=r'''
#include <stdio.h>
#include <wchar.h>
#include <wctype.h>
#include <windows.h>

int wmain(void) {
    wchar_t base[32768], python[32768], program[32768], command[32768];
    DWORD len=GetModuleFileNameW(NULL,base,32768);
    if (len==0 || len>=32768) return 1;
    wchar_t *filename=wcsrchr(base,L'\\');
    if (!filename) return 1;
    *filename=0;
    if (swprintf(python,32768,L"%ls\\runtime\\python.exe",base)<0 ||
        swprintf(program,32768,L"%ls\\application.pyz",base)<0) return 1;
    const wchar_t *tail=GetCommandLineW();
    while (iswspace(*tail)) ++tail;
    if (*tail==L'"') {
        ++tail;
        while (*tail && *tail!=L'"') ++tail;
        if (*tail) ++tail;
    } else {
        while (*tail && !iswspace(*tail)) ++tail;
    }
    while (iswspace(*tail)) ++tail;
    if (swprintf(command,32768,L"\"%ls\" -I \"%ls\" %ls",python,program,tail)<0) return 1;
    STARTUPINFOW si={0};
    PROCESS_INFORMATION child={0};
    si.cb=sizeof(si);
    si.dwFlags=STARTF_USESTDHANDLES;
    si.hStdInput=GetStdHandle(STD_INPUT_HANDLE);
    si.hStdOutput=GetStdHandle(STD_OUTPUT_HANDLE);
    si.hStdError=GetStdHandle(STD_ERROR_HANDLE);
    if (!CreateProcessW(python,command,NULL,NULL,TRUE,0,NULL,base,&si,&child)) {
        fwprintf(stderr,L"Could not start the packaged Python application.\n");
        return 1;
    }
    CloseHandle(child.hThread);
    DWORD status=1;
    if (WaitForSingleObject(child.hProcess,INFINITE)==WAIT_OBJECT_0)
        if (!GetExitCodeProcess(child.hProcess,&status)) status=1;
    CloseHandle(child.hProcess);
    return (int)status;
}
'''


def suitable_runtime(executable=None):
    if sys.platform!='win32':
        return None
    app=Path(executable or sys.executable)
    root=app.parent
    if (app.name.lower()!='python.exe' or not app.is_file() or
            not (root/'Lib'/'os.py').is_file() or not (root/'DLLs').is_dir()):
        return None
    return root.resolve()


def make_python_app(root,zip_path):
    entry='__main__.py' if (root/'__main__.py').is_file() else 'main.py'
    if not (root/entry).is_file() or (root/entry).is_symlink():
        raise ValueError('Use an ordinary main.py or __main__.py at the workspace top level')
    sources={}
    total=0
    for folder,subfolders,files in os.walk(root,followlinks=False):
        parent=Path(folder)
        depth=len(parent.relative_to(root).parts)
        subfolders[:]=[x for x in sorted(subfolders)
                       if depth<8 and not x.startswith('.') and x not in ('build','dist','__pycache__','site-packages')
                       and not (parent/x).is_symlink() and not getattr(parent/x,'is_junction',lambda:False)()]
        for basename in sorted(files):
            if not basename.endswith('.py'):
                continue
            file=parent/basename
            if file.is_symlink() or not file.is_file() or not file.resolve(strict=True).is_relative_to(root):
                raise ValueError('The source package cannot include a linked Python file')
            name=file.relative_to(root).as_posix()
            with file.open('rb') as inp:
                raw=inp.read(2*1024**2+1)
            total+=len(raw)
            if len(raw)>2*1024**2 or total>16*1024**2 or len(sources)>1000:
                raise ValueError('Use a smaller Python application source tree')
            compile(raw,name,'exec',dont_inherit=True)
            sources[name]=raw
    if entry=='main.py':
        sources['__main__.py']=b'from runpy import run_module\nrun_module("main",run_name="__main__",alter_sys=True)\n'
    with ZipFile(zip_path,'x',compression=ZIP_DEFLATED) as archive:
        for name,raw in sorted(sources.items()):
            archive.writestr(name,raw)
    return len(sources)


def stage_runtime(root,target):
    target.mkdir()
    def omitted(path,names):
        return {n for n in names if n in ('site-packages','__pycache__','test','tests','ensurepip')
                or (Path(path)/n).is_symlink() or getattr(Path(path)/n,'is_junction',lambda:False)()}
    for name in ('Lib','DLLs','tcl'):
        folder=root/name
        if folder.is_dir() and not folder.is_symlink() and not getattr(folder,'is_junction',lambda:False)():
            shutil.copytree(folder,target/name,ignore=omitted)
    for item in sorted(root.iterdir()):
        if item.is_file() and not item.is_symlink() and (item.suffix.lower()=='.dll' or item.name.casefold() in ('python.exe','license','license.txt','license.python.txt')):
            shutil.copy2(item,target/item.name)


class PythonPackager:
    def __init__(self,store,project,chat,root,compiler=None,nsis=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.compiler=Path(compiler) if compiler else None
        self.nsis=nsis
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-python-package')
        self.linked_lock=Lock()
        self.linked_builds={}

    def _schedule_linked(self,token,*args):
        with self.linked_lock:
            current=self.linked_builds.get(token)
            if current is not None and not current.done():
                return False
            submitted=self.pool.submit(self.build,token,*args,True)
            self.linked_builds[token]=submitted
        def release(finished):
            with self.linked_lock:
                if self.linked_builds.get(token) is finished:
                    self.linked_builds.pop(token,None)
        submitted.add_done_callback(release)
        return True

    def _linked_scheduled(self,token):
        with self.linked_lock:
            existing=self.linked_builds.get(token)
            return existing is not None and not existing.done()

    def check_new_project(self,request):
        """Only a source-free generated app may request a new empty folder."""
        stripped=request.strip()
        suffix=INSTALL_REQUEST.search(stripped)
        body=stripped[:suffix.start()].strip() if suffix else stripped
        try:
            described=memory_game_request(body) or record_request(body)
        except ValueError as error:
            return str(error)
        if described is None:
            return 'A new empty project folder needs an explicit source-free records app or matching game request'
        if described[0] in RESERVED:
            return 'Use an ordinary local app name'
        if not suitable_runtime() or self.compiler is None or not self.compiler.is_absolute() or not self.compiler.is_file():
            return 'Windows app building needs the bundled local runtime and compiler'
        if suffix:
            from .tool_installer import configured_nsis
            if configured_nsis(self.nsis) is None:
                return 'Select a trusted local Windows installer compiler in Project Settings'
        return None

    def prepare_brief_installer(self,section_line):
        """Check a source-free app explicitly described by the selected line."""
        stripped=section_line.strip()
        suffix=INSTALL_REQUEST.search(stripped)
        if suffix is None:
            return None
        body=stripped[:suffix.start()].strip()
        game,records=memory_game_request(body),record_request(body)
        if game is None and records is None:
            return None
        error=self.check_new_project(section_line)
        if error:
            raise ValueError(error)
        name=(game or records)[0]
        final=self.root/name
        if final.exists() or final.is_symlink():
            raise ValueError('An installer folder with that name already exists')
        typed=json.dumps({'schema':1,'type':'authored-windows-installer',
                          'game':game,'records':records,'relative_path':f'{name}/{name}-Setup.exe'},
                         ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        return name,game,records,typed

    def enqueue_brief_installer(self,request,line,prepared,brief,*,brief_lease=None):
        try:
            if self.prepare_brief_installer(line)!=prepared:
                raise ValueError('The checked app order changed before it could be queued')
            name,game,records,typed=prepared
            runtime=suitable_runtime()
            if runtime is None:
                raise ValueError('The required Windows runtime is unavailable')
            ident=self.store.register_work(self.project,self.chat,request,1,
                installer_path=f'{name}/{name}-Setup.exe',commission_link=brief,
                commission_installer_plan=typed,commission_lease=brief_lease)
        except (OSError,ValueError) as error:
            return f'No installer job started: {error}.'
        self._schedule_linked(ident,name,runtime,game,records)
        return Submitted(f'Job #{ident} will build and test the selected Windows installer.',ident)

    def _resume_brief_installer(self,token):
        from .commission import index_brief,named_deliverables,structured_records_brief
        try:
            known=self.store.pending_commission_installer(self.project,self.chat,token)
            if known is None or sha256(known['plan']).hexdigest()!=known['plan_sha256']:
                return None
            parent=self.store.commission_order(self.project,self.chat,known['brief_id'])
            if parent is None or parent['state']=='cancelled':
                return None
            exact=parent['original']
            index=json.loads(parent['brief_index'])
            if index!=index_brief(exact):
                return None
            sections=[row for row in index['index'] if row['kind']=='section']
            if not 1<=known['section']<=len(sections):
                return None
            section=sections[known['section']-1]
            source=exact.encode()[section['start_byte']:section['end_byte']]
            if sha256(source).hexdigest()!=known['section_sha256']:
                return None
            structured=structured_records_brief(exact,index)
            if structured is not None:
                if structured[:2]!=(known['section'],known['section_sha256']):
                    return None
                line=structured[2]
            else:
                lines=[part.strip() for part in source.decode().splitlines()[1:] if part.strip()]
                if len(lines)!=1:
                    return None
                line=lines[0]
                # Only the original owner's opt-in turns a marker into an instruction.
                if line.startswith('Deliverable:'):
                    marked={(number,digest):body for number,digest,body in named_deliverables(exact,index['index'])}
                    line=marked.get((known['section'],known['section_sha256']))
                    if line is None:
                        return None
            prepared=self.prepare_brief_installer(line)
            if prepared is None:
                return None
            name,game,records,plan=prepared
            runtime=suitable_runtime()
            if runtime is None or plan!=known['plan'] or f'{name}/{name}-Setup.exe'!=known['relative_path']:
                return None
            return known['state'],(name,runtime,game,records)
        except (OSError,ValueError,TypeError):
            return None

    def _resume_authored_installer(self,token):
        try:
            row=self.store.pending_authored_installer(self.project,self.chat,token)
            if row is None:
                return None
            prepared=self.prepare_brief_installer(row['original'])
            runtime=suitable_runtime()
            if prepared is None or runtime is None:
                return None
            name,game,records,typed=prepared
            if typed!=row['plan'] or row['relative_path']!=f'{name}/{name}-Setup.exe':
                return None
            return row['state'],(name,runtime,game,records)
        except (OSError,ValueError,TypeError):
            return None

    def _resumable_installer(self,token):
        return self._resume_brief_installer(token) or self._resume_authored_installer(token)

    def can_continue(self,token):
        return not self._linked_scheduled(token) and self._resumable_installer(token) is not None

    def continue_job(self,token):
        if self._linked_scheduled(token):
            return False
        prepared=self._resumable_installer(token)
        if prepared is None:
            return False
        stage,arguments=prepared
        if stage=='interrupted' and not self.store.resolve_interruption(self.project,self.chat,token,proceed=True):
            return False
        # The worker claims the same durable job. In parallel processes, only
        # the SQLite lease winner can compile or publish.
        return self._schedule_linked(token,*arguments)

    def enqueue(self,request,*,original_request=None):
        suffix=INSTALL_REQUEST.search(request.strip())
        body=request.strip()[:suffix.start()].strip() if suffix else request
        try:
            game=memory_game_request(body)
            records=record_request(body) or record_csv_request(self.root,body)
        except (OSError,ValueError,CSVError) as error:
            return f"No app queued. {error}"
        match=REQUEST.fullmatch(body.strip())
        if match is None and game is None and records is None:
            return None
        if suffix and not (game or records):
            return 'No job created. This installer path is for Cobble-authored Windows games and records apps.'
        name=game[0] if game else records[0] if records else match[1].lower()
        runtime=suitable_runtime()
        if name in RESERVED:
            return 'No job created. Use an ordinary local app name.'
        if not runtime or self.compiler is None or not self.compiler.is_absolute() or not self.compiler.is_file():
            return 'No job created. Windows Python packaging needs the bundled local Windows runtime and compiler.'
        final=self.root/(name if suffix else name+'-windows.zip')
        if final.exists() or final.is_symlink():
            return 'No job created. I did not overwrite the existing Windows package or installer folder.'
        if suffix:
            from .tool_installer import configured_nsis
            if configured_nsis(self.nsis) is None:
                return 'No job created. Select a trusted local Windows installer compiler in Project Settings.'
        resumable_plan=None
        original=original_request or request
        try:
            # A direct setup can recover from its owner-authored order before
            # publication. External CSV input isn't part of this source-free path.
            if suffix:
                prepared=self.prepare_brief_installer(original)
                if prepared is not None and prepared[:3]==(name,game,records):
                    resumable_plan=prepared[3]
            token=self.store.register_work(self.project,self.chat,original,1,
                                           installer_path=f'{name}/{name}-Setup.exe' if suffix else None,
                                           authored_installer_plan=resumable_plan)
        except (OSError,ValueError) as error:
            return f'No app queued. {error}.'
        if resumable_plan is not None:
            self._schedule_linked(token,name,runtime,game,records)
        else:
            self.pool.submit(self.build,token,name,runtime,game,records,bool(suffix))
        if suffix:
            return Submitted(f'Job #{token} will build the Windows app, install it in a clean test folder, and check the installed app.',token)
        if game:
            return Submitted(f"Job #{token} will author and test a Windows tile-matching game with {game[2]} pairs.",token)
        if records:
            return Submitted(f'Job #{token} will build the Windows records app and test saving and reopening its records.',token)
        return Submitted(f'Job #{token} will build a Windows launcher and package standard-library Python files; I will not run the application.',token)

    def build(self,token,name,runtime,game=None,records=None,installer=False):
        lease=self.store.claim_work(token)
        if not lease:
            return
        ended=Event()
        def renew():
            while not ended.wait(20):
                if not self.store.heartbeat(token,lease):
                    return
        sleeper=Thread(target=renew,daemon=True)
        sleeper.start()
        saved=0
        try:
            with TemporaryDirectory(prefix='.cobble-python-',dir=self.root) as folder:
                stage=Path(folder)
                launch=stage/(name+'.exe')
                archive=stage/'application.pyz'
                if game:
                    author_game(archive,game[1],game[2])
                    detail='Authored the requested tile-matching game; building its Windows launcher.'
                elif records:
                    author_records(archive,records[1],records[2],records[3] if len(records)>3 else ())
                    detail='Authored the requested fields and local storage; building the Windows launcher.'
                else:
                    count=make_python_app(self.root,archive)
                    detail=f'Checked {count} Python source files; producing a native launcher without executing the project.'
                self.store.progress(token,'running','running',detail,0,lease=lease)
                source=stage/'launcher.c'
                source.write_text(LAUNCHER,encoding='ascii')
                command=[self.compiler,'cc'] if self.compiler.name.casefold()=='zig.exe' else [self.compiler]
                result=subprocess.run([*command,'-std=c11','-Wall','-Wextra','-Werror','-municode',source,'-o',launch],
                                      cwd=stage,capture_output=True,text=True,timeout=180)
                if result.returncode or not launch.is_file() or binary_kind(launch,True) is None:
                    raise RuntimeError('The native Python launcher failed to compile: '+result.stderr[:260])
                staged_runtime=stage/'runtime'
                stage_runtime(runtime,staged_runtime)
                package=stage/(name+'-windows.zip')
                with ZipFile(package,'x',compression=ZIP_DEFLATED,compresslevel=3) as target:
                    target.write(launch,launch.name)
                    target.write(archive,archive.name)
                    for file in sorted(staged_runtime.rglob('*')):
                        if file.is_file():
                            target.write(file,file.relative_to(stage).as_posix())
                with ZipFile(package) as check:
                    if (check.testzip() is not None or check.read(launch.name)!=launch.read_bytes() or
                            check.read('application.pyz')!=archive.read_bytes() or 'runtime/python.exe' not in check.namelist()):
                        raise ValueError('Reopened package did not match the verified launcher and source archive')
                if game or records:
                    checked=stage/'checked-package'
                    with ZipFile(package) as test_package:
                        test_package.extractall(checked)
                    checks=(('--self-test',GAME_SMOKE_PASS),) if game else (
                        ('--acceptance-write',WRITE_PASS),('--acceptance-reopen',READ_PASS))
                    for flag,wanted in checks:
                        smoke=subprocess.run([checked/launch.name,flag],cwd=checked,
                                             capture_output=True,text=True,timeout=40)
                        if smoke.returncode or smoke.stdout.strip()!=wanted:
                            raise RuntimeError('The authored Windows app failed its real UI check: '+smoke.stderr[:220])
                artifact=package
                if installer:
                    self.store.progress(token,'running','running',
                        'The authored app passed. Verifying a fresh installation and its complete runtime.',0,lease=lease)
                    from .tool_installer import build_checked_application_installer
                    artifact=build_checked_application_installer(stage,name,checked,checks,self.nsis)
                if not self.store.heartbeat(token,lease):
                    return
                final=(self.root/name/artifact.name) if installer else (self.root/artifact.name)
                def publish():
                    if not installer:
                        os.link(artifact,final)
                        return
                    final.parent.mkdir(exist_ok=False)
                    try:
                        os.link(artifact,final)
                    except OSError:
                        final.parent.rmdir()
                        raise
                if not self.store.publish_work(token,lease,publish):
                    return
                with artifact.open('rb') as a, final.open('rb') as b:
                    digest=file_digest(a,'sha256').hexdigest()
                    if digest!=file_digest(b,'sha256').hexdigest():
                        raise OSError('Saved Windows package did not match the checked build')
                installer_receipt=(digest,final.stat().st_size) if installer else None
                saved=1
            if installer:
                detail=f'Saved {final.name}. The installer restored every app file and passed the installed UI checks. A nonempty folder was left untouched.'
            elif game:
                detail=f'Saved {final.name}. The packaged Windows game passed its matching, reset and win checks.'
            elif records:
                detail=f'Saved {final.name}. Windows verified input validation, record saving, and search in a reopened app process.'
            else:
                detail=(f'Saved {final.name} with a native Windows launcher and local Python runtime. '
                        'Standard-library Python only; project code was not executed.')
            self.store.progress(token,'running','waiting_verification',detail,saved,lease=lease)
            if game or records:
                self.store.progress(token,'waiting_verification','complete',detail,saved,installer_receipt=installer_receipt)
        except (OSError,ValueError,RuntimeError,SyntaxError,subprocess.SubprocessError) as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:320],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            ended.set()
            sleeper.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
