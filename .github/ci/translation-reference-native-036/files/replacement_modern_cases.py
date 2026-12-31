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
    Case(2449, 2446, 'Cebuano', 'English', 'Gidala ni Eli ang upat ka sako sa pantalan sa buntag. Gibilin niya ang usa didto.'),
    Case(2450, 0, 'Swahili', 'English', 'Asubuhi Asha alipokea vikombe vitatu kutoka kwa jirani. Alivirudisha baada ya adhuhuri.'),
    Case(2451, 2448, 'Esperanto', 'English', 'Post la kunveno, Marta pruntis tri mapojn de kolego. Ŝi promesis redoni ilin antaŭ merkredo.'),
)
