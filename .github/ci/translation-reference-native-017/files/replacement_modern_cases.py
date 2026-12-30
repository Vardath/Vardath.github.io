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
    Case(2399, 2397, "Swahili", "English", "Rehema atamrudishia Musa funguo nne kabla ya saa tatu asubuhi Jumamosi, si Alhamisi."),
    Case(2400, 2398, "Afrikaans", "English", "Moenie die drie leë kratte verkoop nie; Lindiwe moet hulle Maandag ná tweeuur by die kliniek aflaai."),
)
