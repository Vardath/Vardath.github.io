# Source-only fresh modern holdouts. Independent semantic rubrics remain separate.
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
    Case(2408, 2406, 'Swahili', 'English', 'Jana jioni Asha alimpa Juma vijiko vitatu, kisha akaweka kijiko kingine kabatini.'),
    Case(2407, 2405, 'Afrikaans', 'English', 'Die tandarts het die vorms vanoggend aan die verpleegkundige oorhandig; die afskrifte moet voor kwart oor nege by die ontvangs afgelewer word.'),
)
