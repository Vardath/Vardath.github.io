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
    Case(2503, 2500, 'Swahili', 'English', 'Alifungua dirisha, kisha akafunga pazia.'),
    Case(2504, 2501, 'Malagasy', 'English', "Nitondra boky roa tany amin'ny tranomboky i Lala."),
    Case(2505, 2502, 'Malagasy', 'English', 'Nahita saka telo i Koto ary nanome azy ireo rano.'),
)
