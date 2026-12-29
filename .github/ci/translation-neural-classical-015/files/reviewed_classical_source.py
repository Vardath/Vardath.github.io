"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2240,2216,"Api dibbesu kāmesu ratiṃ so nādhigacchati; taṇhakkhayarato hoti sammāsambuddhasāvako.","Translate this Pali passage (Dhammapada 187) into English, with separate literal translation, contextual word meanings and interpretation."),
    ClassicalSource(2241,2218,"vāyav ā yāhi darśateme somā araṃkṛtāḥ | teṣāṃ pāhi śrudhī havam","Translate this Vedic Sanskrit passage (Rigveda 1.2.1) into English with separate literal translation, contextual meanings of each word and interpretation."),
    ClassicalSource(2247,2215,"Magistra pueros rogavit ut epistulas scriberent; unus discipulus iam librum legerat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2248,2217,"וְאַבְרָם בֶּן־שְׁמֹנִים שָׁנָה וְשֵׁשׁ שָׁנִים בְּלֶדֶת־הָגָר אֶת־יִשְׁמָעֵאל לְאַבְרָם׃","Translate this Biblical Hebrew passage (Genesis 16:16) into English, with separate literal translation, Roman transliteration, contextual word meanings and interpretation."),
)
