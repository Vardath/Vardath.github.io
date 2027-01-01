# New source-only modern holdouts; independent meanings are outside Cobble.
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
    Case(2494, 2491, 'Swahili', 'English', 'Tulipanda miti mitatu, kisha tukaimwagilia maji.'),
    Case(2495, 2492, 'Swahili', 'English', 'Alipika wali lakini hakuwapa watoto chakula.'),
    Case(2496, 2493, 'Cebuano', 'English', 'Gipalit ni Dario ang mga itlog, apan wala niya dad-a sa balay.'),
)
