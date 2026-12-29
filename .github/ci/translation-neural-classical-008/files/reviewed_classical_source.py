"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1995,1964,"Na paresaṁ vilomāni, na paresaṁ katākataṁ; Attanova avekkheyya, katāni akatāni ca.","Translate this Pali text (Dhammapada 50) into English, with separate literal translation, individual contextual word meanings and interpretive notes."),
)
