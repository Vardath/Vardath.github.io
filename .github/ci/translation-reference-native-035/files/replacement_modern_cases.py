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
    Case(2446, 2443, 'Cebuano', 'English', 'Gidala ni Lino ang tulo ka botelya sa merkado sa hapon. Gibilin niya ang duha didto.'),
    Case(2447, 2444, 'Swahili', 'English', 'Jioni Tumaini alipokea vitabu viwili kutoka kwa mwalimu. Alivirudisha baada ya alfajiri.'),
    Case(2448, 0, 'Esperanto', 'English', 'Malgraŭ la pluvo, Lidia pruntis du librojn al najbaro. La najbaro promesis redoni ilin antaŭ vendredo.'),
)
