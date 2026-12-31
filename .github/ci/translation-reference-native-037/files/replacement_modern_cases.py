# Fresh source-only modern holdouts; expected meanings remain outside Cobble.
from dataclasses import dataclass
@dataclass(frozen=True)
class Case:
    id:int
    parent:int
    source_language:str
    target:str
    source:str
    pack:str="hymt3"
CASES=(
    Case(2452, 2450, 'Swahili', 'English', 'Jioni Baraka aliazima vitabu viwili kutoka kwa mwalimu. Alivirudisha kabla ya Jumatatu.'),
    Case(2453, 2450, 'Swahili', 'English', 'Neema aliazima kamera kutoka kwa rafiki yake. Aliirudisha kesho yake.'),
    Case(2454, 0, 'Afrikaans', 'English', 'Moenie die drie bokse by die apteek gaan haal nie. Lewer hulle môreoggend voor negeuur by die skool af.'),
)
