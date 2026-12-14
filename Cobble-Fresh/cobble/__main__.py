"""Clean desktop entry point, with the same reception interface for diagnostics."""
import argparse
import atexit
import sys
import sqlite3
import json
import os
from pathlib import Path
from queue import Empty, SimpleQueue
from .state import State
from .model_profiles import provisioned, inventory
from .scheduled import LocalReminders
from .reception import Reception, OpenVINOChat


def work_queue_snapshot(controller):
    store, project, chat = controller.store, controller.project, controller.chat
    store.detect_expired(project, chat)
    return store.list_work(project, chat)


def scoped_work_queue(controller,projects=None):
    owners=projects.controllers() if projects is not None else (controller,)
    return tuple((owner,row) for owner in owners for row in work_queue_snapshot(owner))


def live_work_snapshot(controller, projects=None, limit=4):
    """Read unfinished work across this chat's named local projects only."""
    if not 1 <= limit <= 20:
        raise ValueError('Choose a bounded live progress list')
    owners=projects.controllers() if projects is not None else (controller,)
    total=0
    items=[]
    scopes=set()
    priority={'running':0,'queued':1,'waiting_verification':2,'interrupted':3}
    for owner in owners:
        if owner.chat!=controller.chat:
            continue
        scope=(id(owner.store),owner.project,owner.chat)
        if scope in scopes:
            continue
        scopes.add(scope)
        count,rows=owner.store.active_top_level_work(owner.project,owner.chat,limit)
        total+=count
        label=Path(owner.project).name or owner.project
        items.extend((label,row) for row in rows)
    items.sort(key=lambda pair:(priority[pair[1]['state']],-pair[1]['id']))
    return total,tuple(items[:limit])


def live_work_summary(controller,projects=None,limit=4):
    total,rows=live_work_snapshot(controller,projects,limit)
    parts=[f"{project} · Job #{row['id']}: {row['state'].replace('_',' ')}\n{row['detail']}"
           for project,row in rows]
    if total>len(rows):
        parts.append(f"{total-len(rows)} more in Work Queue.")
    return '\n\n'.join(parts) or 'No unfinished jobs in this chat.'


def open_queue(root, controller, projects=None):
    import tkinter as tk
    from tkinter import ttk
    window=tk.Toplevel(root)
    window.title('Work Queue')
    window.geometry('980x370')
    fields=('Job','Project','State','Files','Last recorded event')
    table=ttk.Treeview(window,columns=fields,show='headings',selectmode='browse')
    table.pack(fill='both',expand=True)
    for name,width in zip(fields,(58,200,118,72,462)):
        table.heading(name,text=name)
        table.column(name,width=width,stretch=name=='Last recorded event')
    feedback=tk.StringVar(window,value='')
    footer=ttk.Frame(window)
    footer.pack(fill='x')
    hint=ttk.Label(footer,textvariable=feedback)
    hint.pack(side='left',fill='x',expand=True)

    owners={}

    def selected():
        values=table.selection()
        return int(values[0]) if values else None

    def configure_actions(*_):
        ident=selected()
        owner=owners.get(ident)
        record=owner.store.latest_work(owner.project,owner.chat,ident) if owner else None
        packager=getattr(owner.work,'python_package',None) if owner else None
        resume=bool(record and owner.work is not None and (
            (record['state']=='interrupted' and owner.work.can_continue(ident)) or
            (record['state']=='queued' and packager is not None and packager.can_continue(ident))))
        start.configure(state='normal' if resume else 'disabled')
        can_cancel=record is not None and record['state'] in ('queued','running','waiting_verification','interrupted')
        cancel.configure(state='normal' if can_cancel else 'disabled')
        can_move=bool(record and record['state']=='queued' and getattr(owner.work,'projects',None)
                      and owner.store.bundles_held(owner.project,owner.chat)
                      and ident in owner.store.queued_bundle_ids(owner.project,owner.chat))
        move_first.configure(state='normal' if can_move else 'disabled')

    def refresh(*_):
        keep=selected()
        old=set(table.get_children())
        owners.clear()
        holds={}
        positions={}
        for owner,row in scoped_work_queue(controller,projects):
            ident=row['id']
            owners[ident]=owner
            key=str(ident)
            label=Path(owner.project).name or owner.project
            if owner not in holds:
                holds[owner]=owner.store.bundles_held(owner.project,owner.chat)
                positions[owner]=dict((number,rank) for rank,number in enumerate(
                    owner.store.queued_bundle_ids(owner.project,owner.chat),1)) if holds[owner] else {}
            rank=positions[owner].get(ident)
            held=row['state']=='queued' and rank is not None
            values=(ident,label,'Queued (held)' if held else row['state'],
                    f"{row['saved']}/{row['planned']}" if row['planned'] else 'Not planned',
                    f'Held bundle {rank} of {len(positions[owner])}.' if held else row['detail'])
            if key in old:
                table.item(key,values=values)
                old.remove(key)
            else:
                table.insert('','end',iid=key,values=values)
        if old:
            table.delete(*old)
        current=table.get_children()
        for i,key in enumerate(sorted(current,key=int,reverse=True)):
            table.move(key,'',i)
        if keep is not None and str(keep) in current:
            table.selection_set(str(keep))
        configure_actions()

    def choice(proceed):
        ident=selected()
        owner=owners.get(ident)
        if owner is None:
            return
        if proceed:
            changed=owner.work is not None and owner.work.continue_job(ident)
        else:
            changed=bool(owner.store.cancel_work(owner.project,owner.chat,ident))
        feedback.set(('The same job is queued to continue.' if proceed else 'Job cancelled. Previously saved files were kept.')
                     if changed else 'The job changed state or has no configured worker to continue it.')
        refresh()

    start=ttk.Button(footer,text='Continue',command=lambda:choice(True),state='disabled')
    start.pack(side='right')
    cancel=ttk.Button(footer,text='Cancel',command=lambda:choice(False),state='disabled')
    cancel.pack(side='right')
    ttk.Button(footer,text='Refresh',command=refresh).pack(side='right')
    def bundle_admission(held):
        owner=owners.get(selected(),controller)
        queue=getattr(owner.work,'projects',None)
        name=Path(owner.project).name or owner.project
        feedback.set(f'{name}: '+(queue.hold_admission(held) if queue is not None else 'No project bundle queue is configured.'))
        refresh()
    def promote_selected():
        ident=selected()
        owner=owners.get(ident)
        queue=getattr(owner.work,'projects',None) if owner else None
        if queue is not None:
            feedback.set(queue.move_bundle_first(ident))
        refresh()
    move_first=ttk.Button(footer,text='Move bundle first',command=promote_selected,state='disabled')
    move_first.pack(side='right')
    ttk.Button(footer,text='Release bundles',command=lambda:bundle_admission(False)).pack(side='right')
    ttk.Button(footer,text='Hold new bundles',command=lambda:bundle_admission(True)).pack(side='right')
    table.bind('<<TreeviewSelect>>',configure_actions)
    tick=None
    def periodic():
        nonlocal tick
        refresh()
        tick=window.after(1500,periodic)
    def stop_periodic(event):
        if event.widget is window and tick is not None:
            window.after_cancel(tick)
    window.bind('<Destroy>',stop_periodic,add='+')
    periodic()


def launch(controller, settings_root=None, gui_smoke=False, resource_job=None, projects=None):
    import tkinter as tk
    from .ui.workspace import create_workspace, DARK, LIGHT, classic_slate
    root = tk.Tk()
    root.title('Cobble')
    root.geometry('1040x670')
    root.minsize(735,460)
    menu=tk.Menu(root)
    menu.add_command(label='Work Queue',command=lambda:open_queue(root,controller,projects))
    def saved():
        from .ui.saved_chats import open_saved_chats
        open_saved_chats(root,controller.store,controller.project)
    menu.add_command(label='Saved Conversations',command=saved)


    def save_diagnostics():
        from tkinter import filedialog, messagebox
        option = messagebox.askyesnocancel(
            'Export diagnostics','Include private conversation and workflow text? Choose No for a support export without message text, paths or error details. Review any private copy before sharing.',
            parent=root
        )
        if option is None:
            return
        where=filedialog.asksaveasfilename(
            parent=root,defaultextension='.zip',filetypes=[('Diagnostic archive','*.zip')])
        if not where:
            return
        try:
            controller.store.export_diagnostics(controller.project,controller.chat,where,
                                                include_conversation=option)
        except OSError as error:
            messagebox.showerror('Diagnostics not saved',str(error),parent=root)
        else:
            messagebox.showinfo('Diagnostics saved','Saved a local archive. Nothing was uploaded.',parent=root)

    if settings_root is not None:
        settings=tk.Menu(menu,tearoff=False)
        def select_setting(key,folder=False):
            from tkinter import filedialog,messagebox
            from .workspace_settings import save_selected
            item=(filedialog.askdirectory(parent=root,mustexist=True,title='Choose workspace folder') if folder
                  else filedialog.askopenfilename(parent=root,title='Choose the compiler executable you trust'))
            if not item:
                return
            try:
                save_selected(settings_root,key,item)
            except (OSError,ValueError) as error:
                messagebox.showerror('Setting not saved',str(error),parent=root)
            else:
                messagebox.showinfo('Setting saved','Close and reopen Cobble to apply this selection.',parent=root)
        settings.add_command(label='Choose workspace…',command=lambda:select_setting('workspace',True))
        settings.add_command(label='Choose compiler…',command=lambda:select_setting('compiler'))
        settings.add_command(label='Choose Go compiler…',command=lambda:select_setting('go'))
        if sys.platform=='win32':
            settings.add_command(label='Choose .NET SDK…',command=lambda:select_setting('dotnet'))
        if sys.platform!='win32':
            settings.add_command(label='Choose Windows cross-compiler…',command=lambda:select_setting('windows_cross_compiler'))
        settings.add_command(label='Choose FFmpeg…',command=lambda:select_setting('ffmpeg'))
        settings.add_command(label='Choose FFprobe…',command=lambda:select_setting('ffprobe'))
        if sys.platform=='win32':
            settings.add_command(label='Choose NSIS installer compiler…',command=lambda:select_setting('nsis'))
            def setup_video_tools():
                from tkinter import messagebox
                from threading import Thread
                from queue import SimpleQueue, Empty
                from .tool_setup import install_video_tools
                if not messagebox.askyesno('Download local video tools?',
                        'Download the pinned open-source Windows FFmpeg and FFprobe into Cobble’s data folder? '
                        'No project files are uploaded.',parent=root):
                    return
                results=SimpleQueue()
                def work():
                    try:
                        install_video_tools(settings_root)
                    except Exception as error:
                        results.put((False,str(error)))
                    else:
                        results.put((True,'Close and reopen Cobble to use the installed video and inspection tools.'))
                def read_result():
                    try:
                        success,detail=results.get_nowait()
                    except Empty:
                        root.after(200,read_result)
                        return
                    if success:
                        messagebox.showinfo('Video tools ready',detail,parent=root)
                    else:
                        messagebox.showerror('Video setup did not complete',detail,parent=root)
                Thread(target=work,daemon=True,name='cobble-video-setup').start()
                root.after(200,read_result)
            settings.add_command(label='Install local video tools…',command=setup_video_tools)

        if controller.accounts is not None:
            def allow_repo():
                from tkinter import simpledialog,messagebox
                repo=simpledialog.askstring('GitHub read permission','Exact owner/repository to allow for this project:',parent=root)
                if not repo:
                    return
                if not messagebox.askyesno('Grant read access?',
                    'Allow Cobble to request metadata for this exact GitHub repository? No file or repo changes are allowed.',
                    parent=root):
                    return
                token=simpledialog.askstring('Optional private-repo credential',
                    'Enter an optional scoped read token, or leave blank for a public, anonymous read.',
                    parent=root,show='*')
                if token is None:
                    return
                try:
                    controller.accounts.grant(repo.strip(),token)
                except (OSError,ValueError) as exc:
                    messagebox.showerror('GitHub permission not saved',str(exc),parent=root)
                else:
                    messagebox.showinfo('GitHub read permission','Read permission recorded for this project.',parent=root)
            def revoke_repo():
                from tkinter import simpledialog,messagebox
                repo=simpledialog.askstring('Revoke GitHub read permission','Exact owner/repository to revoke:',parent=root)
                if not repo:
                    return
                try:
                    controller.accounts.revoke(repo.strip())
                except (OSError,ValueError) as exc:
                    messagebox.showerror('GitHub permission not revoked',str(exc),parent=root)
                else:
                    messagebox.showinfo('GitHub read permission','Cobble no longer has that project grant.',parent=root)
            settings.add_command(label='Allow GitHub repository metadata read…',command=allow_repo)
            if sys.platform=='win32':
                def connect_github_device():
                    from tkinter import messagebox,simpledialog
                    from queue import Empty,SimpleQueue
                    from threading import Thread
                    from .github_reader import REPO
                    from .github_device import DeviceFlow,VERIFY_URL
                    import webbrowser
                    repo=simpledialog.askstring('GitHub public read authorization',
                        'Exact owner/repository to allow for read-only public metadata:',parent=root)
                    if not repo:
                        return
                    repo=repo.strip()
                    if not REPO.fullmatch(repo) or repo.split('/')[1] in ('.','..'):
                        messagebox.showerror('Repository not accepted','Use an exact owner/repository name.',parent=root)
                        return
                    client=simpledialog.askstring('GitHub OAuth Client ID',
                        'Enter the Client ID from a GitHub OAuth app with Device Flow enabled. '
                        'Never enter its Client Secret or a password.',parent=root)
                    if not client:
                        return
                    if not messagebox.askyesno('Start public GitHub connection?',
                        f'Cobble will request no extra GitHub scopes and will use the local credential only '
                        f'for public metadata from {repo}. For private repositories, use a scoped read token.',
                        parent=root):
                        return
                    flow=DeviceFlow()
                    def background(step,callback,progress=None):
                        results=SimpleQueue()
                        def run():
                            try:
                                results.put((True,step()))
                            except Exception as error:
                                results.put((False,str(error)))
                        def read():
                            if progress is not None and not progress.winfo_exists():
                                return
                            try:
                                success,result=results.get_nowait()
                            except Empty:
                                root.after(150,read)
                                return
                            if not success:
                                if progress is not None:
                                    progress.destroy()
                                messagebox.showerror('GitHub was not connected',result,parent=root)
                            else:
                                callback(result)
                        Thread(target=run,name='cobble-github-device',daemon=True).start()
                        root.after(150,read)
                    def show(challenge):
                        if not messagebox.askokcancel('Authorize on GitHub',
                            f'Open github.com/login/device and enter {challenge.user_code}. '
                            'Approve only your own OAuth app. Cancel leaves this project unchanged.',parent=root):
                            return
                        webbrowser.open(VERIFY_URL)
                        progress=tk.Toplevel(root)
                        progress.title('Waiting for GitHub')
                        tk.Label(progress,text=f'Waiting for GitHub approval for {repo}.').pack(padx=16,pady=12)
                        tk.Button(progress,text='Cancel',command=progress.destroy).pack(pady=(0,12))
                        def schedule_poll():
                            if progress.winfo_exists():
                                background(lambda:flow.poll(challenge),received,progress)
                        def received(token):
                            if not progress.winfo_exists():
                                return
                            if token is None:
                                root.after(challenge.interval*1000,schedule_poll)
                                return
                            progress.destroy()
                            try:
                                controller.accounts.grant(repo,token)
                            except (OSError,ValueError) as error:
                                messagebox.showerror('GitHub credential not saved',str(error),parent=root)
                            else:
                                messagebox.showinfo('GitHub public read connection ready',
                                    f'Cobble can now verify metadata for {repo}. No files can be changed.',
                                    parent=root)
                        root.after(challenge.interval*1000,schedule_poll)
                    background(lambda:flow.begin(client.strip()),show)
                settings.add_command(label='Connect GitHub for public reads…',command=connect_github_device)

                active_mail=[None]
                def connect_gmail():
                    from tkinter import filedialog,messagebox
                    from threading import Event, Thread
                    from .gmail_metadata import authorize_desktop,client_values
                    import webbrowser
                    if active_mail[0] is not None:
                        messagebox.showinfo('Gmail setup running','Close or finish the existing Gmail setup first.',parent=root)
                        return
                    file=filedialog.askopenfilename(parent=root,title='Choose Google Desktop OAuth client configuration',
                                                    filetypes=[('Google client JSON','*.json')])
                    if not file:
                        return
                    try:
                        client=client_values(file)
                    except (OSError,ValueError) as error:
                        messagebox.showerror('Google client not accepted',str(error),parent=root)
                        return
                    if not messagebox.askyesno('Start Gmail metadata connection?',
                        'Google will ask for Gmail metadata access. This project can show up to five unread subject lines '
                        'in local chat when you ask. Cobble will not read bodies, send mail, or mark messages read.',parent=root):
                        return
                    from queue import Empty,SimpleQueue
                    result=SimpleQueue()
                    stop=Event();active_mail[0]=stop
                    window=tk.Toplevel(root)
                    window.title('Waiting for Google')
                    tk.Label(window,text='Authorize in your browser, then return to Cobble.').pack(padx=14,pady=12)
                    def abort():
                        stop.set();active_mail[0]=None
                        window.destroy()
                    window.protocol('WM_DELETE_WINDOW',abort)
                    tk.Button(window,text='Cancel',command=abort).pack(pady=(0,12))
                    def run():
                        try:
                            result.put((True,authorize_desktop(client,webbrowser.open,stop)))
                        except (OSError,ValueError,RuntimeError,TypeError):
                            result.put((False,None))
                    def poll():
                        if stop.is_set() or not window.winfo_exists():
                            return
                        try:
                            ok,item=result.get_nowait()
                        except Empty:
                            root.after(150,poll);return
                        window.destroy();active_mail[0]=None
                        if ok:
                            try:
                                name=controller.accounts.gmail.save(item)
                            except (OSError,ValueError):
                                messagebox.showerror('Gmail was not saved','Windows could not protect the Gmail credential.',parent=root)
                            else:
                                messagebox.showinfo('Gmail metadata connected',f'{name} is connected for this project. Try “Show unread Gmail subjects”.',parent=root)
                        else:
                            messagebox.showerror('Gmail was not connected',
                                'Check the Google consent screen, test-user access, and Gmail API settings. No local grant was changed.',parent=root)
                    Thread(target=run,name='cobble-gmail-consent',daemon=True).start()
                    root.after(150,poll)
                def disconnect_gmail():
                    from tkinter import messagebox
                    if messagebox.askyesno('Remove this local Gmail connection?',
                        'Remove the saved credential from this project? You can also revoke the grant from your Google Account.',parent=root):
                        if active_mail[0] is not None:
                            messagebox.showinfo('Gmail setup running','Cancel the open Gmail setup window first.',parent=root)
                            return
                        try:
                            controller.accounts.gmail.revoke()
                        except (OSError,ValueError):
                            messagebox.showerror('Gmail was not disconnected','The saved credential could not be removed.',parent=root)
                settings.add_command(label='Connect Gmail for unread subjects…',command=connect_gmail)
                settings.add_command(label='Remove local Gmail connection…',command=disconnect_gmail)


            settings.add_command(label='Revoke GitHub read permission…',command=revoke_repo)
        menu.add_cascade(label='Project Settings',menu=settings)
        if sys.platform=='win32' and resource_job is not None:
            from tkinter import filedialog,messagebox
            from .gaming import configured_games,set_game,wanted_game_mode
            gaming=tk.Menu(menu,tearoff=False)
            manual=tk.BooleanVar(root,value=False)
            games=()
            active=False
            rejected=None
            try:
                games=configured_games(settings_root)
            except (OSError,ValueError) as error:
                messagebox.showerror('Gaming list unavailable',str(error),parent=root)
            def add_game():
                nonlocal games
                executable=filedialog.askopenfilename(parent=root,title='Select the game executable',
                                                      filetypes=[('Windows application','*.exe')])
                if not executable:
                    return
                try:
                    games=set_game(settings_root,executable)
                except (OSError,ValueError) as error:
                    messagebox.showerror('Game not selected',str(error),parent=root)
            def clear_games():
                nonlocal games
                if messagebox.askyesno('Clear automatic gaming choices?',
                        'Cobble will no longer switch for the selected programs unless you add them again.',
                        parent=root):
                    try:
                        games=set_game(settings_root)
                    except (OSError,ValueError) as error:
                        messagebox.showerror('List not cleared',str(error),parent=root)
            def update_mode():
                nonlocal active,rejected
                desired=wanted_game_mode(manual.get(),games,active)
                if desired==active:
                    rejected=None
                if active!=desired and rejected!=desired:
                    try:
                        result=resource_job.set_gaming_mode(desired)
                    except (OSError,RuntimeError,ValueError) as error:
                        rejected=desired
                        messagebox.showerror('Windows resource setting did not change',str(error),parent=root)
                        manual.set(active)
                    else:
                        active=desired
                        root.title(f'Cobble • Gaming mode ({result["cpu_percent"]:g}% CPU cap)' if active else 'Cobble')
            def tick_mode():
                update_mode()
                root.after(2000,tick_mode)
            gaming.add_checkbutton(label='Limit Cobble to 12% CPU',variable=manual,command=update_mode)
            gaming.add_command(label='Add a game for automatic gaming mode…',command=add_game)
            gaming.add_command(label='Clear automatic gaming choices…',command=clear_games)
            menu.add_cascade(label='Gaming',menu=gaming)
            root.after(1000,tick_mode)


    menu.add_command(label='Export Diagnostics',command=save_diagnostics)
    root.configure(menu=menu)
    replies = SimpleQueue()

    def start(question):
        if not question.strip():
            return
        view.append_message('You', question)
        (projects or controller).submit(question).add_done_callback(replies.put)

    def receive():
        try:
            while True:
                future = replies.get_nowait()
                try:
                    reply = future.result()
                except Exception:
                    reply = 'I could not save or load that reply. Check the local state directory.'
                view.append_message('Receptionist', reply)
        except Empty:
            pass
        root.after(35, receive)

    if controller.documents is not None:
        def attach_documents():
            from tkinter import filedialog
            picked=filedialog.askopenfilenames(
                parent=root,title='Attach books or documents from this project',
                initialdir=str(controller.documents.workspace),
                filetypes=[('Local documents','*.txt *.md *.rst *.docx *.epub *.pdf')])
            if picked:
                view.append_message('You','Attach local documents')
                controller.attach_documents(tuple(picked)).add_done_callback(replies.put)
        menu.add_command(label='Attach Documents…',command=attach_documents)

    actions=[('Work queue',lambda:open_queue(root,controller,projects)),
             ('Saved chats',saved),('Export diagnostics',save_diagnostics)]
    if controller.documents is not None:
        actions.insert(2,('Attach documents',attach_documents))
    workspace,view=create_workspace(root,start,actions)
    workspace.pack(fill='both',expand=True)
    root.after_idle(view.focus_composer)
    appearance=tk.Menu(menu,tearoff=False)
    appearance.add_command(label='Indigo',command=lambda:workspace.apply_theme(DARK))
    appearance.add_command(label='Light',command=lambda:workspace.apply_theme(LIGHT))
    appearance.add_command(label='Classic slate',command=lambda:workspace.apply_theme(classic_slate()))
    appearance.add_command(label='Show or hide live work',command=workspace.toggle_inspector)
    menu.add_cascade(label='Appearance',menu=appearance)
    def refresh_progress():
        from concurrent.futures import Future
        if not getattr(refresh_progress,'pending',None):
            refresh_progress.pending=checks.submit(live_work_summary,controller,projects)
        task=refresh_progress.pending
        if isinstance(task,Future) and task.done():
            refresh_progress.pending=None
            try:
                workspace.set_progress(task.result())
            except Exception:
                workspace.set_progress('Local job state is temporarily unavailable.')
        root.after(750,refresh_progress)

    for frame in controller.store.history(controller.project,controller.chat):
        view.append_message('You', frame['request'])
        if frame['response']:
            view.append_message('Receptionist',frame['response'])
    root.after(35, receive)
    from concurrent.futures import ThreadPoolExecutor
    checks=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-monitor')
    pending=None

    def inspect_monitors():
        if projects is not None:
            return projects.inspect_monitors()
        return ((controller.reminders.dispatch() if controller.reminders is not None else ())+
                (controller.file_watch.check() if controller.file_watch is not None else ()))

    def monitor():
        nonlocal pending
        if pending is not None and pending.done():
            try:
                for message in pending.result():
                    view.append_message('Receptionist',message)
            except Exception:
                view.append_message('Receptionist','Local scheduled checks could not finish. The next poll will retry.')
            pending=None
        if pending is None:
            pending=checks.submit(inspect_monitors)
        root.after(1500,monitor)

    root.after(1000,monitor)
    root.after(750,refresh_progress)
    receipt={}
    if gui_smoke:
        def iterate(widget):
            for child in widget.winfo_children():
                yield child
                yield from iterate(child)
        def start_probe():
            try:
                entry=next(w for w in iterate(view) if isinstance(w,tk.Entry))
                entry.focus_force()
                entry.insert(0,'Is the installer ready?')
                entry.event_generate('<Return>')
                root.after(150,finish_probe)
            except Exception as error:
                receipt['probe_error']=str(error)
                root.destroy()
        def finish_probe():
            elements=tuple(iterate(view))
            text=next((w.get('1.0','end') for w in elements if isinstance(w,tk.Text)),'')
            canvases=tuple(w for w in elements if isinstance(w,tk.Canvas))
            receipt.update(gui_event_dispatched=('No verified installer is recorded for this project.' in text),
                           transcript_readonly=any(w['state']==tk.DISABLED for w in elements if isinstance(w,tk.Text)),
                           lattice_canvases=len(canvases),actual_window_size=[root.winfo_width(),root.winfo_height()],
                           no_work_queued=not bool(controller.store.list_work(controller.project,controller.chat)),
                           platform=sys.platform)
            root.destroy()
        root.after(150,start_probe)
    try:
        root.mainloop()
    finally:
        checks.shutdown(wait=False,cancel_futures=True)
    return receipt


def default_state_root(platform=None, env=None):
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    candidate = env.get('LOCALAPPDATA' if platform == 'win32' else 'XDG_STATE_HOME')
    home = Path.home()
    root = Path(candidate).expanduser() if candidate else (
        home/'AppData'/'Local' if platform == 'win32' else home/'.local'/'state')
    if not root.is_absolute():
        raise ValueError('The per-user Cobble state root must be absolute')
    return root/'CobbleNext'


def apply_startup_resources(platform, *, attach=None, at_exit=None):
    """Associate the application before starting inference, workers, or the UI."""
    if platform!='win32':
        return None
    if attach is None:
        from .windows_resources import cap_current_windows_process
        attach=cap_current_windows_process
    keeper=attach()
    (at_exit or atexit.register)(keeper.close)
    return keeper


def main(argv=None):
    argv=sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0]=='--release-trial':
        from .release_trial import cli
        return cli(argv[1:])
    parser = argparse.ArgumentParser(prog='cobble',epilog='Use --release-trial --help for owner-approved portable trials.')
    parser.add_argument('--state', type=Path)
    parser.add_argument('--model-dir', type=Path)
    parser.add_argument('--installed-root',type=Path,help=argparse.SUPPRESS)
    parser.add_argument('--project', default='local-project')
    parser.add_argument('--chat', default='main')
    parser.add_argument('--workspace', type=Path, help='Explicit project folder for new text documents')
    parser.add_argument('--work-model-dir', type=Path)
    parser.add_argument('--compiler',type=Path)
    parser.add_argument('--nsis',type=Path)
    parser.add_argument('--go',type=Path)
    parser.add_argument('--dotnet',type=Path)
    parser.add_argument('--windows-cross-compiler',type=Path)
    parser.add_argument('--ask', action='append', help='Ask via the same receptionist without opening a window')
    parser.add_argument('--export-diagnostics',type=Path)
    parser.add_argument('--include-conversation',action='store_true')
    parser.add_argument('--list-models',action='store_true')
    parser.add_argument('--build-info',action='store_true',help='Show the exact packaged source identity')
    parser.add_argument('--index-document')
    parser.add_argument('--search-documents')
    parser.add_argument('--image-file')
    parser.add_argument('--image-question',default='What is shown in this image?')
    parser.add_argument('--vision-model-dir',type=Path)
    parser.add_argument('--render-video-manifest')
    parser.add_argument('--video-name',default='Cobble-video.mp4')
    parser.add_argument('--video-audio')
    parser.add_argument('--ffmpeg',type=Path)
    parser.add_argument('--ffprobe',type=Path)
    parser.add_argument('--narrate-script')
    parser.add_argument('--narration-name',default='Cobble-narration.wav')
    parser.add_argument('--dispatch-due',action='store_true')
    parser.add_argument('--show-workspace-settings',action='store_true')
    parser.add_argument('--disposable-usage',action='store_true')
    parser.add_argument('--import-legacy-chat',type=Path)
    parser.add_argument('--legacy-project')
    parser.add_argument('--legacy-chat')
    parser.add_argument('--check-windows-resource-policy',action='store_true',
                        help='Apply and query the aggregate Windows cap for this diagnostic process')
    parser.add_argument('--check-windows-gaming-policy',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--gui-smoke',action='store_true',help='Open the native window once in a fresh test state')
    args = parser.parse_args(argv)
    if args.build_info:
        from pkgutil import get_data
        try:
            payload=get_data('cobble','build-info.json')
        except OSError:
            payload=None
        print(json.dumps(json.loads(payload) if payload else {'format':1,'source_commit':None,
                         'app_source_sha256':None,'source_checkout':True}))
        return 0
    if args.check_windows_resource_policy or args.check_windows_gaming_policy:
        from .windows_resources import cap_current_windows_process
        try:
            job=cap_current_windows_process()
        except OSError as error:
            print(json.dumps({'native_windows_policy_verified':False,'reason':str(error)}))
            return 1
        try:
            if args.check_windows_gaming_policy:
                normal=job.snapshot()
                gaming=job.set_gaming_mode(True)
                restored=job.set_gaming_mode(False)
                verified=(normal['cpu_percent']==40 and gaming['cpu_percent']==12 and
                          restored['cpu_percent']==40 and
                          normal['job_commit_bytes']==gaming['job_commit_bytes']==restored['job_commit_bytes'])
                print(json.dumps({'native_gaming_policy_verified':verified,
                                  'normal':normal,'gaming':gaming,'restored':restored}))
                return 0 if verified else 1
            else:
                print(json.dumps({'native_windows_policy_verified':True,'limits':job.snapshot()}))
            return 0
        finally:
            job.close()
    if args.gui_smoke and (args.state is None or args.state.exists()):
        parser.error('GUI smoke requires an explicitly named fresh test SQLite path')
    filename = args.state if args.state is not None else default_state_root()/'state.sqlite'
    from .workspace_settings import effective
    try:
        selected=effective(filename.parent,workspace=args.workspace,compiler=args.compiler,
                           windows_cross_compiler=args.windows_cross_compiler,ffmpeg=args.ffmpeg,ffprobe=args.ffprobe,nsis=args.nsis,go=args.go,dotnet=args.dotnet,
                           installed_root=args.installed_root)
    except (OSError,ValueError) as error:
        parser.error(f'Cobble workspace settings could not be loaded: {error}')
    args.workspace,args.compiler,args.windows_cross_compiler=(
        selected[key] for key in ('workspace','compiler','windows_cross_compiler'))
    if sys.platform=='win32' and (selected['ffmpeg'] is None or selected['ffprobe'] is None):
        from .tool_setup import installed_video_tools
        available=installed_video_tools(filename.parent)
        for field in ('ffmpeg','ffprobe'):
            if selected[field] is None:
                selected[field]=available.get(field)
    args.ffmpeg,args.ffprobe=selected['ffmpeg'],selected['ffprobe']
    if args.show_workspace_settings:
        print(json.dumps({key:str(value) if value is not None else None for key,value in selected.items()}))
        return 0
    if args.list_models:
        print(json.dumps(inventory(filename.parent),ensure_ascii=True,indent=2),flush=True)
        return 0
    try:
        process_resource_job=apply_startup_resources(sys.platform)
    except OSError as error:
        print('Cobble could not apply its aggregate Windows resource policy. '
              f'Work and models were not started: {error}',file=sys.stderr)
        return 1
    model = args.model_dir or provisioned(filename.parent,'receptionist')
    store = State(filename)
    from threading import Lock
    from .work import PlainTextModel
    worker_model=args.work_model_dir or provisioned(filename.parent,'technical')
    technical=PlainTextModel(worker_model,platform=sys.platform) if worker_model is not None else None
    if technical is not None:
        # ThreadPoolExecutor joins existing command-line work before normal
        # atexit handlers. Do not kill a live model just because CLI printed
        # the queue acknowledgment.
        atexit.register(technical.close)
    technical_admission=Lock()
    vision_admission=Lock()
    from .chat_process import ChatProcess
    chat_engine=ChatProcess(model) if sys.platform=='win32' else OpenVINOChat(model)
    recall_model=provisioned(filename.parent,'recall')
    from .memory_workers import create_recall_engine
    recall_engine=create_recall_engine(recall_model,sys.platform)

    def make_reception(workspace,project,chat):
        work=None
        documents=watcher=storage=folder=None
        if workspace is not None:
            from .work import DocumentWorker
            folder=workspace.resolve(strict=True)
            project=str(folder)
            from .storage import DisposableStorage
            storage=DisposableStorage(store,project,folder)
            from .file_watch import FileWatcher
            watcher=FileWatcher(store,project,chat,folder)
            from .document_index import DocumentIndex
            try:
                documents=DocumentIndex(store,project,chat,folder)
            except sqlite3.OperationalError:
                if args.index_document or args.search_documents:
                    parser.error('The local SQLite runtime does not support the document index')
            docs=software=formula=planner=admission=None
            if args.compiler is not None and (sys.platform.startswith('linux') or sys.platform=='win32'):
                from .formula_build import FormulaWorker
                formula=FormulaWorker(store,project,chat,folder,str(args.compiler),args.windows_cross_compiler,selected['nsis'])
            if technical is not None:
                from .software_work import ScalarCoder, SoftwareWorker
                admission=technical_admission
                planner=technical
                docs=DocumentWorker(store,project,chat,folder,technical,admission)
                if formula is not None:
                    software=SoftwareWorker(store,project,chat,folder,ScalarCoder(technical),str(args.compiler),
                                            admission,args.windows_cross_compiler)
            from .software_work import WorkHub
            from .web_report import WebReportWorker
            from .media_work import MediaWorker
            from .project_bundle import ProjectBundle
            from .graphic_card import CardWorker
            from .vision_work import VisualWorker
            from .csharp_build import CSharpWorker
            from .go_build import GoWorker
            from .python_package import PythonPackager
            from .source_dispatch import SourceDispatch
            from .native_source import NativeSourceWorker
            from .spreadsheet import WorkbookWorker
            workbook=WorkbookWorker(store,project,chat,folder)
            web=WebReportWorker(store,project,chat,folder)
            media=MediaWorker(store,project,chat,folder,args.ffmpeg,args.ffprobe)
            vision_model=args.vision_model_dir or provisioned(filename.parent,'vision')
            cards=CardWorker(store,project,chat,folder,vision_model,vision_admission)
            visual=VisualWorker(store,project,chat,folder,vision_model,vision_admission)
            project_builder=ProjectBundle(store,project,chat,folder,formula=formula,video=media,report=web,card=cards,
                                          vision=visual if vision_model else None,planner=planner,admission=admission,workbook=workbook)
            go=GoWorker(store,project,chat,folder,selected['go'])
            python_package=PythonPackager(store,project,chat,folder,args.compiler,selected['nsis'])
            csharp=CSharpWorker(store,project,chat,folder,selected['dotnet'])
            dispatch=SourceDispatch(folder,go=go,python=python_package,csharp=csharp,
                    native=NativeSourceWorker(store,project,chat,folder,args.compiler,args.windows_cross_compiler))
            from .commission import CommissionWorker
            from .self_repair_work import SelfRepairWorker
            from .book_review import BookReview
            book=BookReview(store,project,chat,documents,technical,technical_admission) if documents is not None else None
            work=WorkHub(docs,software,formula,web,media,project_builder,cards,go,python_package,csharp,visual,dispatch,
                         book=book,spreadsheet=workbook,
                         commission=CommissionWorker(store,project,chat,project_builder,python_package),
                         self_repair=SelfRepairWorker(store,project,chat,folder,technical,technical_admission))
        from .account_registry import Accounts
        accounts=Accounts(store,project)
        from .memory_workers import RecallWorkers
        recall_workers=RecallWorkers(store,project,chat,recall_engine)
        controller = Reception(store,project,chat,chat_engine,work=work,documents=documents,
                               reminders=LocalReminders(store,project,chat,workspace=folder),file_watch=watcher,storage=storage,accounts=accounts,
                               recall_workers=recall_workers)
        return controller,folder,project,documents,watcher,storage

    controller,folder,project,documents,watcher,storage=make_reception(args.workspace,args.project,args.chat)
    from .project_dispatch import ProjectDispatch
    current_packager=getattr(controller.work,'python_package',None)
    projects=ProjectDispatch(controller,lambda target:make_reception(target,str(target),args.chat)[0],
                             registry=store,check_new=current_packager.check_new_project if current_packager else None)
    if args.dispatch_due or (not args.ask and not any((
        args.disposable_usage,args.import_legacy_chat,args.narrate_script,args.render_video_manifest,
        args.image_file,args.index_document,args.search_documents,args.export_diagnostics,args.gui_smoke,
    ))):
        projects.restore()
    try:
        if args.disposable_usage:
            if storage is None:
                parser.error('Disposable folder inspection needs a selected project')
            print(json.dumps(storage.usage(),ensure_ascii=True))
        elif args.import_legacy_chat:
            if not args.legacy_project or not args.legacy_chat:
                parser.error('Specify the one historical project and conversation to copy')
            from .legacy_import import import_chat
            print(json.dumps(import_chat(store,args.import_legacy_chat,old_project=args.legacy_project,
                old_chat=args.legacy_chat,new_project=project,new_chat=args.chat),ensure_ascii=True))
        elif args.dispatch_due:
            print(json.dumps(projects.inspect_monitors(),ensure_ascii=True),flush=True)
        elif args.narrate_script:
            if args.workspace is None:
                parser.error('Narration requires an explicit project workspace')
            from .speech_local import narrate
            print(json.dumps(narrate(folder,args.narrate_script,args.narration_name,ffmpeg=args.ffmpeg),ensure_ascii=True))
        elif args.render_video_manifest:
            if args.workspace is None:
                parser.error('A video manifest needs an explicitly selected project workspace')
            from .video import Scene,VideoRenderer,local_file
            manifest=local_file(folder,args.render_video_manifest,{'.json'})
            if manifest.stat().st_size>8*1024*1024:
                parser.error('Split very large video manifests into stages')
            values=json.loads(manifest.read_bytes())
            scenes=tuple(Scene(**row) for row in values)
            result=VideoRenderer(folder,args.ffmpeg,args.ffprobe).render(scenes,args.video_name,audio=args.video_audio)
            print(json.dumps(result,ensure_ascii=True),flush=True)
        elif args.image_file:
            if args.workspace is None:
                parser.error('Local image inspection requires an explicit project workspace')
            vision=args.vision_model_dir or provisioned(filename.parent,'vision')
            if vision is None:
                parser.error('No verified local image model is configured')
            from .vision import analyze_image
            print(json.dumps(analyze_image(folder,args.image_file,args.image_question,vision),
                             ensure_ascii=True),flush=True)
        elif args.index_document or args.search_documents:
            if documents is None:
                parser.error('Local document access needs an explicitly chosen project workspace')
            if args.index_document:
                print(json.dumps(documents.index(args.index_document),ensure_ascii=True),flush=True)
            if args.search_documents:
                query=documents.search(args.search_documents)
                print(json.dumps(query,ensure_ascii=True),flush=True)
        elif args.export_diagnostics:
            report=store.export_diagnostics(project,args.chat,args.export_diagnostics,
                                            include_conversation=args.include_conversation)
            print(json.dumps(report,ensure_ascii=True),flush=True)
        elif args.ask:
            for question in args.ask:
                response = projects.submit(question).result()
                print(json.dumps({'request': question, 'response': response}, ensure_ascii=True), flush=True)
        else:
            if args.gui_smoke:
                try:
                    receipt=launch(controller,settings_root=None,gui_smoke=True)
                except Exception as error:
                    print(json.dumps({'gui_verified':False,'reason':str(error)}))
                    return 1
                verified=bool(receipt.get('gui_event_dispatched') and receipt.get('transcript_readonly')
                              and receipt.get('no_work_queued') and receipt.get('lattice_canvases',0)>=3)
                print(json.dumps({'gui_verified':verified,'receipt':receipt}))
                return 0 if verified else 1
            launch(controller,settings_root=filename.parent,resource_job=process_resource_job,projects=projects)
    finally:
        if args.ask and controller.work and controller.work.book:
            controller.work.book.wait()
        if isinstance(chat_engine,ChatProcess):
            chat_engine.close()
        if isinstance(recall_engine,ChatProcess):
            recall_engine.close()
        if technical is not None and not args.ask:
            technical.close()
        projects.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
