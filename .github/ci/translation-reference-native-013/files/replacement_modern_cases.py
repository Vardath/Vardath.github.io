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
    Case(2388, 2386, 'Burmese', 'English', 'ဗုဒ္ဓဟူးနေ့ မတိုင်မီ မေမေ့ကို သော့မပေးပါနှင့်။ ကြာသပတေးနေ့ မွန်းလွဲ လေးနာရီတွင် ထီးသုံးချောင်းကို စာကြည့်တိုက်သို့ ယူသွားပါ။'),
    Case(2392, 2385, 'Swahili', 'English', 'Usimpe Juma mwavuli kabla ya Alhamisi. Baada ya saa tatu asubuhi, peleka vitabu vitatu maktabani.'),
)
