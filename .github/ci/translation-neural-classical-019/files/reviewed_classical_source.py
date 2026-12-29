"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2281,2248,"וְיִשְׁמָעֵאל בְּנוֹ בֶּן־שְׁלֹשׁ עֶשְׂרֵה שָׁנָה בְּהִמֹּלוֹ אֵת בְּשַׂר עָרְלָתוֹ׃","Translate this Biblical Hebrew passage (Genesis 17:25) into English with separate literal translation, contextual meanings for each word and interpretation."),
    ClassicalSource(2294,2279,'Magister discipulum rogavit ut fenestram aperiret; puella iam tabulam deleverat.','Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation.'),
    ClassicalSource(2295,2280,'vāyo tava prapṛñcatī dhenā jigāti dāśuṣe urūcī somapītaye','Translate this Vedic Sanskrit passage (Rigveda 1.2.3) into English with separate literal translation, contextual meanings of each word and interpretation.'),
)
