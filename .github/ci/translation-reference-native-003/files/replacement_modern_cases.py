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
    Case(2366, 2361, 'Afrikaans', 'English', 'Die verpleegster het vir Pieter gesê dat hy môre sy medisyne moet saambring. Hy mag nie voor agtuur eet nie.'),
    Case(2367, 2362, 'Icelandic', 'English', 'Jón á að skila lyklunum á fimmtudaginn fyrir klukkan þrjú. Hann má ekki skilja þá eftir í bílnum.'),
    Case(2368, 2363, 'English', 'Burmese', 'My younger sister borrowed two umbrellas from the neighbour. She must return both before noon on Friday.', 'multilingual'),
    Case(2369, 2364, 'Swahili', 'English', 'Juma alinunua kilo tatu za mchele jana, lakini hakununua maharagwe. Atampa dada yake kilo moja kesho.', 'multilingual'),
    Case(2370, 2365, 'Thai', 'English', 'พรุ่งนี้อย่าลืมเอาหนังสือสามเล่มไปคืนครูก่อนเที่ยง แต่เก็บสมุดไว้ที่บ้าน'),
)
