"""Read-only corroboration of exact, already reviewed Win32 control handles."""
from importlib.metadata import version

def validate(pid,top,chain):
    if type(pid) is not int or pid<=0 or type(top) is not int or top<=0 or not isinstance(chain,list) or not chain:
        raise ValueError('Expected exact reviewed process and control path')
    seen={top};parent=top
    for row in chain:
        if (not isinstance(row,dict) or set(row)!={'handle','parent','control_id'}
                or any(type(v) is not int or v<=0 for v in row.values())
                or row['handle'] in seen or row['parent']!=parent
                or row['control_id']>65535):
            raise ValueError('Invalid reviewed control identity')
        seen.add(row['handle']);parent=row['handle']

def solve(pid,top,chain):
    validate(pid,top,chain)
    for package,pin in (('pywinauto','0.6.9'),('pywin32','312'),('comtypes','1.4.13')):
        if version(package)!=pin:raise RuntimeError('Unexpected Windows control library version')
    from pywinauto.win32_element_info import HwndElementInfo
    if HwndElementInfo(top).process_id!=pid:return {'matches':False}
    for index,row in enumerate(chain):
        element=HwndElementInfo(row['handle'])
        parent=element.parent
        if (element.process_id!=pid or element.control_id!=row['control_id']
                or parent is None or parent.handle!=row['parent']):
            return {'matches':False}
        if index==len(chain)-1 and (element.class_name.casefold()!='edit' or not element.enabled):
            return {'matches':False}
    return {'matches':True}

def corroborate(pid,top,chain):
    validate(pid,top,chain)
    from .intelligence_runtime import invoke
    try:result=invoke('--windows-control-identity',{'pid':pid,'top':top,'chain':chain},timeout=10)
    except (ValueError,OSError,RuntimeError):
        return 'unavailable'
    if result!={'matches':True} or type(result.get('matches')) is not bool:
        raise ValueError('Windows control identity did not match independent observation')
    return 'verified'
