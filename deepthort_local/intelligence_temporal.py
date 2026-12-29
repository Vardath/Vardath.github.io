"""Parse human date phrases in a separate explicitly selected timezone.

Only the proposed first due time is interpreted; the user sees and confirms
its exact local/UTC values before any existing scheduler write.
"""
from datetime import datetime,timezone
from importlib.metadata import version
import re

def validate(text,base,zone):
    if (not isinstance(text,str) or not text.strip() or '\0' in text
            or type(base) is not int or base<0 or not isinstance(zone,str)
            or not zone.strip() or '\0' in zone):
        raise ValueError('Expected date phrase, UTC reference clock and timezone')

def solve(text,base,zone):
    validate(text,base,zone)
    if version('dateparser')!='1.5.1':raise RuntimeError('Unexpected dateparser version')
    import dateparser
    import pytz
    from tzlocal import get_localzone_name
    from zoneinfo import ZoneInfo
    from dateparser.timezone_parser import pop_tz_offset_from_string
    if zone=='local':zone=get_localzone_name()
    tz=pytz.timezone(zone)
    reference=datetime.fromtimestamp(base,timezone.utc).astimezone(tz).replace(tzinfo=None)
    _,embedded=pop_tz_offset_from_string(text)
    if embedded is not None:
        raise ValueError('Enter the timezone separately from the date phrase')
    settings={'RELATIVE_BASE':reference,'TIMEZONE':'UTC',
              'RETURN_AS_TIMEZONE_AWARE':False,'PREFER_DATES_FROM':'future',
              'DATE_ORDER':'DMY','PREFER_LOCALE_DATE_ORDER':False}
    wall=dateparser.parse(text,languages=['en'],settings=settings)
    if wall is None or wall.tzinfo is not None:
        raise ValueError('Date phrase could not be interpreted')
    if re.match(r'^\s*\d{1,2}[/.-]\d{1,2}[/.-]',text):
        alt=dateparser.parse(text,languages=['en'],settings=dict(settings,DATE_ORDER='MDY'))
        if alt is not None and alt!=wall:
            raise ValueError('Ambiguous numeric date; spell out the month')
    # Do not silently choose between repeated or nonexistent DST wall times.
    try:local=tz.localize(wall,is_dst=None)
    except (pytz.AmbiguousTimeError,pytz.NonExistentTimeError) as exc:
        raise ValueError('Ambiguous or nonexistent local time; choose another time') from exc
    epoch=int(local.timestamp())
    if epoch<=base:raise ValueError('Choose a future time')
    # Cross-check the independent IANA zoneinfo implementation.
    independent=datetime.fromtimestamp(epoch,timezone.utc).astimezone(ZoneInfo(zone))
    if independent.replace(tzinfo=None)!=wall or independent.utcoffset()!=local.utcoffset():
        raise ValueError('Timezone calculations disagree')
    return {'due_utc':epoch,'local_iso':local.isoformat(),'zone':zone,
            'base_utc':base,'phrase':text}

def checked(text,base,zone,result):
    validate(text,base,zone)
    if (not isinstance(result,dict) or set(result)!={'due_utc','local_iso','zone','base_utc','phrase'}
            or result['phrase']!=text or result['base_utc']!=base
            or type(result['due_utc']) is not int or result['due_utc']<=base
            or not isinstance(result['zone'],str) or not result['zone']
            or (zone!='local' and result['zone']!=zone)
            or not isinstance(result['local_iso'],str)):
        raise ValueError('Invalid temporal interpretation receipt')
    try:local=datetime.fromisoformat(result['local_iso'])
    except ValueError as exc:raise ValueError('Invalid local date receipt') from exc
    if local.utcoffset() is None or local.timestamp()!=result['due_utc']:
        raise ValueError('Local and UTC due times disagree')
    return dict(result)

def preview(text,base,zone):
    validate(text,base,zone)
    from .intelligence_runtime import invoke
    result=invoke('--parse-schedule-time',{'text':text,'base':base,'zone':zone})
    return checked(text,base,zone,result)
