"""Route proved constructed-language reference resources without case folding words."""
from . import translation_reference_eldamo as eldamo, translation_reference_klingon as klingon, translation_reference_linku as linku, translation_reference_lojban as lojban, translation_reference_komusan as komusan, translation_reference_navi as navi, translation_reference_wiki_appendix as appendix

MODULES=(eldamo,klingon,linku,lojban,komusan,navi,appendix)
INDEXED={m.CODE:m for m in (klingon,linku,lojban,komusan,navi)}
INDEXED.update({code:appendix for code in appendix.CODES})

def named_language(name,root=None):
    for module in MODULES:
        result=module.named_language(name) if root is None else module.named_language(name,root)
        if result:return result
    return None

def hint(language,text,root=None,**kwargs):
    module=INDEXED.get(language,eldamo)
    return module.hint(language,text,**kwargs) if root is None else module.hint(language,text,root,**kwargs)

def question(text,root,max_chars):
    return next((answer for m in (klingon,linku,lojban,komusan,navi,appendix,eldamo) if (answer:=m.question(text,root,max_chars))),"")
