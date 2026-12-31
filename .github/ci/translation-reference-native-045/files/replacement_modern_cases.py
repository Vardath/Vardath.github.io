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
    Case(2476, 2473, 'Swahili', 'English', 'Faraja alisukuma kiti. Kisha alifuta meza.'),
    Case(2477, 2474, 'Swahili', 'English', 'Binti yangu alikata karatasi. Kisha aliikunja.'),
    Case(2478, 2475, 'Cebuano', 'English', 'Gisulat ni Diwa ang ngalan, apan wala niya sulata ang petsa.'),
)
