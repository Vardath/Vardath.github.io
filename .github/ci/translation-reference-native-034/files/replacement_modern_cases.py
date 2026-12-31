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
    Case(2443, 2440, 'Cebuano', 'English', 'Sa buntag, gidala ni Ben ang duha ka payong sa eskwelahan. Gibilin niya ang usa didto.'),
    Case(2444, 2441, 'Swahili', 'English', 'Jioni Zawadi alipokea vikombe vitatu kutoka kwa mgeni. Alivirudisha vyote kabla ya adhuhuri.'),
    Case(2445, 2442, 'Malagasy', 'English', 'Nividy lakile tao an-tsena i Hery. Nentiny tany am-piasana izany.'),
)
