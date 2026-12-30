# Source-only fresh modern holdouts. Independent semantic rubrics remain separate.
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
    Case(2417, 2414, 'Swahili', 'English', 'Asubuhi Neema aliosha sahani tano na vijiko viwili. Aliweka sahani mezani, lakini hakuviacha vijiko hapo.'),
    Case(2418, 2415, 'Malagasy', 'English', 'Nividy rano telo tavoahangy i Fara omaly. Tsy nomeny ny zanany ny rano satria mbola nangatsiaka loatra.'),
)
