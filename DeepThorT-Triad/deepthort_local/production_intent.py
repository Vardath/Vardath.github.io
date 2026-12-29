"""Recognize whole-project deliverables, not a tool or an isolated asset.

Only selects planning; no executable authority is granted by this predicate.
"""
import re
from .chat_action_router import request_text,normalized,is_video_production_request,self_change,is_media_application_request

_HEADS={'game','games','application','applications','app','apps','software','program','website','websites','mod','extension','plugin','installer','updater'}
# Application requests frequently name the purpose, not the word app. Match
# the requested deliverable at the beginning, not a mention inside an asset.
# This is a discovery cue for the existing scoped model planner, not execution
# permission or a limit on what types of software that planner can develop.
_SOFTWARE_PURPOSE=re.compile(r'^(?:(?:simple|basic|standalone|native|offline|online|local|desktop|windows|android|linux|macos|custom|new|complete|interactive|graphical|command line)\s+)*'
    r'(?:calculator|word processor|web server|file explorer|(?:file|database|password|project|task) manager|'
    r'(?:photo|image|video|audio|music|spreadsheet|text|code|document|pdf|level|map) editor|'
    r'(?:pdf|document|image|photo|model|file) viewer|(?:screen|audio|video) recorder|'
    r'(?:physics|flight|space|traffic|weather|circuit) simulator|(?:video|audio|music|image) generator|'
    r'(?:compiler|emulator|debugger|interpreter|dashboard|calendar app|web browser))\b')
_NONPROJECT={'image','images','picture','photo','document','documentation','report','logo','icon','music','song','soundtrack','audio','script','tutorial','guide','texture','model','animation','concept','plan','list','review','analysis','test','tests','asset','assets','video','film'}
_COMPONENT={'logo','icon','art','asset','assets','soundtrack','music','audio','script','documentation','document','plan','concept','idea','ideas','tutorial','guide','review','analysis','list','design','screenshot','screenshots','trailer','texture','test','tests','description','mockup','wireframe','story','character','characters','level','levels','menu','interface'}

def is_complete_project_request(text):
    if not isinstance(text,str) or is_video_production_request(text) or self_change(text):return False
    if is_media_application_request(text):return True
    raw=request_text(text)
    if raw.startswith(('/', '"', "'", chr(96),'“','‘')):return False
    words=normalized(raw).split()
    if not words or words[0] not in {'build','create','make','develop','produce','generate','implement','design','write'}:return False
    terms=words[1:]
    if terms and terms[0]=='me':terms=terms[1:]
    if terms and terms[0] in {'a','an','the'}:terms=terms[1:]
    # Recognize software named by function, even when 'app' never appears.
    purpose=_SOFTWARE_PURPOSE.match(' '.join(terms))
    if purpose:
        remainder=' '.join(terms)[purpose.end():].split()
        if remainder and remainder[0] in _HEADS:remainder=remainder[1:]
        if not remainder or remainder[0] not in _COMPONENT:return True
        return False
    for i,word in enumerate(terms[:14]):
        if word in _HEADS:
            return i+1==len(terms) or terms[i+1] not in _COMPONENT
        if word=='video' and i+1<len(terms) and terms[i+1] in {'game','games'}:continue
        if word in _NONPROJECT or word in {'of','for','about','using','to','on','without','not','with','from','and'}:return False
    return False


def requires_mixed_roadmap(text):
    """Route whole-project requests through ordinary production planning."""
    return is_complete_project_request(text)
