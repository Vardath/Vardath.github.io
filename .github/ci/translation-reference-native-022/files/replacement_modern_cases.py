# Source-only fresh modern holdouts. Independent semantic rubrics remain separate.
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
    Case(2410, 2408, 'Swahili', 'English', 'Baraka aliosha vikombe vitano na vijiko viwili, kisha akaviweka vyote kabatini.'),
    Case(2409, 2407, 'Afrikaans', 'English', 'Môre moet die werktuigkundige die gereedskap voor kwart voor agt by die werkswinkel aflewer; die faktuur kan later kom.'),
)
