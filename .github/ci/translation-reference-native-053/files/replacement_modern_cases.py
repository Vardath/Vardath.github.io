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
    Case(2497, 2494, 'Swahili', 'English', 'Tulinunua vikombe vitatu, kisha tukavivunja.'),
    Case(2498, 2495, 'Swahili', 'English', 'Aliosha sahani lakini hakumpa mgeni maji.'),
    Case(2499, 2496, 'Malagasy', 'English', 'Nividy akondro roa i Soa, saingy tsy nihinana azy ireo.'),
)
