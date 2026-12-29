"""Select only explicitly reviewed focused acceptance jobs; final full gate is separate."""
from __future__ import annotations
import json,os,sys
from pathlib import Path

DURATIONS=(180,480,1200)
KEYS={'broker','music_seconds','media_apps','new_capabilities'}
BROKER_CASES=('memory','video')
NEW_CASES=('scene','packaging','desktop','mobile_chat','vision','audio','tool','grid',
           'instrument','acoustic','quest','series','translation','search','forms','owned_audio','self','planner_scenarios','promotion','gallery')
# These consumers verify an actual newly produced audio artifact from the exact
# installed candidate. Do not count an older artifact as a new same-build pass.
NEW_CASE_DEPS={'instrument':{'audio'},'acoustic':{'audio'}}
GODOT_CASES={'grid','instrument','acoustic','quest'}

def choose(marker=None,*,manual=False):
    """Default to all focused jobs. A narrowed retry must be explicit and valid.

    This does not establish previous success, release readiness or full coverage.
    The owner-authorized maintainer reconciles actual earlier job receipts.
    """
    full={'broker':True,'music_seconds':list(DURATIONS),'media_apps':True,'new_capabilities':True,
          'new_cases':list(NEW_CASES),'broker_cases':list(BROKER_CASES),'codec_exports':True,'browser_only':False,'player_only':False,'scheduler':True}
    if marker is None or manual:return full
    if not isinstance(marker,dict):raise ValueError('Invalid focused acceptance marker')
    if 'selection' not in marker:return full
    selection=marker['selection']
    if (not isinstance(selection,dict) or not KEYS<=set(selection)<=KEYS|{'new_cases','broker_cases','codec_exports','browser_only','player_only','scheduler'} or type(marker.get('previous_run')) is not int
        or marker['previous_run']<=0 or not isinstance(marker.get('reason'),str) or not marker['reason'].strip()
        or marker.get('final_release_acceptance') is not False):
        raise ValueError('Narrowed focused scope requires exact groups, earlier run and reason; never final release')
    for key in KEYS-{'music_seconds'}:
        if type(selection[key]) is not bool:raise ValueError('Focused group choices must be booleans')
    seconds=selection['music_seconds']
    if (not isinstance(seconds,list) or any(type(n) is not int or n not in DURATIONS for n in seconds)
        or len(set(seconds))!=len(seconds)):
        raise ValueError('Unsupported focused music duration selection')
    codec_exports=selection.get('codec_exports',180 in seconds)
    if type(codec_exports) is not bool:raise ValueError('Codec export selection must be boolean')
    scheduler=selection.get('scheduler',False)
    if type(scheduler) is not bool:raise ValueError('Scheduler selection must be boolean')
    if not any([selection['broker'],seconds,selection['media_apps'],selection['new_capabilities'],codec_exports,scheduler]):
        raise ValueError('Focused acceptance cannot select no native jobs')
    broker_cases=selection.get('broker_cases',list(BROKER_CASES) if selection['broker'] else [])
    if (not isinstance(broker_cases,list) or any(type(x) is not str or x not in BROKER_CASES for x in broker_cases)
        or len(set(broker_cases))!=len(broker_cases) or bool(broker_cases)!=selection['broker']):
        raise ValueError('Choose nonempty known broker cases exactly when the group is enabled')
    cases=selection.get('new_cases',list(NEW_CASES) if selection['new_capabilities'] else [])
    if (not isinstance(cases,list) or any(type(x) is not str or x not in NEW_CASES for x in cases)
        or len(set(cases))!=len(cases) or bool(cases)!=selection['new_capabilities']):
        raise ValueError('Choose nonempty known continuation cases exactly when the group is enabled')
    browser_only=selection.get('browser_only',False)
    player_only=selection.get('player_only',False)
    if type(browser_only) is not bool or type(player_only) is not bool or (browser_only and player_only):
        raise ValueError('Select at most one explicit single-app scope')
    if (browser_only or player_only) and (not selection['media_apps'] or selection['broker'] or cases or seconds or codec_exports):
        raise ValueError('Single-app evidence must be a separate standalone scope')
    closure=set(cases)
    for requested in cases:closure.update(NEW_CASE_DEPS.get(requested,()))
    # Preserve the original workflow order, even when a marker lists later work first.
    return {**selection,'browser_only':browser_only,'player_only':player_only,'codec_exports':codec_exports,'scheduler':scheduler,'music_seconds':sorted(seconds),'new_cases':[x for x in NEW_CASES if x in closure],
            'broker_cases':[x for x in BROKER_CASES if x in broker_cases]}

def outputs(scope):
    # A skipped matrix is still not a passing test. Supply an inert nonempty
    # matrix because the conditional is evaluated before executing its jobs.
    selected=scope['music_seconds']
    cases=scope['new_cases']
    # Isolated text fixtures do not use the reviewer. All other scopes
    # retain the full native continuation roles; broker and final unchanged.
    provision=('writer-planner' if 'series' in cases else 'planner-only') if cases and set(cases)<={'series','translation','planner_scenarios','promotion','gallery'} else 'all'
    # The failure-only repair path runs the affected contracts first. Never apply
    # it to the default/manual full scope, media work or an unrelated native case.
    repair_only = (not selected and not scope['media_apps'] and not scope['codec_exports']
                   and set(scope['broker_cases']) <= {'memory'}
                   and set(cases) <= {'series','translation','planner_scenarios','promotion','gallery'}
                   and bool(scope['broker_cases'] or cases))
    return {'scheduler':str(scope.get('scheduler',False)).lower(),'scheduler_only':str(bool(scope.get('scheduler')) and not any([selected,scope['broker'],scope['media_apps'],scope['codec_exports'],cases])).lower(),'continuation_provision':provision,'browser_only':str(scope.get('browser_only',False)).lower(),'player_only':str(scope.get('player_only',False)).lower(),'repair_only':str(repair_only).lower(),'broker':str(scope['broker']).lower(),'music_enabled':str(bool(selected)).lower(),
            'music_seconds':json.dumps(selected or [DURATIONS[0]],separators=(',',':')),
            'media_apps':str(scope['media_apps']).lower(),'codec_exports':str(scope['codec_exports']).lower(),'new_capabilities':str(scope['new_capabilities']).lower(),
            'new_cases':json.dumps(cases,separators=(',',':')),
            'broker_cases':json.dumps(scope['broker_cases'],separators=(',',':')),
            'desktop_deps_only':str('desktop' not in cases and bool(set(cases)-{'scene','packaging','planner_scenarios','promotion'})).lower(),
            'godot_only':str('grid' not in cases and bool(set(cases)&GODOT_CASES)).lower()}

def main():
    marker_path=Path(__file__).resolve().parent/'ci'/'focused-capability-acceptance.json'
    marker=json.loads(marker_path.read_text('utf8')) if marker_path.is_file() else None
    manual=os.environ.get('GITHUB_EVENT_NAME')=='workflow_dispatch'
    scope=choose(marker,manual=manual)
    print(json.dumps({'scope':scope,'final_release_acceptance':False},indent=2))
    dest=os.environ.get('GITHUB_OUTPUT')
    if not dest:raise ValueError('Expected GitHub Actions output path')
    with Path(dest).open('a',encoding='utf8') as f:
        for key,value in outputs(scope).items():f.write(f'{key}={value}\n')

if __name__=='__main__':main()
