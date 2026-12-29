"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(2028,1968,"Magistra puerum misit ut epistulam ad medicum ferret; ianitor tamen portam iam clauserat.","Translate this Latin passage into English, with separate literal translation, contextual meanings for each word and grammatical interpretation."),
    ClassicalSource(2029,1995,"Attā hi attano nātho, ko hi nātho paro siyā; Attanā hi sudantena, nāthaṁ labhati dullabhaṁ.","Translate this Pali text (Dhammapada 160) into English, with separate literal translation, contextual word meanings and interpretive notes."),
    ClassicalSource(2030,1969,"וַיֹּאמֶר אֲלֵיהֶם עִבְרִי אָנֹכִי וְאֶת־יְהוָה אֱלֹהֵי הַשָּׁמַיִם אֲנִי יָרֵא אֲשֶׁר־עָשָׂה אֶת־הַיָּם וְאֶת־הַיַּבָּשָֽׁה׃","Translate this Biblical Hebrew passage (Jonah 1:9) into English, with separate literal translation, Roman transliteration, contextual word meanings and interpretation."),
    ClassicalSource(2031,1970,"codayitrī sūnṛtānāṃ cetantī sumatīnām yajñaṃ dadhe sarasvatī","Translate this Vedic Sanskrit passage (Rigveda 1.3.11) into English with separate literal translation, contextual meanings of each word and interpretation."),
)
