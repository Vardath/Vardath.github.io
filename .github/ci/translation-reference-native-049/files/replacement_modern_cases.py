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
    Case(2488, 2486, 'Swahili', 'English', 'Nilikamata panzi wawili. Baadaye niliwala.'),
    Case(2489, 2485, 'Swahili', 'English', 'Amani alifungua mlango. Baadaye aliufunga.'),
    Case(2490, 2487, 'Cebuano', 'English', 'Wala ipadala ni Nena ang sulat, apan gipadala niya ang pakete.'),
)
