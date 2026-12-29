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
    Case(2353, 2348, 'Afrikaans', 'English', 'Die verpleegster het die droë komberse ingedra voordat dit begin reën het. Sy het die nat jasse buite gelos.'),
    Case(2354, 2349, 'Afrikaans', 'English', 'Die bakker het die laaste brood vir haar jonger broer gehou. Hy sal dit eers oormôre kom haal.'),
    Case(2355, 2350, 'Icelandic', 'English', 'Þrír gestir biðu við opnar dyr. Konan bar tvo tóma bolla inn í eldhúsið.'),
    Case(2356, 2351, 'English', 'Burmese', 'The carpenter put four nails and two screws in a metal box. Leave the hammer beside the door until tomorrow.', 'multilingual'),
    Case(2357, 2352, 'English', 'Swahili', 'After breakfast, give the ripe mangoes to the children. Keep the two green bananas for their teacher.', 'multilingual'),
)
