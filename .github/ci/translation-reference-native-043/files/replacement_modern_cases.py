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
    Case(2470, 2468, 'Swahili', 'English', 'Asubuhi Zawadi aliandika orodha. Kesho ataisoma tena.'),
    Case(2471, 2467, 'Swahili', 'English', 'Jana Juma alichukua sanduku kutoka sokoni. Baadaye aliliweka chini ya meza.'),
    Case(2472, 2469, 'Cebuano', 'English', 'Gipili ni Amihan ang duha ka libro, apan wala niya pilia ang mapa.'),
)
