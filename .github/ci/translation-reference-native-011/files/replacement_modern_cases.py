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
    Case(2389, 2382, 'Thai', 'English', 'อย่าเปิดหน้าต่างก่อนวันพุธ หลังหกโมงเย็นให้นำกระเป๋าสองใบไปที่สถานีรถไฟ'),
    Case(2390, 2383, 'Lithuanian', 'English', 'Prieš pusę aštuonių užrakink galines duris. Po pusės dešimtos grąžink abi knygas į biblioteką.'),
    Case(2391, 2380, 'Afrikaans', 'English', 'Moenie die venster voor halfnege oopmaak nie. Bring ná halftwaalf al drie sakke stasie toe.'),
)
