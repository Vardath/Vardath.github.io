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
    Case(2382, 2377, 'Thai', 'English', 'พรุ่งนี้ให้ไปถึงสถานีก่อนเจ็ดโมงเช้า หลังสามทุ่มครึ่งอย่าเปิดประตู'),
    Case(2383, 2375, 'Lithuanian', 'English', 'Penktadienį prieš pusę šešių nuneškite du baltus vokus į paštą. Neatplėškite jų.'),
    Case(2384, 2374, 'Irish', 'English', 'Ná tabhair an leabhar do Sheán go dtí an Luan. Tar éis a naoi ar maidin, cuir an dá chóta sa chófra.'),
)
