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
    Case(2406, 2403, 'Swahili', 'English', 'Jana jioni Neema alimpa Bakari funguo mbili, kisha akaweka ufunguo mwingine mezani.'),
    Case(2405, 2404, 'Afrikaans', 'English', 'Die bibliotekaris het die beskadigde boeke gister aan die boekbinder oorhandig; die nuwe etikette moet voor halfelf by die kantoor afgelewer word.'),
)
