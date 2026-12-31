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
    Case(2428, 2425, 'Cebuano', 'English', 'Gipalit ni Rene ang tulo ka itlog sa merkado kagahapon. Mobalik siya didto ugma.'),
    Case(2429, 2426, 'Swahili', 'English', 'Baba alinunua maembe manne sokoni juzi. Aliwapa watoto wawili maembe hayo baada ya chakula cha mchana.'),
    Case(2430, 2427, 'Malagasy', 'English', 'Nametraka boky roa teo ambony latabatra i Noro omaly. Tsy nalainy ilay boky mena satria lena ilay izy.'),
)
