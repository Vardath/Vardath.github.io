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
    Case(2419, 2416, 'Cebuano', 'English', 'Gikuha ni Lira ang tulo ka baso gikan sa kusina kagahapon, apan wala niya dad-a ang duha ka plato. Mobalik siya ugma.'),
    Case(2420, 2417, 'Swahili', 'English', 'Mariam aliweka vikombe vinne kwenye kabati asubuhi. Aliacha sahani mbili mezani, lakini hakuacha vijiko hapo.'),
    Case(2421, 2418, 'Malagasy', 'English', 'Nividy mofo roa i Hery omaly. Tsy nomeny ny zanany ny mofo satria mbola mafana loatra.'),
)
