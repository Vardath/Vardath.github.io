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
    Case(2437, 2434, 'Cebuano', 'English', 'Gipalit ni Ana ang duha ka mangga sa merkado kagahapon. Gihatag niya ang usa sa iyang igsoon.'),
    Case(2438, 2435, 'Swahili', 'English', 'Asubuhi Musa aliazima mwavuli kutoka kwa jirani yake. Aliurudisha jioni kabla ya mvua kuanza.'),
    Case(2439, 2436, 'Malagasy', 'English', 'Nividy paoma telo i Soa teny an-tsena. Nomeny an’i Lala ny iray, ary nohaniny ny roa.'),
)
