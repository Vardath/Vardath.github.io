# New source-only modern holdouts; independent meanings are outside Cobble.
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
    Case(2509, 2507, 'Malagasy', 'English', "Nanasa akanjo roa teo amoron-drano i Miora."),
    Case(2510, 2508, 'Malagasy', 'English', 'Nandre lakolosy i Noro, dia namono ny jiro izy.'),
    Case(2511, 2506, 'Swahili', 'English', 'Alirudisha vitabu viwili kwa jirani, lakini hakuchukua kalamu yoyote.'),
)
