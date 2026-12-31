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
    Case(2461, 2458, 'Swahili', 'English', 'Asubuhi Neema alifungua duka. Alilifunga baada ya chakula cha mchana.'),
    Case(2462, 2459, 'Swahili', 'English', 'Jana Omari alinunua kitabu. Leo atakipeleka shuleni.'),
    Case(2463, 2460, 'Cebuano', 'English', 'Sa hapon, gidala ni Lito ang tulo ka habol ngadto sa balay, dili ngadto sa tindahan.'),
)
