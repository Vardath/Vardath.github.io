"""Non-blocking, opt-in GPT watchdog UI; closes cleanly without touching work."""
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from .gpt_watchdog import Session, snapshot, validate_settings, WatchdogError
from .developer_status import status
from .lattice_ui import fit_dialog


def show(app, state):
    existing = getattr(app, '_gpt_watchdog_dialog', None)
    if existing is not None and existing.winfo_exists():
        existing.deiconify()
        existing.lift()
        return
    project, chat = app._project_key(), app.current_chat
    jobs_path, requests_path = app.jobs.path, app.conversations.path
    dlg = tk.Toplevel(app)
    app._gpt_watchdog_dialog = dlg
    dlg.title('Optional GPT watchdog')
    fit_dialog(dlg, 820, 650)
    dlg.transient(app)
    ttk.Label(dlg, text=(
        'Independent GPT diagnostic review. Off by default. This sends only fixed '
        'diagnostic event counts and selected-chat state counts to OpenAI, never raw '
        'logs, prompts, files, names or paths. API usage is billed separately from '
        'ChatGPT. Advice is not executed. Local Cobble work continues independently. '
        'The key stays in this session only.'
    ), wraplength=770, justify='left').pack(fill='x', padx=12, pady=8)
    form = ttk.Frame(dlg)
    form.pack(fill='x', padx=12)
    key = tk.StringVar()
    model = tk.StringVar(value='gpt-4.1-mini')
    interval = tk.StringVar(value='15')
    limit = tk.StringVar(value='10')
    automatic = tk.BooleanVar(value=False)
    for row, (label, var, conceal) in enumerate((
            ('OpenAI API key', key, True), ('GPT model ID', model, False),
            ('Check interval (minutes)', interval, False),
            ('Maximum API calls this session', limit, False))):
        ttk.Label(form, text=label).grid(row=row, column=0, sticky='w', pady=3)
        ttk.Entry(form, textvariable=var, show='*' if conceal else '').grid(
            row=row, column=1, sticky='ew', padx=8, pady=3)
    form.columnconfigure(1, weight=1)
    ttk.Checkbutton(form, text='Automatically check while this window is open',
                    variable=automatic).grid(row=4, column=0, columnspan=2, sticky='w', pady=5)
    message = tk.StringVar(value='Off. No network requests have been made.')
    ttk.Label(dlg, textvariable=message, wraplength=770).pack(fill='x', padx=12, pady=5)
    controls = ttk.Frame(dlg)
    controls.pack(fill='x', padx=12)
    output = tk.Text(dlg, wrap='word', height=14, state='disabled')
    output.pack(fill='both', expand=True, padx=12, pady=8)
    results = queue.Queue()
    current = None
    busy = False
    timer = None
    polling = None
    closed = False

    def scope_ok():
        return (not getattr(app, '_quitting', False) and
                app._project_key() == project and app.current_chat == chat)

    def display(text):
        output.configure(state='normal')
        output.insert('end', text + '\n\n')
        output.see('end')
        output.configure(state='disabled')

    def stop():
        nonlocal current, timer
        if timer is not None:
            dlg.after_cancel(timer)
            timer = None
        if current is not None:
            current.stop()
        current = None
        key.set('')
        message.set('Off. Local work continues; an already sent API request may still be billed.')
        start_button.configure(state='normal')
        check_button.configure(state='disabled')
        stop_button.configure(state='disabled')

    def close():
        nonlocal closed
        closed = True
        stop()
        if polling is not None:
            dlg.after_cancel(polling)
        app._gpt_watchdog_dialog = None
        dlg.destroy()

    def run(manual=False):
        nonlocal busy
        if current is None or busy or closed:
            return
        if not scope_ok():
            stop()
            message.set('Scope changed. Reopen the watchdog to approve a new selected chat.')
            return
        session = current
        if session.attempts >= session.limit:
            stop()
            message.set('API call allowance reached. Cobble continues locally.')
            return
        busy = True
        check_button.configure(state='disabled')
        message.set('Reviewing diagnostic counts in the background…')

        def worker():
            try:
                scope = None
                if chat:
                    try:
                        scope = status(jobs_path, requests_path, project, chat, approved=True)
                    except (OSError, ValueError):
                        pass
                    except Exception:
                        pass
                summary = snapshot(state, scope)
                result = session.check(summary, manual=manual)
                results.put((session, result, None))
            except Exception as exc:
                results.put((session, None, str(exc) if isinstance(exc, WatchdogError)
                             else 'Diagnostic review unavailable; no automatic retry.'))

        threading.Thread(target=worker, name='gpt-watchdog', daemon=True).start()

    def scheduled():
        nonlocal timer
        timer = None
        if current is None or closed:
            return
        run()
        if current is not None:
            timer = dlg.after(current.interval * 60_000, scheduled)

    def start():
        nonlocal current, timer
        if busy:
            message.set('Waiting for the previous review to return; local work is unaffected.')
            return
        if not scope_ok():
            message.set('Scope changed. Close and reopen the watchdog.')
            return
        try:
            mins, calls = int(interval.get()), int(limit.get())
            validate_settings(key.get().strip(), model.get().strip(), mins, calls)
        except ValueError as exc:
            message.set(str(exc))
            return
        if not messagebox.askyesno(
            'Enable paid API reviews?',
            f'Allow at most {calls} requests in this session, using the selected GPT model? '
            'Only diagnostic counts are sent. No requests will be repeated after an API error. '
            'An in-flight request may still be billed if stopped. Your local Cobble work is unaffected.',
            parent=dlg):
            return
        current = Session(key.get().strip(), model.get().strip(), mins, calls)
        key.set('')
        message.set('Enabled. Use Check now for an independent review.')
        start_button.configure(state='disabled')
        check_button.configure(state='normal')
        stop_button.configure(state='normal')
        if automatic.get():
            scheduled()

    def poll():
        nonlocal busy, polling
        if closed:
            return
        while True:
            try:
                session, result, error = results.get_nowait()
            except queue.Empty:
                break
            busy = False
            if session is not current:
                continue
            if not scope_ok():
                stop()
                message.set('Scope changed. Review discarded.')
                continue
            if error:
                stop()
                message.set(error)
                continue
            if result is not None:
                display('GPT advisory review (not a confirmed defect):\n' + result['advice'] +
                        '\nAPI tokens: input %s; output %s.' %
                        (result['input_tokens'], result['output_tokens']))
            message.set(f'{session.attempts}/{session.limit} requests used. ' +
                        ('No new issue requiring an API review.' if result is None else 'Review received.'))
            if session.attempts >= session.limit:
                stop()
                message.set('API call allowance reached. Cobble continues locally.')
            else:
                check_button.configure(state='normal')
        if current is not None and not scope_ok():
            stop()
            message.set('Scope changed. Reopen the watchdog to approve the new scope.')
        polling = dlg.after(250, poll)

    start_button = ttk.Button(controls, text='Enable', command=start)
    start_button.pack(side='left', padx=4)
    check_button = ttk.Button(controls, text='Check now', command=lambda: run(True), state='disabled')
    check_button.pack(side='left', padx=4)
    stop_button = ttk.Button(controls, text='Stop', command=stop, state='disabled')
    stop_button.pack(side='left', padx=4)
    ttk.Button(controls, text='Close', command=close).pack(side='right', padx=4)
    dlg.protocol('WM_DELETE_WINDOW', close)
    polling = dlg.after(250, poll)
