"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1968,1928,'Senator servum misit ut tabulas ad iudicem ferret; ancilla tamen ianuam iam clauserat.','Translate this Latin passage into English, with separate literal translation, individual contextual word meanings and interpretive notes.'),
    ClassicalSource(1969,1930,'וַיִּתֵּ֥ן אֹתָ֛ם אֱלֹהִ֖ים בִּרְקִ֣יעַ הַשָּׁמָ֑יִם לְהָאִ֖יר עַל־הָאָֽרֶץ׃','Translate this Biblical Hebrew (Genesis 1:17) into English, with separate literal translation, Roman transliteration, individual contextual word meanings and interpretive notes.'),
    ClassicalSource(1970,1931,'pāvakā naḥ sarasvatī vājebhiḥ vājinīvatī yajñam vaṣṭu dhiyāvasuḥ','Translate this Vedic Sanskrit passage (Rigveda 1.3.10) into English, with separate literal translation, IAST transliteration, individual contextual word meanings and interpretive notes.'),
)
