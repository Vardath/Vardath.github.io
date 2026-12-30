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
    Case(2403, 2401, "Swahili", "English", "Rehema alimpa Hamisi kikombe kimoja jana asubuhi, kisha akarudisha vikombe vitatu kabatini."),
    Case(2404, 2402, "Afrikaans", "English", "Die apteker moet die medisyne voor sesuur by die kliniek aflewer; die leë houers kan eers môre terugkom."),
)
