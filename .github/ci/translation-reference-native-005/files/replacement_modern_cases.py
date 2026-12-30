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
    Case(2374, 0, 'Irish', 'English', 'Ná cuir an dá eochair sa bhosca go dtí Déardaoin. Tabhair an mála dearg do Mháire tar éis a seacht ar maidin.'),
    Case(2375, 0, 'Lithuanian', 'English', 'Neatidarykite mėlyno voko iki penktadienio. Rytoj prieš pusę devynių nuneškite tris knygas į biblioteką.'),
    Case(2376, 0, 'Polish', 'English', 'Nie oddawaj Marcie obu kluczy przed środą. W czwartek przynieś jej trzy kopie umowy, ale nie oryginał.'),
)
