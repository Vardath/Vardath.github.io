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
    Case(2467, 2464, 'Swahili', 'English', 'Rehema alihamisha kiti kwa sababu ya mvua. Kisha alikipeleka ndani.'),
    Case(2468, 2465, 'Swahili', 'English', 'Jioni Bahati alisoma barua. Kesho ataiandika tena.'),
    Case(2469, 2466, 'Cebuano', 'English', 'Kagahapon, gipalit ni Dalisay ang tulo ka tasa, apan wala niya palita ang plato.'),
)
