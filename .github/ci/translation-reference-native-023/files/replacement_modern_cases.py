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
    Case(2411, 2410, 'Swahili', 'English', 'Subira aliosha vijiko vinne na vikombe viwili, kisha akaweka vijiko kwenye droo na vikombe mezani.'),
    Case(2412, 2409, 'Afrikaans', 'English', 'Ná die vergadering moet Nandi die getekende kontrak by die kantoor afhaal, maar sy mag dit nie voor half twee by die kliënt aflewer nie.'),
    Case(2413, 2372, 'Icelandic', 'English', 'Sigríður beið í bókasafninu þar til rigningunni linnti. Hún skilaði tveimur bókum en fékk þrjár að láni.'),
)
