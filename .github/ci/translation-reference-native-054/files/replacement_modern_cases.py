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
    Case(2500, 2497, 'Swahili', 'English', 'Alifunga mlango, lakini hakuzima taa.'),
    Case(2501, 2498, 'Malagasy', 'English', 'Nitondra seza telo tany an-tsekoly i Fara.'),
    Case(2502, 2499, 'Malagasy', 'English', 'Nahita alika roa i Hery, ary namahana azy ireo.'),
)
