"""Read-only ast-grep declarations and direct call observations.

Only existing source bytes are parsed; no filesystem search, rewrite, import
or execution. Results are observations, not resolved runtime symbols.
"""
from importlib.metadata import version
import re

LANGUAGES={'.js':'javascript','.jsx':'javascript','.mjs':'javascript','.cjs':'javascript',
           '.ts':'typescript','.mts':'typescript','.cts':'typescript','.tsx':'tsx','.cs':'csharp'}
DECLARATIONS={
    'javascript':{'function_declaration':'js_function','class_declaration':'js_class',
                  'variable_declarator':'js_variable','method_definition':'js_method'},
    'typescript':{'function_declaration':'js_function','class_declaration':'js_class',
                  'variable_declarator':'js_variable','method_definition':'js_method',
                  'interface_declaration':'js_interface','type_alias_declaration':'js_type',
                  'enum_declaration':'js_enum'},
    'csharp':{'class_declaration':'cs_class','struct_declaration':'cs_struct',
              'interface_declaration':'cs_interface','enum_declaration':'cs_enum',
              'record_declaration':'cs_record','method_declaration':'cs_method'}}
DECLARATIONS['tsx']=DECLARATIONS['typescript']
IDENT=re.compile(r'[A-Za-z_$][A-Za-z0-9_$]*\Z')

def solve(source,suffix):
    if not isinstance(source,str) or suffix not in LANGUAGES or '\0' in source:
        raise ValueError('Expected supported source text')
    if version('ast-grep-py')!='0.51.3':raise RuntimeError('Unexpected structural parser version')
    from ast_grep_py import SgRoot
    language=LANGUAGES[suffix];root=SgRoot(source,language).root()
    from .repository_code_formats import MODULE
    symbols=[];references=[];module_paths=[];stack=[root]
    while stack:
        node=stack.pop();kind=node.kind()
        if kind=='ERROR' or (node.is_named() and not node.text() and kind not in ('program','compilation_unit')):
            raise ValueError('Incomplete structural parse')
        if kind in DECLARATIONS[language]:
            name=node.field('name')
            if name is not None and IDENT.fullmatch(name.text()):
                label=DECLARATIONS[language][kind]
                if len(symbols)<200:
                    symbols.append({'name':name.text(),'kind':label,'line':name.range().start.line+1,
                                    'signature':label+' '+name.text()})
        # Static ESM imports/re-exports only; strings elsewhere and dynamic imports
        # are not dependency declarations. Preserve source-line evidence.
        if language!='csharp' and kind in ('import_statement','export_statement'):
            literal=node.field('source')
            if literal is not None and literal.kind()=='string':
                raw=literal.text()
                if (len(raw)>2 and raw[0] in ("'",'"') and raw[-1]==raw[0]
                        and MODULE.fullmatch(raw[1:-1]) and len(module_paths)<100):
                    module_paths.append({'path':raw[1:-1],'line':literal.range().start.line+1})
        call_kind='invocation_expression' if language=='csharp' else 'call_expression'
        if kind==call_kind:
            target=node.field('function')
            if target is not None and target.kind()=='identifier' and IDENT.fullmatch(target.text()) and len(references)<300:
                references.append({'name':target.text(),'line':target.range().start.line+1})
        stack.extend(reversed(node.named_children()))
    return {'symbols':symbols,'references':references,'module_paths':module_paths}

def checked(source,suffix,result):
    from .repository_formats import empty
    if suffix not in LANGUAGES or not isinstance(result,dict) or set(result)!={'symbols','references','module_paths'}:
        raise ValueError('Invalid structural source receipt')
    lines=source.splitlines()
    labels=set(DECLARATIONS[LANGUAGES[suffix]].values())
    for key,cap in (('symbols',200),('references',300)):
        if not isinstance(result[key],list) or len(result[key])>cap:raise ValueError('Invalid observation list')
        for row in result[key]:
            expected={'name','line','kind','signature'} if key=='symbols' else {'name','line'}
            if (not isinstance(row,dict) or set(row)!=expected or not isinstance(row['name'],str)
                    or not IDENT.fullmatch(row['name']) or type(row['line']) is not int
                    or not 1<=row['line']<=len(lines)
                    or not re.search(r'(?<![A-Za-z0-9_$])'+re.escape(row['name'])+r'(?![A-Za-z0-9_$])',lines[row['line']-1])):
                raise ValueError('Structural observation lacks source-line evidence')
            if key=='symbols' and (row['kind'] not in labels or row['signature']!=row['kind']+' '+row['name']):
                raise ValueError('Invalid structural declaration')
    from .repository_code_formats import MODULE
    modules=result['module_paths']
    if not isinstance(modules,list) or len(modules)>100 or (suffix=='.cs' and modules):
        raise ValueError('Invalid structural module observations')
    for row in modules:
        if (not isinstance(row,dict) or set(row)!={'path','line'} or not isinstance(row['path'],str)
                or not MODULE.fullmatch(row['path']) or type(row['line']) is not int
                or not 1<=row['line']<=len(lines)
                or not any(q+row['path']+q in lines[row['line']-1] for q in ("'",'"'))):
            raise ValueError('Structural module lacks source-line evidence')
    out=empty('cs_ast_grep' if suffix=='.cs' else 'js_ast_grep')
    out.update(symbols=result['symbols'],references=result['references'],
               module_paths=[row['path'] for row in modules],namespaces=[],namespace_uses=[],
               structural_module_evidence=1)
    return out

def observe(source,suffix):
    from .repository_formats import empty
    from .intelligence_runtime import invoke
    try:
        return checked(source,suffix,invoke('--structural-source',{'source':source,'suffix':suffix}))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError):
        return empty()
