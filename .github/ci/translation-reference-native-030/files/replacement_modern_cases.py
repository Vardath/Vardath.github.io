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
    Case(2431, 2428, 'Cebuano', 'English', 'Nagdala si Ariel og duha ka baso ngadto sa kusina. Gibilin niya ang usa sa lamesa.'),
    Case(2432, 2429, 'Swahili', 'English', 'Dada alinunua machungwa matatu juzi. Aliweka mawili kwenye kikapu na akala moja.'),
    Case(2433, 2430, 'Malagasy', 'English', 'Nividy akanjo vaovao i Lova omaly. Tsy nentiny tany an-tsena ilay akanjo satria mbola lena.'),
)
