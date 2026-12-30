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
    Case(2414, 2411, 'Swahili', 'English', 'Zawadi aliosha vijiko vitatu na mabakuli manne, kisha akaweka vijiko kabatini na mabakuli juu ya meza.'),
    Case(2415, 0, 'Malagasy', 'English', 'Tsy nandeha tany an-tsena i Lala omaly satria narary ny zanany. Nividy mofo telo sy ronono roa tavoahangy i Solo.'),
    Case(2416, 0, 'Cebuano', 'English', 'Si Liza mipalit og tulo ka libro, apan duha ra ang iyang gidala sa eskwelahan. Ugma ibalik niya ang usa sa tindahan.'),
)
