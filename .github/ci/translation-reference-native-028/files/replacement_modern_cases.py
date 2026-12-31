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
    Case(2425, 2422, 'Cebuano', 'English', 'Gibilin ni Lian ang payong didto sa estasyon. Mopalit siya og bag-ong sapatos ugma.'),
    Case(2426, 2423, 'Swahili', 'English', 'Mama alinunua machungwa sita sokoni jana. Aliwaosha watoto wawili kabla ya chakula cha jioni.'),
    Case(2427, 2424, 'Malagasy', 'English', 'Nividy paoma dimy i Fara androany. Tsy nomeny an’i Mamy ny harona satria simba ilay izy.'),
)
