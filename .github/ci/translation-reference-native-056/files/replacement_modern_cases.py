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
    Case(2506, 2503, 'Swahili', 'English', 'Aliweka kikombe juu ya meza, lakini hakufungua mlango.'),
    Case(2507, 2504, 'Malagasy', 'English', 'Nividy trondro efatra teny an-tsena i Soa.'),
    Case(2508, 2505, 'Malagasy', 'English', 'Nandre feo hafahafa i Fara, dia nanidy ny varavarana izy.'),
)
