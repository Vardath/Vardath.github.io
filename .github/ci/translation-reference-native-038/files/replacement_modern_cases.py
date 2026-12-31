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
    Case(2455, 2452, 'Swahili', 'English', 'Asubuhi Faraji aliazima vijiko vitatu kutoka kwa jirani. Alivirudisha kabla ya Ijumaa.'),
    Case(2456, 2453, 'Swahili', 'English', 'Kabla ya adhuhuri, Pendo aliazima kikombe kutoka kwa jirani wake. Alikirudisha kesho yake.'),
    Case(2457, 0, 'Cebuano', 'English', 'Sa Sabado sa buntag, dad-on ni Liza ang upat ka botelya sa tubig ngadto sa eskwelahan, dili sa merkado.'),
)
