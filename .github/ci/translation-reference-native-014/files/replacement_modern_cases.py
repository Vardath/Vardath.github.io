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
    Case(2393, 2392, 'Swahili', 'English', 'Asha alimrudishia Musa mwavuli wake jana. Usifungue sanduku hadi Ijumaa; peleka barua mbili hospitalini kabla ya mchana.'),
    Case(2394, 2391, 'Afrikaans', 'English', 'Moenie vir Pieter voor halfsewe in die oggend bel nie. Hy moet die twee sleutels teen kwart oor nege by die biblioteek afgee.'),
)
