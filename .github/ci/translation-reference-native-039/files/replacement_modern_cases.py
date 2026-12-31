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
    Case(2458, 2455, 'Swahili', 'English', 'Asubuhi Halima alifungua lango la bustani. Alilifunga kabla ya mvua.'),
    Case(2459, 2455, 'Swahili', 'English', 'Jioni Baraka alichukua kikapu kutoka dukani. Asubuhi iliyofuata alikipeleka sokoni.'),
    Case(2460, 2457, 'Cebuano', 'English', 'Ugma sa hapon, dad-on ni Rosa ang duha ka habol ngadto sa ospital, dili sa hotel.'),
)
