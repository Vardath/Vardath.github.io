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
    Case(2371, 2366, 'Afrikaans', 'English', 'Moenie die twee blou tasse voor sesuur oopmaak nie. Gee hulle môre om halfnege vir die bestuurder.'),
    Case(2372, 2367, 'Icelandic', 'English', 'Marta má ekki hringja í lækninn fyrr en klukkan átta á mánudaginn. Hún á að taka með sér þrjú skjöl.'),
    Case(2373, 2370, 'Thai', 'English', 'วันศุกร์ให้เอาร่มสองคันไปคืนเพื่อนก่อนบ่ายสามโมง แต่อย่าเอากุญแจไปด้วย'),
)
