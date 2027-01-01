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
    Case(2512, 2510, 'Malagasy', 'English', "Nijery ny lanitra i Vola, dia nandeha nody izy."),
    Case(2513, 2510, 'Malagasy', 'English', "Nividy akanjo vaovao i Tiana, fa tsy nividy kiraro."),
    Case(2514, 2511, 'Swahili', 'English', "Aliweka chupa mbili kwenye rafu kabla ya kuondoka."),
)
