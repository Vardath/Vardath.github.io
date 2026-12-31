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
    Case(2434, 2431, 'Cebuano', 'English', 'Nagdala si Nilo og tulo ka libro sa eskwelahan. Gibilin niya ang usa didto.'),
    Case(2435, 2432, 'Swahili', 'English', 'Dada alinunua mikate miwili asubuhi. Akala mmoja na akampa jirani ule mwingine.'),
    Case(2436, 2433, 'Malagasy', 'English', 'Nividy kiraro vaovao i Tiana omaly. Tsy nanao ireo kiraro ireo i Tiana satria mbola lena.'),
)
