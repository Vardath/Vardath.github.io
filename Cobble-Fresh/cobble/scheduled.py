"""Durable, scoped local reminders; no background daemon or external action."""
from calendar import monthrange
from datetime import datetime,timedelta,timezone
import re
import time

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
    def __init__(self,store,project,chat):
        self.store,self.project,self.chat=store,project,chat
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
                CREATE TABLE IF NOT EXISTS recurring_reminder_occurrences (
                    schedule INTEGER NOT NULL REFERENCES recurring_local_reminders(id),
                    ordinal INTEGER NOT NULL, occurrence_due REAL NOT NULL,
                    delivered_chat_id INTEGER NOT NULL REFERENCES chats(id),
                    PRIMARY KEY(schedule,ordinal));
            ''')

    def control(self,id_,action,*,clock=time.time):
        transitions={'pause':('active','paused'),'resume':('paused','active'),'cancel':(None,'cancelled')}
        prior,new=transitions[action]
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM recurring_local_reminders WHERE id=? AND project=? AND chat=?',
                           (id_,self.project,self.chat)).fetchone()
            if row is None or row['state']=='cancelled' or (prior and row['state']!=prior):
                return 'No matching recurring reminder changed.'
            number,due=row['next_number'],row['next_due']
            if action=='resume':
                nxt,wall=future_occurrence(datetime.fromisoformat(row['anchor']),row['cadence'],clock())
                if nxt>=number:
                    number,due=nxt,wall.timestamp()
            db.execute('UPDATE recurring_local_reminders SET state=?,next_number=?,next_due=? WHERE id=?',
                       (new,number,due,id_))
        return f'Recurring reminder #{id_} is {new}.'

    def enqueue(self,request,*,clock=time.time):
        control=re.fullmatch(r'(?i)(?:please )?(pause|resume|cancel) recurring reminder #?(\d{1,9})[.!]?',request.strip())
        if control:
            return self.control(int(control[2]),control[1].lower(),clock=clock)
        try:
            recurring=recurring_reminder(request)
            spec=None if recurring else timed_reminder(request)
        except ValueError:
            return 'I could not read that date and time. No reminder was set.'
        if recurring:
            text,cadence,anchor=recurring
            if anchor.timestamp()<=clock():
                return 'Its requested starting time has already passed. No reminder was set.'
            with self.store.db() as db:
                cursor=db.execute('INSERT INTO recurring_local_reminders(project,chat,body,anchor,cadence,next_due,state,original) '
                                  "VALUES (?,?,?,?,?,?,'active',?)",
                                  (self.project,self.chat,text,anchor.isoformat(),cadence,anchor.timestamp(),request))
            return f'Recurring reminder #{cursor.lastrowid} saved, every {cadence} starting {anchor.isoformat(timespec="minutes")}. It will appear here when Cobble is open.'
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

    def dispatch(self,*,clock=time.time,limit=50):
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            now=clock()
            output=[]
            for _ in range(limit):
                one=db.execute('SELECT id,body,due FROM local_reminders WHERE project=? AND chat=? AND due<=? '
                               'AND delivered_chat_id IS NULL ORDER BY due,id LIMIT 1',
                               (self.project,self.chat,now)).fetchone()
                next_=db.execute('SELECT * FROM recurring_local_reminders WHERE project=? AND chat=? '
                                 "AND state='active' AND next_due<=? ORDER BY next_due,id LIMIT 1",
                                 (self.project,self.chat,now)).fetchone()
                if not one and not next_:
                    break
                recurring=next_ is not None and (one is None or next_['next_due']<one['due'])
                item=next_ if recurring else one
                text='Reminder: '+item['body']
                turn=db.execute("INSERT INTO chats(project,chat,request,response,state) VALUES (?,?,?,?,'answered')",
                                (self.project,self.chat,'Scheduled reminder',text)).lastrowid
                if recurring:
                    n=item['next_number']
                    db.execute('INSERT INTO recurring_reminder_occurrences VALUES (?,?,?,?)',(item['id'],n,item['next_due'],turn))
                    future=occurrence(datetime.fromisoformat(item['anchor']),item['cadence'],n+1)
                    db.execute('UPDATE recurring_local_reminders SET next_number=?,next_due=? WHERE id=?',
                               (n+1,future.timestamp(),item['id']))
                else:
                    db.execute('UPDATE local_reminders SET delivered_chat_id=? WHERE id=?',(turn,item['id']))
                output.append(text)
            return tuple(output)
