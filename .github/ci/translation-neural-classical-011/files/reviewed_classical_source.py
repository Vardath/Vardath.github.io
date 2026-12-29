"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2127,2028,"Mercator servum rogavit ut nuntium ad portum ferret; navis tamen ante lucem discesserat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2128,2029,"Sabbe tasanti daṇḍassa, sabbe bhāyanti maccuno; Attānaṃ upamaṃ katvā, na haneyya na ghātaye.","Translate this Pali text (Dhammapada 129) into English, with separate literal translation, contextual word meanings and interpretive notes."),
    ClassicalSource(2129,2030,"וַיֹּאמֶר אַל־תִּקְרַב הֲלֹם שַׁל־נְעָלֶיךָ מֵעַל רַגְלֶיךָ כִּי הַמָּקוֹם אֲשֶׁר אַתָּה עוֹמֵד עָלָיו אַדְמַת־קֹדֶשׁ הוּא׃","Translate this Biblical Hebrew passage (Exodus 3:5) into English, with separate literal translation, Roman transliteration, contextual word meanings and interpretation."),
    ClassicalSource(2130,2031,"rājantam adhvarāṇāṃ gopām ṛtasya dīdivim vardhamānaṃ sve dame","Translate this Vedic Sanskrit passage (Rigveda 1.1.8) into English with separate literal translation, contextual meanings of each word and interpretation."),
)
