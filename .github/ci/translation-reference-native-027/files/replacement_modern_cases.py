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
    Case(2422, 2419, 'Cebuano', 'English', 'Gibilin ni Kai ang duha ka libro sa lamesa kagahapon. Dili niya dad-on ang tulo ka bag ugma.'),
    Case(2423, 2420, 'Swahili', 'English', 'Juma aliweka vikombe vitatu ndani ya kabati asubuhi. Aliweka sahani mbili juu ya meza, lakini hakuweka kijiko chochote ndani ya kabati.'),
    Case(2424, 2421, 'Malagasy', 'English', 'Nametraka paoma efatra teo ambony latabatra i Solo omaly. Tsy nalainy ireo paoma roa tao anaty harona.'),
)
