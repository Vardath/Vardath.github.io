"""Held-out classical source-only fixture; no evaluator answer."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1964,1929,'Na taṁ mātā pitā kayirā, aññe vāpi ca ñātakā; Sammāpaṇihitaṁ cittaṁ, seyyaso naṁ tato kare.','Translate this Pali text (Dhammapada 43) into English, with separate literal translation, individual contextual word meanings and interpretive notes.'),
)
