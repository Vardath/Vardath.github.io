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
    Case(2344, 2290, 'Afrikaans', 'English', 'Die verpleegkundige het twee ongeopende bottels in die kas gebêre. Sy het die gebreekte bottel weggegooi voordat die kinders teruggekom het.'),
    Case(2345, 2290, 'Afrikaans', 'English', 'Die jongste broer het gister sy buurvrou se fiets geleen. Hy sal dit eers môre ná middagete teruggee.'),
    Case(2346, 2291, 'Icelandic', 'English', 'Bækurnar þrjár voru í lokuðum skáp, en kennarinn skildi eftir eina óskemmda mynd á borðinu.'),
    Case(2347, 2291, 'Icelandic', 'English', 'Yngri systirin tók rauða ullarhúfuna með sér á fimmtudaginn. Hún skilaði henni ekki fyrr en á laugardagsmorgun.'),
)
