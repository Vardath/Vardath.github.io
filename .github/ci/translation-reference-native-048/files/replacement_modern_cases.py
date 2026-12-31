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
    Case(2485, 2482, 'Swahili', 'English', 'Zawadi alinunua kikapu. Baadaye alikiweka kabatini.'),
    Case(2486, 2483, 'Swahili', 'English', 'Mama yangu alipika samaki wawili. Kisha aliwala.'),
    Case(2487, 2484, 'Cebuano', 'English', 'Gibasa ni Mila ang pahina, apan wala niya basaha ang sulat.'),
)
