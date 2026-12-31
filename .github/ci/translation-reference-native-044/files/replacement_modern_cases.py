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
    Case(2473, 2471, 'Swahili', 'English', 'Amani alifungua mlango wa jikoni. Kisha alizima taa.'),
    Case(2474, 2471, 'Swahili', 'English', 'Dada yangu alifika jana. Asubuhi hii aliandika barua.'),
    Case(2475, 2472, 'Cebuano', 'English', 'Gibasa ni Sinag ang sulat, apan wala niya basaha ang pahibalo.'),
)
