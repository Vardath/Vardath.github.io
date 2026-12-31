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
    Case(2464, 2461, 'Swahili', 'English', 'Pendo alifunga dirisha kwa sababu ya upepo. Baadaye alilifungua.'),
    Case(2465, 2462, 'Swahili', 'English', 'Jana Imani alipokea kifurushi. Kesho atakipeleka ofisini.'),
    Case(2466, 2463, 'Cebuano', 'English', 'Kagahapon, gidala ni Mara ang upat ka libro sa eskwelahan, apan wala niya dad-a ang mapa.'),
)
