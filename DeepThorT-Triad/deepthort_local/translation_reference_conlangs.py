"""Route proved constructed-language reference resources without case folding words."""
from . import translation_reference_eldamo as eldamo, translation_reference_klingon as klingon

def named_language(name,root=None):
    for module in (eldamo,klingon):
        result=module.named_language(name) if root is None else module.named_language(name,root)
        if result:return result
    return None

def hint(language,text,root=None,**kwargs):
    module=klingon if language==klingon.CODE else eldamo
    return module.hint(language,text,**kwargs) if root is None else module.hint(language,text,root,**kwargs)

def question(text,root,max_chars):
    return klingon.question(text,root,max_chars) or eldamo.question(text,root,max_chars)
