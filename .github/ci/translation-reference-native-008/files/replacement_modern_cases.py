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
    Case(2380, 2371, 'Afrikaans', 'English', 'Moenie die venster voor halfsewe oopmaak nie. Neem ná halfelf twee tasse na die stasie.'),
    Case(2381, 2376, 'Polish', 'English', 'Nie pokazuj Piotrowi rachunku przed piątkiem. W sobotę oddaj mu oba klucze, ale nie kartę.'),
)
