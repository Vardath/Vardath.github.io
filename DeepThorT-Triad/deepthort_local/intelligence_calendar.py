"""Explicit UTC calendar-month recurrence, anchored to the original date."""
from calendar import monthrange
from datetime import datetime,timezone
from importlib.metadata import version

def inputs(anchor,after,months):
    if (type(anchor) is not int or type(after) is not int or anchor<0 or after<anchor
            or type(months) is not int or months<1):
        raise ValueError('Expected UTC anchor, later clock and positive calendar-month interval')
    try:
        start=datetime.fromtimestamp(anchor,timezone.utc)
        end=datetime.fromtimestamp(after,timezone.utc)
    except (ValueError,OSError,OverflowError) as exc:
        raise ValueError('Calendar time outside supported datetime range') from exc
    elapsed=(end.year-start.year)*12+end.month-start.month
    return start,end,(elapsed//months)*months

def shifted(start,offset):
    year,month=divmod(start.year*12+start.month-1+offset,12)
    month+=1
    return start.replace(year=year,month=month,day=min(start.day,monthrange(year,month)[1]))

def expected(anchor,after,months):
    start,end,offset=inputs(anchor,after,months)
    try:
        candidate=shifted(start,offset)
        if candidate<=end:candidate=shifted(start,offset+months)
        return int(candidate.timestamp())
    except (ValueError,OSError,OverflowError) as exc:
        raise ValueError('Next calendar occurrence outside supported datetime range') from exc

def solve(anchor,after,months):
    if version('python-dateutil')!='2.9.0.post0':
        raise RuntimeError('Unexpected calendar library version')
    from dateutil.relativedelta import relativedelta
    start,end,offset=inputs(anchor,after,months)
    candidate=start+relativedelta(months=offset)
    if candidate<=end:candidate=start+relativedelta(months=offset+months)
    return {'next_due_utc':int(candidate.timestamp())}

def verified_next(anchor,after,months):
    from .intelligence_runtime import invoke
    spec={'anchor':anchor,'after':after,'months':months}
    due=expected(**spec)
    result=invoke('--calendar-recurrence',spec)
    if result!={'next_due_utc':due} or type(result['next_due_utc']) is not int:
        raise ValueError('Calendar recurrence disagrees with independent UTC calculation')
    return due

def parse_utc_due(text):
    if not isinstance(text,str):raise ValueError('Enter UTC date as YYYY-MM-DD HH:MM')
    try:
        dt=datetime.strptime(text,'%Y-%m-%d %H:%M').replace(tzinfo=timezone.utc)
        if dt.strftime('%Y-%m-%d %H:%M')!=text:raise ValueError('Noncanonical UTC time')
        return int(dt.timestamp())
    except (ValueError,OSError,OverflowError) as exc:
        raise ValueError('Enter UTC date as YYYY-MM-DD HH:MM') from exc
