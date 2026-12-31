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
    Case(2479, 2476, 'Swahili', 'English', 'Tumaini alifungua mlango. Kisha alifuta kioo.'),
    Case(2480, 2477, 'Swahili', 'English', 'Mama yangu alikata mkate. Baadaye aliula.'),
    Case(2481, 2478, 'Cebuano', 'English', 'Gibasa ni Tala ang sulat, apan wala niya basaha ang libro.'),
)
