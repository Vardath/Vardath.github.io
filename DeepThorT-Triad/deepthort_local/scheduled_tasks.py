"""Durable one-shot and recurring conversations, not preapproved executable jobs."""
from __future__ import annotations
from datetime import datetime,timezone,timedelta,time as wall_time
import time
import json
from .flight_recorder import record

MAX_PROMPT=8000
MAX_DELAY=253402300799  # UTC datetime representable endpoint, not a one-year horizon
MIN_INTERVAL=60  # minute cadence, matching the existing scheduler controls
MAX_OCCURRENCES=2**63-1  # SQLite INTEGER representation
INDEFINITE=-1  # persisted in the existing non-null remaining_runs column
PAGE_SIZE=100

def valid_time(epoch):
    if type(epoch) is not int or not 0<=epoch<=MAX_DELAY:return False
    try:datetime.fromtimestamp(epoch,timezone.utc)
    except (ValueError,OverflowError,OSError):return False
    return True

def recurring_count(occurrences):
    return occurrences is None or (type(occurrences) is int and 2<=occurrences<=MAX_OCCURRENCES)

def utc_stamp(epoch):
    return datetime.fromtimestamp(epoch,timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')

def clock(now):
    if now is None:return int(time.time())
    if type(now) is not int or now<0:raise ValueError('Invalid schedule clock')
    return now

def daily_zone(key):
    """Read a named IANA zone without depending on the changing OS local zone."""
    import re
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*',key):
        raise ValueError('Invalid IANA schedule timezone')
    if key=='UTC':return timezone.utc
    try:return ZoneInfo(key)
    except ZoneInfoNotFoundError:
        # Windows desktop Python may not have its own tzdata. Reuse the
        # existing pinned tzdata in the private, leased intelligence runtime.
        from .triad_profiles import runtime_path
        from .intelligence_mode_readiness import runtime_read_guard
        from .triad_profiles import ROOT
        import os
        runtime=runtime_path().parent.parent
        site=(runtime/'Lib'/'site-packages' if os.name=='nt' else
              runtime/'lib'/('python'+str(__import__('sys').version_info.major)+'.'+str(__import__('sys').version_info.minor))/'site-packages')
        base=site/'tzdata'/'zoneinfo'
        try:
            with runtime_read_guard(ROOT):
                target=base.joinpath(*key.split('/'))
                if not target.resolve().is_relative_to(base.resolve()):
                    raise ValueError('Invalid timezone data path')
                with target.open('rb') as stream:return ZoneInfo.from_file(stream,key=key)
        except (OSError,ValueError,RuntimeError) as exc:
            raise ValueError('Timezone unavailable; check installed intelligence dependencies: '+key) from exc

def daily_candidate(day,seconds,zone):
    if type(seconds) is not int or not 0<=seconds<86400:
        raise ValueError('Invalid local daily wall time')
    wall=datetime.combine(day,wall_time(seconds//3600,seconds//60%60,seconds%60))
    epochs=set()
    for fold in (0,1):
        epoch=int(wall.replace(tzinfo=zone,fold=fold).timestamp())
        if datetime.fromtimestamp(epoch,timezone.utc).astimezone(zone).replace(tzinfo=None)==wall:
            epochs.add(epoch)
    # A missing or repeated time is not silently guessed or run twice.
    return next(iter(epochs)) if len(epochs)==1 else None

def local_day_matches(day,weekday,monthday):
    from calendar import monthrange
    if weekday is not None:
        if type(weekday) is not int or not 0<=weekday<=6 or monthday is not None:
            raise ValueError('Invalid weekly cadence')
        return day.weekday()==weekday
    if monthday is not None:
        if type(monthday) is not int or not 1<=monthday<=31:
            raise ValueError('Invalid monthly cadence')
        return day.day==min(monthday,monthrange(day.year,day.month)[1])
    return True

def daily_next(key,seconds,after,*,weekday=None,monthday=None):
    zone=daily_zone(key)
    day=datetime.fromtimestamp(after,timezone.utc).astimezone(zone).date()
    while True:
        candidate=daily_candidate(day,seconds,zone)
        if local_day_matches(day,weekday,monthday) and candidate is not None and candidate>after:return candidate
        day+=timedelta(days=1)

def daily_matches(key,seconds,due,*,weekday=None,monthday=None):
    zone=daily_zone(key)
    day=datetime.fromtimestamp(due,timezone.utc).astimezone(zone).date()
    return local_day_matches(day,weekday,monthday) and daily_candidate(day,seconds,zone)==due

def _next_occurrence(row,now):
    """Calculate only the existing cadence; do not mutate or release work."""
    due=row['due_utc'];count=row['remaining_runs'];interval=row['interval_seconds']
    months=row['calendar_months'];anchor=row['calendar_anchor_utc']
    cron=row['cron_expression']
    key=row['daily_zone'];seconds=row['daily_seconds']
    if type(count) is not int or (count!=INDEFINITE and count<1):
        raise ValueError('Invalid persisted recurrence count')
    remaining=INDEFINITE if count==INDEFINITE else count-1
    cadences=sum(x is not None for x in (interval,months,cron,key))
    if (cadences==0 and remaining!=0) or cadences>1:
        raise ValueError('Invalid persisted recurrence state')
    if not valid_time(due) or (interval is not None and
            (type(interval) is not int or interval<MIN_INTERVAL)):
        raise ValueError('Invalid persisted recurrence time')
    # Preserve the existing cadence and missed-occurrence coalescing.
    if key is not None and remaining:
        next_due=daily_next(key,seconds,now,weekday=row['local_weekday'],monthday=row['local_monthday'])
    elif cron is not None and remaining:
        from .intelligence_cron import expected as next_cron
        next_due=next_cron(cron,now)
    elif months is not None and remaining:
        from .intelligence_calendar import expected
        next_due=expected(anchor,now,months)
    else:
        next_due=due+((now-due)//interval+1)*interval if interval and remaining else due
    if remaining and (not valid_time(next_due) or next_due<=now):
        raise ValueError('Next recurrence outside representable future UTC time')
    return remaining,next_due

class ScheduledTasks:
    def __init__(self,conversations):
        self.conversations=conversations
        with conversations._db() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS scheduled_conversations_v1 (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                project TEXT NOT NULL, chat_id TEXT NOT NULL,
                prompt TEXT NOT NULL, due_utc INTEGER NOT NULL,
                state TEXT NOT NULL DEFAULT 'scheduled' CHECK(state IN ('scheduled','released','cancelled')),
                request_id INTEGER UNIQUE,
                created_utc INTEGER NOT NULL, updated_utc INTEGER NOT NULL)""")
            cols={r[1] for r in db.execute('PRAGMA table_info(scheduled_conversations_v1)')}
            for col,definition in (('interval_seconds','INTEGER'),('remaining_runs','INTEGER NOT NULL DEFAULT 1'),
                                   ('released_count','INTEGER NOT NULL DEFAULT 0'),
                                   ('calendar_months','INTEGER'),('calendar_anchor_utc','INTEGER'),('cron_expression','TEXT'),
                                   ('pause_reason','TEXT'),('acknowledged_request_id','INTEGER'),
                                   ('original_request','TEXT'),('time_interpretation','TEXT'),('daily_zone','TEXT'),('daily_seconds','INTEGER'),('local_weekday','INTEGER'),('local_monthday','INTEGER')):
                if col not in cols:db.execute('ALTER TABLE scheduled_conversations_v1 ADD COLUMN '+col+' '+definition)
            db.execute("UPDATE scheduled_conversations_v1 SET remaining_runs=0,released_count=1 WHERE state='released' AND interval_seconds IS NULL AND calendar_months IS NULL AND cron_expression IS NULL AND released_count=0")
            db.execute("""CREATE TABLE IF NOT EXISTS scheduled_occurrences_v1 (
                schedule_id INTEGER NOT NULL, due_utc INTEGER NOT NULL, request_id INTEGER NOT NULL UNIQUE,
                released_utc INTEGER NOT NULL, PRIMARY KEY(schedule_id,due_utc))""")
            db.execute("""INSERT OR IGNORE INTO scheduled_occurrences_v1(schedule_id,due_utc,request_id,released_utc)
                SELECT id,due_utc,request_id,updated_utc FROM scheduled_conversations_v1
                WHERE state='released' AND interval_seconds IS NULL AND calendar_months IS NULL AND cron_expression IS NULL AND request_id IS NOT NULL""")
            db.execute("""CREATE INDEX IF NOT EXISTS scheduled_conversations_due_v1
                ON scheduled_conversations_v1(project,state,due_utc,id)""")

    def create(self,project,chat_id,prompt,due_utc,*,now=None,user_approved=False,interval_seconds=None,occurrences=1,calendar_months=None,cron_expression=None,original_request=None,time_interpretation=None,local_daily=False,local_weekly=False,local_monthly=False):
        now=clock(now)
        if user_approved is not True:raise ValueError('Explicit user approval is required')
        if not isinstance(project,str) or not project or not isinstance(chat_id,str) or not chat_id:
            raise ValueError('Existing chat and project binding required')
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>MAX_PROMPT or '\0' in prompt:
            raise ValueError('Enter a nonempty prompt of at most 8000 characters')
        if not valid_time(due_utc) or due_utc<=now:
            raise ValueError('Choose a representable future UTC time')
        if original_request is not None and (not isinstance(original_request,str) or not original_request.strip() or '\0' in original_request):
            raise ValueError('Invalid original scheduling request')
        if time_interpretation is not None:
            from .intelligence_temporal import checked
            if not isinstance(time_interpretation,dict):raise ValueError('Invalid scheduling time evidence')
            try:
                time_interpretation=checked(time_interpretation['phrase'],time_interpretation['base_utc'],
                                            time_interpretation['zone'],time_interpretation)
            except (KeyError,TypeError) as exc:raise ValueError('Invalid scheduling time evidence') from exc
            if time_interpretation['due_utc']!=due_utc:raise ValueError('Confirmed time does not match schedule due')
        key=None;seconds=None;weekday=None;monthday=None
        flags=(local_daily,local_weekly,local_monthly)
        if any(type(flag) is not bool for flag in flags) or sum(flags)>1:
            raise ValueError('Choose only one local wall-clock cadence')
        if any(flags):
            if any(x is not None for x in (interval_seconds,calendar_months,cron_expression)) or not recurring_count(occurrences) or time_interpretation is None:
                raise ValueError('Local recurrence requires confirmed local time and no other cadence')
            key=time_interpretation['zone']
            local=datetime.fromisoformat(time_interpretation['local_iso'])
            seconds=local.hour*3600+local.minute*60+local.second
            if local_weekly:weekday=local.weekday()
            if local_monthly:monthday=local.day
            if not daily_matches(key,seconds,due_utc,weekday=weekday,monthday=monthday):
                raise ValueError('First due must be an unambiguous time in the selected timezone')
            daily_next(key,seconds,due_utc,weekday=weekday,monthday=monthday)
        elif cron_expression is not None:
            if calendar_months is not None or interval_seconds is not None or not recurring_count(occurrences):
                raise ValueError('Cron recurrence requires two or more occurrences or indefinite recurrence and no other cadence')
            from .intelligence_cron import canonical,verified_next
            cron_expression=canonical(cron_expression)
            if verified_next(cron_expression,due_utc-1)!=due_utc:
                raise ValueError('First due time must match the cron expression')
        elif calendar_months is not None:
            if (interval_seconds is not None or type(calendar_months) is not int or not 1<=calendar_months<=12
                    or not recurring_count(occurrences)):
                raise ValueError('Choose 1–12 calendar months and a finite or indefinite recurrence, not a fixed interval')
            # Verify installed calendar engine before opening the write transaction.
            from .intelligence_calendar import verified_next
            verified_next(due_utc,due_utc,calendar_months)
        elif interval_seconds is None:
            if type(occurrences) is not int or occurrences!=1:raise ValueError('One-time schedule must have exactly one occurrence')
        elif (type(interval_seconds) is not int or interval_seconds<MIN_INTERVAL
                or not valid_time(due_utc+interval_seconds) or not recurring_count(occurrences)):
            raise ValueError('Recurring schedules require a representable interval of at least one minute and a finite or indefinite recurrence')
        with self.conversations._db() as db:
            db.execute('BEGIN IMMEDIATE')
            n=db.execute("""INSERT INTO scheduled_conversations_v1(project,chat_id,prompt,due_utc,created_utc,updated_utc,interval_seconds,remaining_runs,calendar_months,calendar_anchor_utc,cron_expression,original_request,time_interpretation,daily_zone,daily_seconds,local_weekday,local_monthday)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(project,chat_id,prompt,due_utc,now,now,interval_seconds,INDEFINITE if occurrences is None else occurrences,calendar_months,
                                               due_utc if calendar_months is not None else None,cron_expression,original_request,
                                               json.dumps(time_interpretation,ensure_ascii=False) if time_interpretation else None,key,seconds,weekday,monthday)).lastrowid
        return n

    def rows(self,project,chat_id,*,offset=0):
        if type(offset) is not int or offset<0:raise ValueError('Invalid schedule page')
        with self.conversations._db() as db:
            return [dict(x) for x in db.execute("""SELECT * FROM scheduled_conversations_v1
                WHERE project=? AND chat_id=? ORDER BY CASE WHEN state='scheduled' THEN 0 ELSE 1 END,
                due_utc DESC,id DESC LIMIT ? OFFSET ?""",(project,chat_id,PAGE_SIZE,offset))]

    def occurrences(self,ident,project,chat_id,*,offset=0,before=None):
        if before is not None and (type(before) is not int or before<0):raise ValueError('Invalid occurrence cursor')
        if type(offset) is not int or offset<0:raise ValueError('Invalid occurrence page')
        with self.conversations._db() as db:
            return [dict(r) for r in db.execute("""SELECT o.*,c.state AS request_state FROM scheduled_occurrences_v1 o
                JOIN scheduled_conversations_v1 s ON s.id=o.schedule_id
                LEFT JOIN conversation_requests c ON c.id=o.request_id
                WHERE s.id=? AND s.project=? AND s.chat_id=? AND (? IS NULL OR o.due_utc<?) ORDER BY o.due_utc DESC LIMIT ? OFFSET ?""",
                (ident,project,chat_id,before,before,PAGE_SIZE,offset))]

    def pause(self,ident,project,chat_id,*,now=None):
        now=clock(now)
        with self.conversations._db() as db:
            return bool(db.execute("""UPDATE scheduled_conversations_v1
                SET pause_reason='user_paused',updated_utc=?
                WHERE id=? AND project=? AND chat_id=? AND state='scheduled' AND pause_reason IS NULL""",
                (now,ident,project,chat_id)).rowcount)

    def resume(self,ident,project,chat_id,*,now=None,acknowledge_failure=False):
        now=clock(now)
        with self.conversations._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("""SELECT * FROM scheduled_conversations_v1
                WHERE id=? AND project=? AND chat_id=? AND state='scheduled' AND pause_reason IS NOT NULL""",
                (ident,project,chat_id)).fetchone()
            if row is None:return False
            prior=None
            if row['request_id'] is not None:
                prior=db.execute('SELECT state FROM conversation_requests WHERE id=?',(row['request_id'],)).fetchone()
            uncertain=(row['pause_reason']!='user_paused' or
                       (row['request_id'] is not None and (not prior or prior['state'] in ('failed','cancelled'))))
            if uncertain and acknowledge_failure is not True:
                raise ValueError('Review previous request and acknowledge uncertain effects before resuming future occurrences')
            ack=row['request_id'] if uncertain else row['acknowledged_request_id']
            return bool(db.execute("""UPDATE scheduled_conversations_v1
                SET pause_reason=NULL,acknowledged_request_id=?,updated_utc=? WHERE id=?""",
                (ack,now,ident)).rowcount)

    def edit(self,ident,project,chat_id,prompt,due_utc,*,now=None,user_approved=False):
        """Edit future prompt and next due; preserve cadence, count and history."""
        now=clock(now)
        if user_approved is not True:raise ValueError('Explicit user approval is required')
        if not isinstance(prompt,str) or not prompt.strip() or len(prompt)>MAX_PROMPT or '\0' in prompt:
            raise ValueError('Enter a nonempty prompt of at most 8000 characters')
        if not valid_time(due_utc) or due_utc<=now:raise ValueError('Choose a representable future UTC time')
        with self.conversations._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("""SELECT * FROM scheduled_conversations_v1
                WHERE id=? AND project=? AND chat_id=? AND state='scheduled'""",(ident,project,chat_id)).fetchone()
            if row is None:return False
            # Do not reuse an admitted occurrence identity, including after clock rollback.
            latest=db.execute('SELECT max(due_utc) FROM scheduled_occurrences_v1 WHERE schedule_id=?',(ident,)).fetchone()[0]
            if latest is not None and due_utc<=latest:raise ValueError('Next due must follow the last released occurrence')
            interval=row['interval_seconds'];months=row['calendar_months'];cron=row['cron_expression']
            if row['daily_zone'] is not None and not daily_matches(row['daily_zone'],row['daily_seconds'],due_utc,weekday=row['local_weekday'],monthday=row['local_monthday']):
                raise ValueError('Next due must match the existing unambiguous local cadence')
            if interval is not None and not valid_time(due_utc+interval):
                raise ValueError('Next interval outside supported UTC time')
            if months is not None:
                from .intelligence_calendar import expected
                expected(due_utc,due_utc,months)
            if cron is not None:
                from .intelligence_cron import expected
                if expected(cron,due_utc-1)!=due_utc:raise ValueError('Next due must match existing cron cadence')
            return bool(db.execute("""UPDATE scheduled_conversations_v1
                SET prompt=?,due_utc=?,calendar_anchor_utc=?,updated_utc=? WHERE id=?""",
                (prompt,due_utc,due_utc if months is not None else None,now,ident)).rowcount)

    def cancel(self,ident,project,chat_id,*,now=None):
        now=clock(now)
        with self.conversations._db() as db:
            return bool(db.execute("""UPDATE scheduled_conversations_v1 SET state='cancelled',updated_utc=?
                WHERE id=? AND project=? AND chat_id=? AND state='scheduled'""",
                (now,ident,project,chat_id)).rowcount)

    def cancel_chat(self,project,chat_id,*,now=None):
        now=clock(now)
        with self.conversations._db() as db:
            return db.execute("""UPDATE scheduled_conversations_v1 SET state='cancelled',updated_utc=?
                WHERE project=? AND chat_id=? AND state='scheduled'""",(now,project,chat_id)).rowcount

    def release_due(self,project,open_chat_ids,*,now=None,enabled=False):
        """Atomically admit at most one due request. No duplicate after restart."""
        allowed=set(open_chat_ids)
        if enabled is not True or not allowed:return None
        return self._release_due(lambda row:row['chat_id'] in allowed,now=now,project=project)

    def release_across_projects(self,chats,priority,storage_ready,*,now=None,enabled=False):
        """Admit the oldest eligible owner-approved schedule across existing projects.

        The exact chat registry, project/task holds and storage policy remain
        authoritative. A hidden project is not a closed chat or a new grant.
        """
        if enabled is not True:return None
        open_by_project={}
        storage_by_project={}
        def eligible(row):
            project=row['project']
            if not priority.allowed(dict(row)):return False
            if project not in open_by_project:
                open_by_project[project]={ident for ident,_ in chats.list(project)}
            if row['chat_id'] not in open_by_project[project]:return False
            if project not in storage_by_project:
                storage_by_project[project]=storage_ready(project)
            return storage_by_project[project] is True
        return self._release_due(eligible,now=now,include_project=True)

    def _release_due(self,eligible,*,now=None,project=None,include_project=False):
        now=clock(now)
        with self.conversations._db() as db:
            db.execute('BEGIN IMMEDIATE')
            query="""SELECT * FROM scheduled_conversations_v1
                WHERE state='scheduled' AND pause_reason IS NULL AND due_utc<=?"""
            args=(now,)
            if project is not None:
                query+=' AND project=?';args+=(project,)
            rows=db.execute(query+' ORDER BY due_utc,id',args)
            row=None
            for candidate in rows:
                if not eligible(candidate):continue
                if candidate['request_id'] is not None:
                    prior=db.execute('SELECT state FROM conversation_requests WHERE id=?',(candidate['request_id'],)).fetchone()
                    if not prior or prior['state'] in ('failed','cancelled'):
                        if candidate['acknowledged_request_id']!=candidate['request_id']:
                            # Never replay the prior request. Preserve the schedule for explicit reconciliation.
                            reason='previous_request_missing' if not prior else 'previous_request_'+prior['state']
                            db.execute("UPDATE scheduled_conversations_v1 SET pause_reason=?,updated_utc=? WHERE id=?",
                                       (reason,now,candidate['id']))
                            continue
                    elif prior['state']!='responded':continue
                try:
                    remaining,next_due=_next_occurrence(candidate,now)
                except (ValueError,OSError,RuntimeError,OverflowError,TypeError):
                    # A bad cadence must not starve unrelated schedules.
                    # No occurrence was admitted, and its due/count/history
                    # stay intact for the existing reviewed resume pathway.
                    reason='daily_timezone_unavailable' if candidate['daily_zone'] is not None else 'recurrence_unavailable'
                    db.execute("UPDATE scheduled_conversations_v1 SET pause_reason=?,updated_utc=? WHERE id=?",
                               (reason,now,candidate['id']))
                    continue
                row=candidate;break
            if row is None:return None
            due=row['due_utc']
            n=db.execute("""INSERT INTO conversation_requests(chat_id,project,mode,prompt,attachments,detail)
                VALUES(?,?,'chat',?,'[]',?)""",
                (row['chat_id'],row['project'],row['prompt'],'Released from user-approved schedule #'+str(row['id']))).lastrowid
            db.execute("""INSERT INTO scheduled_occurrences_v1(schedule_id,due_utc,request_id,released_utc)
                VALUES(?,?,?,?)""",(row['id'],due,n,now))
            changed=db.execute("""UPDATE scheduled_conversations_v1 SET state=?,request_id=?,updated_utc=?,due_utc=?,
                remaining_runs=?,released_count=released_count+1,acknowledged_request_id=NULL WHERE id=? AND state='scheduled'""",
                ('scheduled' if remaining else 'released',n,now,next_due,remaining,row['id'])).rowcount
            if changed!=1:raise RuntimeError('Schedule admission transaction changed')
            receipt={'schedule_id':row['id'],'request_id':n,'chat_id':row['chat_id'],'due_utc':due,
                     'remaining_runs':remaining,'next_due_utc':next_due if remaining else None}
            if include_project:receipt['project']=row['project']
        record(self.conversations.path.parent,'conversation','scheduled_conversation_released',
               schedule_id=receipt['schedule_id'],request_id=n)
        return receipt
