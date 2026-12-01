"""Verified numeric five-field UTC cron recurrence for the existing scheduler.

Canonicalize numeric lists, ranges and steps before native evaluation. The
host independently finds the next matching calendar minute without running
a subprocess in a schedule-admission database transaction.
"""
from datetime import datetime,timezone,timedelta
from importlib.metadata import version
import re

BOUNDS=((0,59),(0,23),(1,31),(1,12),(0,6))

def fields(expression):
    if not isinstance(expression,str) or len(expression.split())!=5:
        raise ValueError('Expected five numeric cron fields: minute hour day month weekday')
    result=[]
    for i,(part,(lo,hi)) in enumerate(zip(expression.split(),BOUNDS)):
        values=set()
        for piece in part.split(','):
            if not re.fullmatch(r'(?:\*|[0-9]+(?:-[0-9]+)?)(?:/[0-9]+)?',piece):
                raise ValueError('Use numeric cron lists, ranges, wildcards or steps')
            base,sep,step=piece.partition('/')
            try:
                stride=int(step) if sep else 1
                upper=7 if i==4 else hi
                if base=='*':first,last=lo,hi
                elif '-' in base:first,last=map(int,base.split('-'))
                else:
                    first=int(base);last=upper if sep else first
            except ValueError as exc:raise ValueError('Invalid cron field') from exc
            if stride<1 or not lo<=first<=last<=upper:
                raise ValueError('Cron field outside its calendar range')
            values.update(0 if i==4 and x==7 else x for x in range(first,last+1,stride))
        if not values:raise ValueError('Empty cron field')
        result.append(values)
    return result

def canonical(expression):
    return ' '.join('*' if values==set(range(lo,hi+1)) else ','.join(map(str,sorted(values)))
                    for values,(lo,hi) in zip(fields(expression),BOUNDS))

def expected(expression,after):
    if type(after) is not int or after<0:raise ValueError('Expected nonnegative UTC clock')
    minute,hour,dom,month,dow=fields(expression)
    dom_any=dom==set(range(1,32));dow_any=dow==set(range(7))
    try:
        start=datetime.fromtimestamp(after,timezone.utc)
        day=start.replace(hour=0,minute=0,second=0,microsecond=0)
        times=sorted((h,m) for h in hour for m in minute)
        # Gregorian date and weekday patterns repeat every 400 years.
        for _ in range(146098):
            weekday=(day.weekday()+1)%7
            dmatch=day.day in dom;wmatch=weekday in dow
            if day.month in month and ((dmatch and wmatch) if dom_any or dow_any else (dmatch or wmatch)):
                for h,m in times:
                    candidate=day.replace(hour=h,minute=m)
                    if candidate>start:return int(candidate.timestamp())
            day+=timedelta(days=1)
    except (OSError,ValueError,OverflowError) as exc:
        raise ValueError('Cron recurrence outside supported datetime range') from exc
    raise ValueError('No calendar occurrence for the supplied cron expression')

def solve(expression,after):
    if version('croniter')!='7.0.0':raise RuntimeError('Unexpected croniter version')
    from croniter import croniter
    if type(after) is not int or after<0:raise ValueError('Expected nonnegative UTC clock')
    expr=canonical(expression)
    start=datetime.fromtimestamp(after,timezone.utc)
    return {'next_due_utc':int(croniter(expr,start,day_or=True).get_next(datetime).timestamp())}

def verified_next(expression,after):
    from .intelligence_runtime import invoke
    expression=canonical(expression)
    due=expected(expression,after)
    result=invoke('--cron-recurrence',{'expression':expression,'after':after})
    if result!={'next_due_utc':due} or type(result['next_due_utc']) is not int:
        raise ValueError('Cron recurrence disagrees with independent UTC calculation')
    return due
