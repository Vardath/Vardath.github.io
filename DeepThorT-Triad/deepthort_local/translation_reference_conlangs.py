"""Route proved constructed-language reference resources without case folding words."""
from . import translation_reference_eldamo as eldamo, translation_reference_klingon as klingon, translation_reference_linku as linku, translation_reference_lojban as lojban, translation_reference_navi as navi

MODULES=(eldamo,klingon,linku,lojban,navi)
INDEXED={m.CODE:m for m in (klingon,linku,lojban,navi)}

def named_language(name,root=None):
    for module in MODULES:
        result=module.named_language(name) if root is None else module.named_language(name,root)
        if result:return result
    return None

def hint(language,text,root=None,**kwargs):
    module=INDEXED.get(language,eldamo)
    return module.hint(language,text,**kwargs) if root is None else module.hint(language,text,root,**kwargs)

def question(text,root,max_chars):
    return next((answer for m in (klingon,linku,lojban,navi,eldamo) if (answer:=m.question(text,root,max_chars))),"")
