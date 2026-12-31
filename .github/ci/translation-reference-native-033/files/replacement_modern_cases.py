# Fresh source-only modern holdouts; expected meanings remain outside Cobble.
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
    Case(2440, 2437, 'Cebuano', 'English', 'Gisulat ni Lito ang sulat sa buntag. Gibilin niya kini sa iyang igsoon.'),
    Case(2441, 2438, 'Swahili', 'English', 'Jioni Neema aliazima vitabu viwili kutoka kwa mwalimu wake. Alivirudisha asubuhi iliyofuata.'),
    Case(2442, 2439, 'Malagasy', 'English', "Nahita lakile i Miora teny an-dalana. Nentiny tany an-trano izany, ary nomeny an’i Rina."),
)
