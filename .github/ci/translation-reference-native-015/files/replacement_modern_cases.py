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
    Case(2395, 2393, 'Swahili', 'English', 'Neema hakumpa Juma funguo zote tatu jana; tafadhali acha mbili ofisini kabla ya saa sita mchana kesho.'),
    Case(2396, 2394, 'Afrikaans', 'English', 'Moenie die groen bottel oopmaak voordat Lea terugkom nie. Haar broer het gister twee pakkies gebring; môre moet hy een by die apteek afgee.'),
)
