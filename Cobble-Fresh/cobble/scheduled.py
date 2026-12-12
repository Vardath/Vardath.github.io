"""Durable reminders and explicit read-only recurring checks while Cobble is open."""
from calendar import monthrange
from datetime import datetime,timedelta,timezone
from pathlib import Path, PureWindowsPath
from stat import S_ISREG

from .formula_build import WIN_NAMES
import re
import time

# File checks accept an explicit project-relative file, not a URL, share or command.
FILE_CHECK=r'(?i)(?:please )?check (?:local )?file "([^"\r\n]{1,240})" every (day|week|month) starting '
WHEN=r'(20\d\d-\d\d-\d\d)[T ](\d\d:\d\d)\s*(Z|UTC|AEST|[+-]\d\d:\d\d)'


def stamp(day,wall,raw):
    label=raw.upper()
    zone={'Z':'+00:00','UTC':'+00:00','AEST':'+10:00'}.get(label,label)
    return datetime.fromisoformat(f'{day}T{wall}{zone}')


def timed_reminder(request):
    match=re.fullmatch(r'(?is)(?:please )?remind me to (.+?) at '+WHEN+r'[.!]?',request.strip())
    return (match[1].strip(),stamp(*match.groups()[1:])) if match else None


def recurring_reminder(request):
    match=re.fullmatch(r'(?is)(?:please )?remind me to (.+?) every (day|week|month) starting '
                       +WHEN+r'[.!]?',request.strip())
    return (match[1].strip(),match[2].lower(),stamp(*match.groups()[2:])) if match else None


def occurrence(anchor,kind,number):
    if kind in ('day','week'):
        return anchor+timedelta(days=number*(7 if kind=='week' else 1))
    if kind=='month':
        y,m=divmod(anchor.year*12+anchor.month-1+number,12)
        return anchor.replace(year=y,month=m+1,day=min(anchor.day,monthrange(y,m+1)[1]))
    raise ValueError('Unknown reminder cadence')


def future_occurrence(anchor,kind,now):
    local=datetime.fromtimestamp(now,anchor.tzinfo)
    if local<anchor:
        return 0,anchor
    if kind=='month':
        i=(local.year-anchor.year)*12+local.month-anchor.month
    else:
        i=(local.date()-anchor.date()).days//(7 if kind=='week' else 1)
    candidate=occurrence(anchor,kind,i)
    if candidate.timestamp()<=now:
        i+=1
        candidate=occurrence(anchor,kind,i)
    return i,candidate


class LocalReminders:
    def __init__(self,store,project,chat,workspace=None):
        self.store,self.project,self.chat=store,project,chat
        self.workspace=Path(workspace).resolve(strict=True) if workspace is not None else None
        with self.store.db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS local_reminders (
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat TEXT NOT NULL,
                    body TEXT NOT NULL, due REAL NOT NULL, original TEXT NOT NULL,
                    delivered_chat_id INTEGER REFERENCES chats(id));
                CREATE TABLE IF NOT EXISTS recurring_local_reminders (
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat TEXT NOT NULL,
                    body TEXT NOT NULL, anchor TEXT NOT NULL, cadence TEXT NOT NULL,
                    next_number INTEGER NOT NULL DEFAULT 0, next_due REAL NOT NULL,
                    state TEXT NOT NULL, original TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS recurring_file_checks (
                    schedule INTEGER PRIMARY KEY REFERENCES recurring_local_reminders(id),
                    relative_file TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS recurring_reminder_occurrences (
                    schedule INTEGER NOT NULL REFERENCES recurring_local_reminders(id),
                    ordinal INTEGER NOT NULL, occurrence_due REAL NOT NULL,
                    delivered_chat_id INTEGER NOT NULL REFERENCES chats(id),
                    PRIMARY KEY(schedule,ordinal));
            ''')

    def control(self,id_,action,*,clock=time.time,file_check=False):
        transitions={'pause':('active','paused'),'resume':('paused','active'),'cancel':(None,'cancelled')}
        prior,new=transitions[action]
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT r.*,f.relative_file FROM recurring_local_reminders r '
                           'LEFT JOIN recurring_file_checks f ON f.schedule=r.id '
                           'WHERE r.id=? AND r.project=? AND r.chat=?',
                           (id_,self.project,self.chat)).fetchone()
            label='file check' if file_check else 'reminder'
            if (row is None or (row['relative_file'] is not None)!=file_check
                    or row['state']=='cancelled' or (prior and row['state']!=prior)):
                return f'No matching recurring {label} changed.'
            number,due=row['next_number'],row['next_due']
            if action=='resume':
                nxt,wall=future_occurrence(datetime.fromisoformat(row['anchor']),row['cadence'],clock())
                if nxt>=number:
                    number,due=nxt,wall.timestamp()
            db.execute('UPDATE recurring_local_reminders SET state=?,next_number=?,next_due=? WHERE id=?',
                       (new,number,due,id_))
        return f'Recurring {label} #{id_} is {new}.'

    def enqueue(self,request,*,clock=time.time):
        control=re.fullmatch(r'(?i)(?:please )?(pause|resume|cancel) recurring (reminder|file check) #?(\d{1,9})[.!]?',request.strip())
        if control:
            return self.control(int(control[3]),control[1].lower(),clock=clock,file_check=control[2].lower()=='file check')
        candidate=re.fullmatch(FILE_CHECK+WHEN+r'[.!]?',request.strip())
        check_file=None
        try:
            if candidate:
                check_file=self.scoped_file(candidate[1]).relative_to(self.workspace).as_posix()
                recurring=check_file,candidate[2].lower(),stamp(*candidate.groups()[2:])
            else:
                recurring=recurring_reminder(request)
            spec=None if recurring else timed_reminder(request)
        except (ValueError,OSError,RuntimeError):
            if candidate:
                return 'Use a file inside this project and a valid starting time. No file check was scheduled.'
            return 'I could not read that date and time. No reminder was set.'
        if recurring:
            text,cadence,anchor=recurring
            if anchor.timestamp()<=clock():
                label='file check' if check_file is not None else 'reminder'
                return f'Its requested starting time has already passed. No {label} was set.'
            with self.store.db() as db:
                cursor=db.execute('INSERT INTO recurring_local_reminders(project,chat,body,anchor,cadence,next_due,state,original) '
                                  "VALUES (?,?,?,?,?,?,'active',?)",
                                  (self.project,self.chat,text,anchor.isoformat(),cadence,anchor.timestamp(),request))
                ident=cursor.lastrowid
                if check_file is not None:
                    db.execute('INSERT INTO recurring_file_checks VALUES (?,?)',(ident,check_file))
            label='file check' if check_file is not None else 'reminder'
            return f'Recurring {label} #{ident} saved, every {cadence} starting {anchor.isoformat(timespec="minutes")}. It will appear here when Cobble is open.'
        if spec is None:
            return None
        body,when=spec
        if when.timestamp()<=clock():
            return 'That time has already passed. No reminder was set.'
        with self.store.db() as db:
            db.execute('INSERT INTO local_reminders(project,chat,body,due,original) VALUES (?,?,?,?,?)',
                       (self.project,self.chat,body,when.timestamp(),request))
        display=when.isoformat(sep=' ',timespec='minutes')
        return f'Reminder saved for {display}: {body}. It will appear here when Cobble is open.'

    def scoped_file(self,relative):
        if self.workspace is None or '\\' in relative or ':' in relative:
            raise ValueError('File checks need a selected workspace and a relative path')
        path=Path(relative)
        if path.is_absolute() or PureWindowsPath(relative).drive or '..' in path.parts or not path.name:
            raise ValueError('File check must stay within the selected project')
        current=self.workspace
        for part in path.parts:
            if (part!=part.rstrip('. ') or Path(part).stem.casefold() in WIN_NAMES
                    or any(ch in '<>:"|?*' or ord(ch)<32 for ch in part)):
                raise ValueError('Use an ordinary local filename')
            current=current/part
            if current.is_symlink() or getattr(current,'is_junction',lambda:False)():
                raise ValueError('File checks do not follow project links')
        resolved=current.resolve(strict=False)
        if not resolved.is_relative_to(self.workspace):
            raise ValueError('File check leaves the selected project')
        return resolved

    def check_file(self,relative):
        try:
            target=self.scoped_file(relative)
            info=target.stat()
        except FileNotFoundError:
            return f'File check: {relative} is missing.'
        except (OSError,ValueError,RuntimeError):
            return f'File check: {relative} is unavailable inside this project.'
        if not S_ISREG(info.st_mode):
            return f'File check: {relative} is not an ordinary file.'
        changed=datetime.fromtimestamp(info.st_mtime,timezone.utc).isoformat(timespec='seconds')
        return f'File check: {relative} is present, {info.st_size} bytes, modified {changed}.'

    def dispatch(self,*,clock=time.time,limit=50):
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            now=clock()
            output=[]
            for _ in range(limit):
                one=db.execute('SELECT id,body,due FROM local_reminders WHERE project=? AND chat=? AND due<=? '
                               'AND delivered_chat_id IS NULL ORDER BY due,id LIMIT 1',
                               (self.project,self.chat,now)).fetchone()
                next_=db.execute('SELECT r.*,f.relative_file FROM recurring_local_reminders r '
                                 'LEFT JOIN recurring_file_checks f ON f.schedule=r.id WHERE r.project=? AND r.chat=? '
                                 "AND r.state='active' AND r.next_due<=? ORDER BY r.next_due,r.id LIMIT 1",
                                 (self.project,self.chat,now)).fetchone()
                if not one and not next_:
                    break
                recurring=next_ is not None and (one is None or next_['next_due']<one['due'])
                item=next_ if recurring else one
                target=item['relative_file'] if recurring else None
                text=self.check_file(target) if target is not None else 'Reminder: '+item['body']
                label='Scheduled file check' if target is not None else 'Scheduled reminder'
                turn=db.execute("INSERT INTO chats(project,chat,request,response,state) VALUES (?,?,?,?,'answered')",
                                (self.project,self.chat,label,text)).lastrowid
                if recurring:
                    n=item['next_number']
                    anchor=datetime.fromisoformat(item['anchor'])
                    cadence=item['cadence']
                    if target is not None:
                        # A current file lookup cannot tell us what the file
                        # looked like on earlier days while Cobble was closed.
                        future_index,future=future_occurrence(anchor,cadence,now)
                        n=max(n,future_index-1)
                        due=occurrence(anchor,cadence,n).timestamp()
                    else:
                        due=item['next_due']
                        future=occurrence(anchor,cadence,n+1)
                    db.execute('INSERT INTO recurring_reminder_occurrences VALUES (?,?,?,?)',(item['id'],n,due,turn))
                    db.execute('UPDATE recurring_local_reminders SET next_number=?,next_due=? WHERE id=?',
                               (n+1,future.timestamp(),item['id']))
                else:
                    db.execute('UPDATE local_reminders SET delivered_chat_id=? WHERE id=?',(turn,item['id']))
                output.append(text)
            return tuple(output)
