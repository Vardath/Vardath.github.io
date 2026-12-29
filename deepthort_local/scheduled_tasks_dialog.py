"""Explicit user interface for one-time scheduled conversation requests."""
from __future__ import annotations
import time
import re
import json
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from .lattice_ui import fit_dialog
from .scheduled_tasks import utc_stamp,MAX_DELAY,MIN_INTERVAL,MAX_OCCURRENCES,INDEFINITE,PAGE_SIZE

def remaining_label(value):
    return 'Until cancelled' if value==INDEFINITE else str(value)

def show_history(parent,title,load,format_row,*,key='due_utc',page_size=30):
    """Browse immutable occurrence identities without OFFSET drift on new arrivals."""
    dialog=tk.Toplevel(parent);dialog.title(title);fit_dialog(dialog,800,480);dialog.transient(parent)
    panel=ttk.Frame(dialog);panel.pack(fill='both',expand=True,padx=8,pady=8)
    from .lattice_ui import scroll_text
    view=tk.Text(panel,wrap='word',state='disabled');scroll_text(panel,view)
    cursors=[None];rows=[]
    bar=ttk.Frame(dialog);bar.pack(fill='x',padx=8,pady=6)
    def refresh():
        nonlocal rows
        rows=load(cursors[-1])
        view.configure(state='normal');view.delete('1.0','end')
        view.insert('1.0','\n\n'.join(format_row(row) for row in rows) or 'No records on this page.')
        view.configure(state='disabled')
        previous.configure(state='normal' if len(cursors)>1 else 'disabled')
        following.configure(state='normal' if len(rows)==page_size else 'disabled')
        status.configure(text=f'Page {len(cursors)} — {len(rows)} records')
    def older():
        if len(rows)==page_size:cursors.append(rows[-1][key]);refresh()
    def newer():
        if len(cursors)>1:cursors.pop();refresh()
    def latest():
        cursors[:]=[None];refresh()
    previous=ttk.Button(bar,text='Newer',command=newer);previous.pack(side='left')
    status=ttk.Label(bar);status.pack(side='left',padx=8)
    following=ttk.Button(bar,text='Older',command=older);following.pack(side='left')
    ttk.Button(bar,text='Latest / refresh',command=latest).pack(side='left',padx=8)
    ttk.Button(bar,text='Close',command=dialog.destroy).pack(side='right')
    refresh();dialog.grab_set()
    try:parent.wait_window(dialog)
    finally:
        if parent.winfo_exists():parent.grab_set()

def conversation_intent(original):
    """Recognize explicit scheduling requests, not capability questions."""
    if not isinstance(original,str):return None
    text=re.sub(r'^please\s+','',original.strip(),flags=re.I)
    if not text or text.endswith('?'):return None
    lead=re.match(r'^(?:schedule(?:\s+a\s+task\s+to)?|set\s+(?:a\s+)?reminder\s+to)\s+(.+)$',text,re.I|re.S)
    task=lead.group(1) if lead else text
    if not lead and not re.match(r'^(?:remind\s+me\s+to|check|read|review|send|publish|post|upload|download|fetch|monitor|run|generate|create|update|back\s+up|summari[sz]e|research|email|keep\s+me\s+(?:updated|informed)|give\s+me\s+(?:progress\s+)?(?:updates|reports))\b',task,re.I):return None
    fixed=re.fullmatch(r'(.+?)\s+every\s+([1-9][0-9]*)\s+(minute|hour|day|week)s?(?:\s+starting\s+(.+))?',task,re.I|re.S)
    if fixed:
        try:interval=int(fixed[2])*{'minute':60,'hour':3600,'day':86400,'week':604800}[fixed[3].lower()]
        except ValueError:return None
        return {'task':fixed[1].strip(),'phrase':fixed[4],'interval_seconds':interval,'wall_clock':None}
    colloquial=re.fullmatch(
        r'(.+?)\s+((?:every\s+half(?:[-\s]+an)?[-\s]+hour)|(?:half[-\s]+hourly)|every\s+hour|hourly)(?:\s+starting\s+(.+))?',
        task,re.I|re.S)
    if colloquial:
        interval=1800 if 'half' in colloquial[2].lower() else 3600
        return {'task':colloquial[1].strip(),'phrase':colloquial[3],'interval_seconds':interval,'wall_clock':None}
    daily=re.fullmatch(r'(.+?)\s+(every\s+(?:day|morning|evening|night)|daily)(?:\s+at\s+(.+))?',task,re.I|re.S)
    if daily:return {'task':daily[1].strip(),'phrase':daily[3],'interval_seconds':None,'wall_clock':daily[2].lower()}
    named_weekly=re.fullmatch(r'(.+?)\s+every\s+(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)(?:\s+at\s+(.+))?',task,re.I|re.S)
    if named_weekly:
        day=named_weekly[2].capitalize()
        phrase=day+' at '+named_weekly[3] if named_weekly[3] else None
        return {'task':named_weekly[1].strip(),'phrase':phrase,'interval_seconds':None,'wall_clock':'weekly','weekday':('Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday').index(day)}
    calendar=re.fullmatch(r'(.+?)\s+(weekly|monthly|every\s+week|every\s+month)(?:\s+starting\s+(.+))?',task,re.I|re.S)
    if calendar:
        cadence='weekly' if calendar[2].lower() in ('weekly','every week') else 'monthly'
        return {'task':calendar[1].strip(),'phrase':calendar[3],'interval_seconds':None,'wall_clock':cadence}
    once=re.fullmatch(r'(.+?)\s+(in\s+[1-9][0-9]*\s+(?:minutes?|hours?|days?|weeks?)|(?:today|tomorrow|tonight)(?:\s+at\s+.+)?|(?:on|for)\s+.+|at\s+.+)',task,re.I|re.S)
    if once and (lead or re.match(r'^remind\s+me\s+to\b',task,re.I)):
        return {'task':once[1].strip(),'phrase':re.sub(r'^(?:on|for)\s+','',once[2],flags=re.I),'interval_seconds':None,'wall_clock':None}
    if lead:return {'task':task,'phrase':None,'interval_seconds':None,'wall_clock':None}
    return None

def offer_from_chat(app,original):
    """Save through the existing scheduler, never run the task immediately."""
    spec=conversation_intent(original)
    if spec is None:return False
    if app.attachments or app.imported_spec_source:
        messagebox.showwarning('Schedule not saved','Scheduling attached/imported files is not supported yet. The composer is unchanged.',parent=app)
        return True
    project=app._project_key();chat=app.current_chat
    if not chat or chat not in {i for i,_ in app.chats.list(project)}:
        messagebox.showwarning('Schedule unavailable','Open a chat first.',parent=app);return True
    cadence=spec['wall_clock']
    local_weekly=cadence=='weekly';local_monthly=cadence=='monthly'
    local_daily=cadence is not None and not (local_weekly or local_monthly)
    base=int(time.time())
    phrase=spec['phrase']
    if not phrase:
        phrase=simpledialog.askstring('First occurrence','When should the first request run? The first local date anchors weekly or monthly recurrence.',parent=app)
        if not phrase:return True
    zone=simpledialog.askstring('Timezone','Enter local, UTC or an IANA timezone:',initialvalue='local',parent=app)
    if not zone:return True
    from .intelligence_temporal import preview
    try:
        observed=preview(phrase,base,zone.strip())
        interval=spec['interval_seconds']
        from datetime import datetime
        local=datetime.fromisoformat(observed['local_iso'])
        if local_weekly and 'weekday' in spec and local.weekday()!=spec['weekday']:
            raise ValueError('First occurrence must match the requested weekday')
        if local_weekly:duration=f'Weekly on {local.strftime("%A")} at the confirmed local wall time until cancelled.'
        elif local_monthly:duration=f'Monthly on local day {local.day}, or the last day of a shorter month, at the confirmed local wall time until cancelled.'
        elif local_daily:duration='Daily at the confirmed local wall time until cancelled.'
        else:duration='Once' if interval is None else f'Every {interval//60} elapsed minutes until cancelled (not a local wall-clock rule)'
        if cadence is not None:duration+=' Missing or repeated daylight-saving times are skipped; missed occurrences coalesce.'
        if not messagebox.askyesno('Confirm schedule',
            f"Request: {spec['task']}\nFirst due: {observed['local_iso']} ({observed['zone']})\nUTC: {utc_stamp(observed['due_utc'])}\n{duration}\n\nSave this conversation schedule? No tool or build execution is approved.",parent=app):return True
        if app._project_key()!=project or app.current_chat!=chat:
            raise ValueError('Workspace changed; retry in the intended chat')
        ident=app.scheduled_tasks.create(project,chat,spec['task'],observed['due_utc'],user_approved=True,
            interval_seconds=interval,occurrences=None if interval is not None or cadence is not None else 1,
            original_request=original,time_interpretation=observed,local_daily=local_daily,local_weekly=local_weekly,local_monthly=local_monthly)
    except (ValueError,OSError,RuntimeError) as exc:
        messagebox.showwarning('Schedule not saved',str(exc),parent=app);return True
    app.input.delete('1.0','end')
    app._clear_imported_specification()
    app._log(f'Scheduled conversation #{ident} saved; no executable job queued.')
    app.status.set(f'Schedule #{ident} saved. First due: {utc_stamp(observed["due_utc"])}')
    return True

def show(app):
    project=app._project_key();chat=app.current_chat
    if not chat or chat not in {i for i,_ in app.chats.list(project)}:
        messagebox.showwarning('Schedule unavailable','Open a chat first.',parent=app);return
    store=app.scheduled_tasks
    dialog=tk.Toplevel(app);dialog.title('Scheduled conversation requests');fit_dialog(dialog,800,440)
    dialog.transient(app)
    ttk.Label(dialog,text='One-time or recurring local requests. Missed intervals are coalesced, not replayed. Runs only while dispatch is available; no new file/tool authority.',wraplength=770).pack(anchor='w',padx=8,pady=6)
    tree=ttk.Treeview(dialog,columns=('due','state','remaining','request','prompt'),show='headings',selectmode='browse')
    for key,label,width in (('due','Due (UTC)',180),('state','State',85),('remaining','Remaining',80),('request','Latest request',95),('prompt','Prompt',340)):
        tree.heading(key,text=label);tree.column(key,width=width,stretch=key=='prompt')
    tree.pack(fill='both',expand=True,padx=8,pady=6)
    details=tk.Text(dialog,height=5,wrap='word',state='disabled');details.pack(fill='x',padx=8,pady=4)
    page=0;visible=[]
    def refresh():
        nonlocal page,visible
        visible=store.rows(project,chat,offset=page*PAGE_SIZE)
        if not visible and page:
            page-=1;visible=store.rows(project,chat,offset=page*PAGE_SIZE)
        tree.delete(*tree.get_children())
        for row in visible:
            tree.insert('','end',iid=str(row['id']),values=(utc_stamp(row['due_utc']),'paused' if row['state']=='scheduled' and row['pause_reason'] else row['state'],
                remaining_label(row['remaining_runs']) if row['state']=='scheduled' else '',row['request_id'] or '',row['prompt'][:100].replace('\n',' ')))
        page_label.configure(text=f'Page {page+1}')
        prev_button.configure(state='normal' if page else 'disabled')
        next_button.configure(state='normal' if len(visible)==PAGE_SIZE else 'disabled')
    def turn_page(delta):
        nonlocal page
        page=max(0,page+delta);refresh()
    def select(_=None):
        sel=tree.selection()
        row=next((r for r in visible if sel and str(r['id'])==sel[0]),None)
        details.configure(state='normal');details.delete('1.0','end')
        if row:
            details.insert('1.0',row['prompt'])
            if row['pause_reason']:details.insert('end','\n\nPaused: '+row['pause_reason'].replace('_',' '))
            if row['original_request']:details.insert('end','\n\nOriginal scheduling request: '+row['original_request'])
            if row['time_interpretation']:
                observed=json.loads(row['time_interpretation'])
                details.insert('end',f"\nOriginal confirmed time: {observed['local_iso']} ({observed['zone']}) — {observed['phrase']}")
            if row['daily_zone'] is not None:
                seconds=row['daily_seconds']
                import calendar
                cadence='Daily'
                if row['local_weekday'] is not None:cadence='Weekly on '+calendar.day_name[row['local_weekday']]
                if row['local_monthday'] is not None:cadence=f"Monthly on day {row['local_monthday']} (last day if shorter)"
                details.insert('end',f"\n\n{cadence} at {seconds//3600:02d}:{seconds//60%60:02d}:{seconds%60:02d} ({row['daily_zone']}); missing/repeated local times skipped; remaining: {remaining_label(row['remaining_runs'])}.")
            if row['interval_seconds']:
                details.insert('end',f"\n\nCadence: {row['interval_seconds']//60} minutes; admitted: {row['released_count']}; remaining: {remaining_label(row['remaining_runs'])}.")
            if row['calendar_months'] is not None:
                details.insert('end',f"\n\nCalendar cadence: every {row['calendar_months']} month(s), anchored to {utc_stamp(row['calendar_anchor_utc'])}; remaining: {remaining_label(row['remaining_runs'])}.")
            if row['cron_expression'] is not None:
                details.insert('end',f"\n\nUTC cron: {row['cron_expression']}; remaining: {remaining_label(row['remaining_runs'])}.")
            for occurrence in store.occurrences(row['id'],project,chat)[:5]:
                details.insert('end',f"\n{utc_stamp(occurrence['released_utc'])}: request #{occurrence['request_id']} [{occurrence['request_state'] or 'missing'}]")
        details.configure(state='disabled')
    def add(recurring=False,monthly=False,cron=False):
        if app._project_key()!=project or chat not in {i for i,_ in app.chats.list(project)}:
            messagebox.showwarning('Workspace changed','Reopen schedule management in the desired chat.',parent=dialog);return
        prompt=simpledialog.askstring('Schedule a conversation','Exact request to submit later (no attachments):',parent=dialog,
                                       initialvalue=app.input.get('1.0','end').strip()[:8000])
        if not prompt:return
        interval=None;months=None;expression=None;occurrences=1;interpretation=None
        if cron:
            from .intelligence_cron import canonical,verified_next
            raw=simpledialog.askstring('UTC cron schedule','Minute hour day month weekday (e.g. 0 8 * * 1-5):',parent=dialog)
            if raw is None:return
            try:expression=canonical(raw)
            except ValueError as exc:
                messagebox.showwarning('Invalid cron expression',str(exc),parent=dialog);return
        elif monthly:
            from .intelligence_calendar import parse_utc_due
            raw=simpledialog.askstring('First occurrence','Enter UTC date/time (YYYY-MM-DD HH:MM):',parent=dialog)
            if raw is None:return
            try:due=parse_utc_due(raw)
            except ValueError as exc:
                messagebox.showwarning('Invalid first occurrence',str(exc),parent=dialog);return
            months=simpledialog.askinteger('Calendar cadence','Repeat every how many calendar months (1–12)?',minvalue=1,maxvalue=12,parent=dialog)
            if months is None:return
        else:
            raw=simpledialog.askstring('When to submit','Minutes from now, or a date phrase (e.g. tomorrow at 9 AM):',parent=dialog)
            if raw is None:return
            raw=raw.strip()
            if raw.isascii() and raw.isdecimal():
                try:minutes=int(raw)
                except ValueError:minutes=0
                if not 1<=minutes<=(MAX_DELAY-int(time.time()))//60:
                    messagebox.showwarning('Invalid delay','Choose a representable future UTC time.',parent=dialog);return
            else:
                from .intelligence_temporal import preview
                zone=simpledialog.askstring('Timezone','Enter local, UTC, or an IANA timezone such as Australia/Brisbane:',initialvalue='local',parent=dialog)
                if zone is None:return
                try:interpretation=preview(raw,int(time.time()),zone.strip())
                except (ValueError,OSError) as exc:
                    messagebox.showwarning('Date interpretation unavailable',str(exc),parent=dialog);return
                due=interpretation['due_utc']
            if recurring:
                every=simpledialog.askinteger('Repeat interval','Minutes between scheduled requests (at least 1):',
                    minvalue=MIN_INTERVAL//60,maxvalue=MAX_DELAY//60,parent=dialog)
                if every is None:return
                interval=every*60
        if recurring or monthly or cron:
            forever=messagebox.askyesnocancel('Recurrence duration','Repeat until cancelled? Choose No to enter a finite count.',parent=dialog)
            if forever is None:return
            if forever:occurrences=None
            else:
                occurrences=simpledialog.askinteger('Occurrence limit','Maximum actual requests (at least 2):',
                    minvalue=2,maxvalue=MAX_OCCURRENCES,parent=dialog)
                if occurrences is None:return
        now=int(time.time())
        if cron:
            try:due=verified_next(expression,now)
            except (ValueError,OSError) as exc:
                messagebox.showwarning('Cron calculation unavailable',str(exc),parent=dialog);return
        elif not monthly and interpretation is None:due=now+minutes*60
        duration='until cancelled' if occurrences is None else f'up to {occurrences} actual requests'
        cadence=(f'Repeat every {interval//60} minutes, {duration}. Missed intervals are coalesced; never overlap pending requests. A failed or cancelled previous request pauses future releases for review.' if recurring else 'One-time request.')
        if monthly:
            cadence=f'Repeat every {months} calendar month(s) in UTC, on the original day or the last day of a shorter month, {duration}. Missed occurrences are coalesced; no overlapping requests. A failed or cancelled previous request pauses future releases for review.'
        if cron:
            cadence=f'UTC cron: {expression}; {duration}. Missed occurrences are coalesced, requests never overlap, and a failed or cancelled request pauses future releases for review.'
        local_preview='' if interpretation is None else f"Interpreted '{interpretation['phrase']}' as {interpretation['local_iso']} ({interpretation['zone']}).\n"
        if not messagebox.askyesno('Confirm schedule',
            f'{local_preview}First due: {utc_stamp(due)}\n{cadence}\n\nSubmit this exact conversation request when dispatch is available?\n\n{prompt}\n\nNo build or tool execution is approved.',parent=dialog):return
        try:
            store.create(project,chat,prompt,due,user_approved=True,interval_seconds=interval,occurrences=occurrences,calendar_months=months,cron_expression=expression,time_interpretation=interpretation)
            refresh()
        except (ValueError,OSError) as exc:messagebox.showwarning('Schedule not saved',str(exc),parent=dialog)
    def cancel():
        sel=tree.selection()
        if not sel:return
        if messagebox.askyesno('Cancel schedule','Cancel all future occurrences of this schedule? Released requests remain in the normal chat.',parent=dialog):
            if not store.cancel(int(sel[0]),project,chat):
                messagebox.showinfo('Already released or cancelled','Use normal chat controls for a released request.',parent=dialog)
            refresh()
    def selected():
        sel=tree.selection()
        return next((r for r in visible if sel and str(r['id'])==sel[0]),None)
    def history():
        row=selected()
        if not row:return
        ident=row['id']
        show_history(dialog,'Scheduled occurrence history',
            lambda before:store.occurrences(ident,project,chat,before=before),
            lambda r:f"{utc_stamp(r['due_utc'])} due | released {utc_stamp(r['released_utc'])} | request #{r['request_id']} [{r['request_state'] or 'missing'}]",
            page_size=PAGE_SIZE)
    def pause():
        row=selected()
        if row:store.pause(row['id'],project,chat);refresh()
    def resume():
        row=selected()
        if not row:return
        try:
            store.resume(row['id'],project,chat)
        except ValueError as exc:
            if not messagebox.askyesno('Review prior request',str(exc)+'\n\nResume future occurrences only after reviewing the previous request? It will not be replayed.',parent=dialog):return
            store.resume(row['id'],project,chat,acknowledge_failure=True)
        refresh()
    def edit():
        row=selected()
        if not row or row['state']!='scheduled':return
        prompt=simpledialog.askstring('Edit future request','Exact prompt for future occurrences:',initialvalue=row['prompt'],parent=dialog)
        if prompt is None:return
        from .intelligence_calendar import parse_utc_due
        raw=simpledialog.askstring('Next occurrence','Enter future UTC date/time (YYYY-MM-DD HH:MM). Existing cadence and remaining count are preserved.',initialvalue=utc_stamp(row['due_utc'])[:16],parent=dialog)
        if raw is None:return
        try:
            due=parse_utc_due(raw)
            if messagebox.askyesno('Confirm edit',f'Future request: {prompt}\nNext due: {utc_stamp(due)}\nAlready released requests remain unchanged.',parent=dialog):
                store.edit(row['id'],project,chat,prompt,due,user_approved=True);refresh()
        except (ValueError,OSError) as exc:messagebox.showwarning('Edit not saved',str(exc),parent=dialog)
    tree.bind('<<TreeviewSelect>>',select)
    bar=ttk.Frame(dialog);bar.pack(fill='x',padx=8,pady=8)
    for label,action in (('One-time…',add),('Recurring…',lambda:add(True)),('Calendar monthly…',lambda:add(monthly=True)),('UTC cron…',lambda:add(cron=True)),('Cancel selected',cancel),('Refresh',refresh),('Close',dialog.destroy)):
        ttk.Button(bar,text=label,command=action).pack(side='left',padx=3)
    controls=ttk.Frame(dialog);controls.pack(fill='x',padx=8,pady=4)
    for label,action in (('Pause selected',pause),('Resume selected',resume),('Edit future request',edit),('Full history…',history)):
        ttk.Button(controls,text=label,command=action).pack(side='left',padx=3)
    paging=ttk.Frame(dialog);paging.pack(fill='x',padx=8,pady=4)
    prev_button=ttk.Button(paging,text='Previous page',command=lambda:turn_page(-1));prev_button.pack(side='left')
    page_label=ttk.Label(paging,text='Page 1');page_label.pack(side='left',padx=8)
    next_button=ttk.Button(paging,text='Next page',command=lambda:turn_page(1));next_button.pack(side='left')
    refresh();dialog.grab_set();app.wait_window(dialog)
