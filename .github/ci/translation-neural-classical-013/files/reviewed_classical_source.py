"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2184,2143,"Custos pueros rogavit ut portas clauderent; mercatores autem iam e foro discesserant.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2185,2144,"Anūpavādo anūpaghāto, pātimokkhe ca saṃvaro; mattaññutā ca bhattasmiṃ, pantañca sayanāsanaṃ; adhicitte ca āyogo, etaṃ buddhāna sāsanaṃ.","Translate this Pali passage (Dhammapada 185) into English, with separate literal translation, contextual word meanings and interpretation."),
    ClassicalSource(2186,2145,"וַיֹּאמֶר יְהוָה אֶל־אַבְרָם לֶךְ־לְךָ מֵאַרְצְךָ וּמִמּוֹלַדְתְּךָ וּמִבֵּית אָבִיךָ אֶל־הָאָרֶץ אֲשֶׁר אַרְאֶךָּ׃","Translate this Biblical Hebrew passage (Genesis 12:1) into English, with separate literal translation, Roman transliteration, contextual word meanings and interpretation."),
    ClassicalSource(2187,2146,"upa tvāgne dive-dive doṣāvastar dhiyā vayam | namo bharanta emasi","Translate this Vedic Sanskrit passage (Rigveda 1.1.7) into English with separate literal translation, contextual meanings of each word and interpretation."),
)
