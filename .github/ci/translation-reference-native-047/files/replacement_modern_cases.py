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
    Case(2482, 2479, 'Swahili', 'English', 'Baraka alibeba kikapu. Kisha alikiweka mezani.'),
    Case(2483, 2480, 'Swahili', 'English', 'Baba yangu alipika ndizi tatu. Kisha alizila.'),
    Case(2484, 2481, 'Cebuano', 'English', 'Gibasa ni Rosa ang teksto kagahapon, apan wala niya basaha ang mantalaan.'),
)
