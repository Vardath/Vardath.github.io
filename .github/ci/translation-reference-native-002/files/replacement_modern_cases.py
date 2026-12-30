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
    Case(2361, 2353, 'Afrikaans', 'English', 'Moenie die drie gebreekte stoele verkoop nie. Die timmerman sal hulle herstel voordat die winkel Vrydag oopmaak.'),
    Case(2362, 2355, 'Icelandic', 'English', 'Á miðvikudaginn keypti Elín fjögur epli en enga peru. Hún gaf yngri systur sinni tvö eplanna.'),
    Case(2363, 2356, 'English', 'Burmese', 'The doctor asked the older brother to wait outside. Do not give the child the medicine before six in the evening.', 'multilingual'),
    Case(2364, 2357, 'English', 'Swahili', 'The driver returned the empty basket to Amina on Tuesday. She had lent him five baskets, not four.', 'multilingual'),
    Case(2365, 0, 'Thai', 'English', 'พี่สาวซื้อไข่หกฟองเมื่อวานนี้ แต่ไม่ได้ซื้อนม วันนี้เธอจะนำไข่สองฟองไปให้เพื่อน'),
)
