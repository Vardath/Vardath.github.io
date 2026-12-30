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
    Case(2385, 2379, 'Swahili', 'English', 'Usimpe Amina funguo kabla ya Ijumaa. Baada ya saa mbili asubuhi, rudisha vitabu vyote viwili maktabani.'),
    Case(2386, 2378, 'Burmese', 'English', 'သောကြာနေ့မတိုင်မီ မောင်မောင်ကို စာအုပ်မပေးပါနှင့်။ စနေနေ့ မွန်းလွဲ သုံးနာရီခွဲတွင် အစ်ကို့ထံ ထီးနှစ်ချောင်း ပြန်ပေးပါ။'),
    Case(2387, 2381, 'Polish', 'English', 'Nie pożyczaj Marii samochodu przed środą. Po południu odbierz od niej obie torby, ale zostaw czerwony klucz.'),
)
