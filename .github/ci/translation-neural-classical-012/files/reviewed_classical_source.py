"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2143,2127,"Magister discipulum monuit ut litteras ad amicum scriberet; amicus autem iam ex urbe profectus erat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2144,2128,"Sabbapāpassa akaraṇaṃ, kusalassa upasampadā, sacittapariyodapanaṃ, etaṃ Buddhāna sāsanaṃ.","Translate this Pali passage (Dhammapada 183) into English, with separate literal translation, contextual word meanings and interpretation."),
    ClassicalSource(2145,2129,"וַיֹּאמֶר אָנֹכִי אֱלֹהֵי אָבִיךָ אֱלֹהֵי אַבְרָהָם אֱלֹהֵי יִצְחָק וֵאלֹהֵי יַעֲקֹב וַיַּסְתֵּר מֹשֶׁה פָּנָיו כִּי יָרֵא מֵהַבִּיט אֶל־הָאֱלֹהִים׃","Translate this Biblical Hebrew passage (Exodus 3:6) into English, with separate literal translation, Roman transliteration, contextual word meanings and interpretation."),
    ClassicalSource(2146,2130,"sa naḥ piteva sūnave 'gne sūpāyano bhava | sacasvā naḥ svastaye","Translate this Vedic Sanskrit passage (Rigveda 1.1.9) into English with separate literal translation, contextual meanings of each word and interpretation."),
)
