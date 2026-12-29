"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2293,2278,"Natthi rāgasamo aggi, Natthi dosasamo kali; Natthi khandhasamā dukkhā, Natthi santiparaṁ sukhaṁ.","Translate this Pali passage (Dhammapada 202) into English, with separate literal translation, contextual word meanings and interpretation."),
    ClassicalSource(2294,2279,"Magister discipulum rogavit ut fenestram aperiret; puella iam tabulam deleverat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2295,2280,"vāyo tava prapṛñcatī dhenā jigāti dāśuṣe urūcī somapītaye","Translate this Vedic Sanskrit passage (Rigveda 1.2.3) into English with separate literal translation, contextual meanings of each word and interpretation."),
)

