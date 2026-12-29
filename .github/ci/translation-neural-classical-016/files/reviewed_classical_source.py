"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2278,2240,"Jayaṁ veraṁ pasavati, dukkhaṁ seti parājito; Upasanto sukhaṁ seti, hitvā jayaparājayaṁ.","Translate this Pali passage (Dhammapada 201) into English, with separate literal translation, contextual word meanings and interpretation."),
    ClassicalSource(2279,2247,"Mercator servum monuit ut ianuam clauderet; puella iam epistulam miserat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2280,2241,"vāya ukthebhir jarante tvām acchā jaritāraḥ sutasomā aharvidaḥ","Translate this Vedic Sanskrit passage (Rigveda 1.2.2) into English with separate literal translation, contextual meanings of each word and interpretation."),
)
