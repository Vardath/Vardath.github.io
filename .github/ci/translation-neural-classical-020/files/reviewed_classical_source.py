"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2293,2278,'Natthi rāgasamo aggi, Natthi dosasamo kali; Natthi khandhasamā dukkhā, Natthi santiparaṁ sukhaṁ.','Translate this Pali passage (Dhammapada 202) into English, with separate literal translation, contextual word meanings and interpretation.'),
)
