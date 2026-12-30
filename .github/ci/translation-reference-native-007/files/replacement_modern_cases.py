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
    Case(2378, 2368, 'Burmese', 'English', 'အင်္ဂါနေ့ မွန်းတည့်ချိန်မတိုင်မီ အစ်ကို့ဆီ ထီးနှစ်လက် ယူသွားပါ။ ကြာသပတေးနေ့မှာ စောင်ကို အိမ်နီးချင်းဆီ ပြန်ပေးပါ။'),
    Case(2379, 2369, 'Swahili', 'English', 'Dada yangu aliazima vitabu viwili kutoka kwa jirani. Kesho kabla ya saa sita mchana, mrudishie vitabu vyote viwili.'),
)
