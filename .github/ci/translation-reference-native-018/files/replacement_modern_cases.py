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
    Case(2401, 2399, "Swahili", "English", "Asha alimpa Baraka funguo mbili jana jioni, lakini alibaki na ufunguo wa ofisi."),
    Case(2402, 2400, "Afrikaans", "English", "Die bestuurder moet die sewe verseëlde bokse môre voor elfuur by die stasie aflaai, en nie by die hawe nie."),
)
