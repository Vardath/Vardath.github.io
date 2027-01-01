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
    Case(2491, 2488, 'Swahili', 'English', 'Tuliona mbuzi wawili. Baadaye tuliwalisha.'),
    Case(2492, 2489, 'Swahili', 'English', 'Nilishona shati. Kesho nitalivaa.'),
    Case(2493, 2490, 'Cebuano', 'English', 'Gihimo ni Lani ang pagkaon, apan wala niya kan-a.'),
)
