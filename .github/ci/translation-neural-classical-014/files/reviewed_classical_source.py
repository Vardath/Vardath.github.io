"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2215,2184,"Magister discipulos monuit ut libros aperirent; alter puer iam epistulam legerat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2216,2185,"Na kahāpaṇavassena, titti kāmesu vijjati; appassādā dukhā kāmā, iti viññāya paṇḍito.","Translate this Pali passage (Dhammapada 186) into English, with separate literal translation, contextual word meanings and interpretation."),
    ClassicalSource(2217,2186,"וַיֵּלֶךְ אַבְרָם כַּאֲשֶׁר דִּבֶּר אֵלָיו יְהוָה וַיֵּלֶךְ אִתּוֹ לוֹט וְאַבְרָם בֶּן־חָמֵשׁ שָׁנִים וְשִׁבְעִים שָׁנָה בְּצֵאתוֹ מֵחָרָן׃","Translate this Biblical Hebrew passage (Genesis 12:4) into English, with separate literal translation, Roman transliteration, contextual word meanings and interpretation."),
    ClassicalSource(2218,2187,"rājantam adhvarāṇāṃ gopām ṛtasya dīdivim | vardhamānaṃ sve dame","Translate this Vedic Sanskrit passage (Rigveda 1.1.8) into English with separate literal translation, contextual meanings of each word and interpretation."),
)
