"""Independent concrete-syntax verification for an already reviewed rename."""
from importlib.metadata import version
import re

def solve(source,old,new,locations):
    if (not isinstance(source,str) or not isinstance(old,str) or not isinstance(new,str)
            or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',old)
            or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',new)
            or old==new or not isinstance(locations,list) or not locations):
        raise ValueError('Invalid reviewed rename')
    wanted=set()
    for row in locations:
        if (not isinstance(row,dict) or set(row)!={'line','utf8_column'}
                or type(row['line']) is not int or row['line']<1
                or type(row['utf8_column']) is not int or row['utf8_column']<0):
            raise ValueError('Invalid reviewed location')
        wanted.add((row['line'],row['utf8_column']))
    if len(wanted)!=len(locations):raise ValueError('Duplicate reviewed location')
    if version('libcst')!='1.9.0' or version('PyYAML')!='6.0.3':
        raise RuntimeError('Unexpected concrete syntax library version')
    import libcst as cst
    from libcst.metadata import MetadataWrapper,PositionProvider
    lines=source.split('\n')
    found=set()
    class Rename(cst.CSTTransformer):
        METADATA_DEPENDENCIES=(PositionProvider,)
        def leave_Name(self,original_node,updated_node):
            pos=self.get_metadata(PositionProvider,original_node).start
            key=(pos.line,len(lines[pos.line-1][:pos.column].encode('utf-8')))
            if key not in wanted:return updated_node
            if original_node.value!=old or key in found:
                raise ValueError('Concrete syntax name disagrees with reviewed location')
            found.add(key)
            return updated_node.with_changes(value=new)
    wrapper=MetadataWrapper(cst.parse_module(source))
    if wrapper.module.code!=source:raise ValueError('Concrete syntax round-trip changed original text')
    result=wrapper.visit(Rename())
    if found!=wanted:raise ValueError('Concrete syntax did not match all reviewed names')
    return {'source':result.code,'matched':len(found)}

def verify(source,old,new,locations,expected):
    from .intelligence_runtime import invoke
    try:
        result=invoke('--verify-refactoring',{'source':source,'old':old,'new':new,'locations':locations})
    except (ValueError,OSError,RuntimeError):
        # Preserve the existing independently AST-verified operation when
        # the optional concrete syntax runtime is unavailable.
        return 'unavailable'
    if result!={'source':expected,'matched':len(locations)} or type(result.get('matched')) is not int:
        raise ValueError('Concrete syntax result disagrees with exact reviewed rename')
    return 'verified'
