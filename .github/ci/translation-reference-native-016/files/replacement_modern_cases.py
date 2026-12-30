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
    Case(2397, 2395, 'Swahili', 'English', 'Jana Halima alikopa vitabu viwili kutoka kwa Baraka; tafadhali virudishe maktabani kabla ya saa nne asubuhi kesho.'),
    Case(2398, 2396, 'Afrikaans', 'English', 'Pieter het nie die drie rooi tasse verkoop nie; sy suster moet môre voor twaalfuur twee daarvan by die skool aflaai.'),
)
