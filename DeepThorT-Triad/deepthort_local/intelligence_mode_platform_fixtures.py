"""Fixed platform readiness fixtures using only host-owned disposable targets.

No personal browser profiles, live sites, global input or user windows.
Missing platform prerequisites are explicit failures, never passed fixtures.
"""
from contextlib import contextmanager
from pathlib import Path

def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--windows-control-identity':(('pywinauto','pywin32','comtypes','six'),paths('intelligence_windows_controls','gui_operation')),
    '--browser-form-replay':(('playwright','greenlet'),paths('intelligence_browser_replay','browser_automation','browser_devtools','website_form_completion','rest_api')),
}

ROWS=[{'name':'title','value':'Test & verify'},{'name':'description','value':''}]

def require(condition):
    if not condition:raise RuntimeError('Independent platform fixture disagrees with expected result')

@contextmanager
def windows_target():
    import os
    import sys
    if sys.platform!='win32':raise RuntimeError('Windows control fixture requires Windows')
    import win32gui
    import win32con
    from .gui_operation import Windows
    handles=[]
    try:
        top=win32gui.CreateWindow('Static','',win32con.WS_OVERLAPPED,0,0,100,100,0,0,0,None)
        handles.append(top)
        container=win32gui.CreateWindow('Static','',win32con.WS_CHILD,0,0,90,90,top,101,0,None)
        handles.append(container)
        edit=win32gui.CreateWindow('Edit','',win32con.WS_CHILD,0,0,80,20,container,102,0,None)
        handles.append(edit)
        pid=os.getpid()
        chain=Windows().resolve_chain(top,pid,[101],102)
        require(chain==[{'handle':container,'parent':top,'control_id':101},
                        {'handle':edit,'parent':container,'control_id':102}])
        yield {'pid':pid,'top':top,'chain':chain}
    finally:
        for handle in reversed(handles):
            if win32gui.IsWindow(handle):win32gui.DestroyWindow(handle)

def controls():
    from .intelligence_windows_controls import solve
    with windows_target() as spec:
        require(solve(**spec)=={'matches':True})
        wrong=[dict(spec['chain'][0]),dict(spec['chain'][1],control_id=103)]
        require(solve(**dict(spec,chain=wrong))=={'matches':False})

@contextmanager
def browser_target(root):
    from .browser_devtools import runtime,native_connection,disposable_browser_directory
    guard=None
    for name in ('edge','chrome'):
        try:
            guard=runtime(root,{'browser':name})
            break
        except (ValueError,OSError):continue
    if guard is None:raise RuntimeError('Installed Chrome or Edge required for browser readiness')
    # Reuse the existing capped child lifecycle, reviewed executable identity,
    # isolated profile, ephemeral loopback endpoint and network-reducing flags.
    with disposable_browser_directory(prefix='triad-readiness-browser-') as directory:
        with native_connection({'guards':[guard]},Path(directory),yield_endpoint=True) as (port,path):
            yield {'port':port,'path':path,'rows':[dict(row) for row in ROWS]}

def browser_result(result,count):
    return (isinstance(result,dict) and result.get('backend')=='playwright'
            and type(result.get('controls_filled')) is int and result['controls_filled']==count
            and result.get('dom_values_verified') is True
            and result.get('native_browser_input_used') is True
            and result.get('accessible_labels_verified') is True
            and result.get('submitted') is False
            and result.get('live_website_filled') is False
            and result.get('external_site_tested') is False
            and isinstance(result.get('version'),dict)
            and set(result['version'])=={'protocolVersion','product','revision','jsVersion'}
            and all(isinstance(v,str) and v for v in result['version'].values()))

def browser():
    from .triad_profiles import ROOT
    from .intelligence_browser_replay import solve
    with browser_target(ROOT) as spec:
        require(browser_result(solve(**spec),len(ROWS)))

def run_fixture(mode):
    handlers={'--windows-control-identity':controls,'--browser-form-replay':browser}
    if mode not in handlers:raise ValueError('Unknown prepared platform profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
