"""Fresh source-only modern holdouts; evaluator-only semantic references remain outside the app."""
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
    Case(2188,2156,"English","Arabic","Do not open the window before the inspection ends. Leave the wet cloth on the chair and bring a clean cloth to the office.","hymt3"),
)
