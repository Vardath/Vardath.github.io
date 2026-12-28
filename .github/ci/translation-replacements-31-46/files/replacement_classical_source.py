"""Source-only classical holdout; evaluator reference separate from app."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(31,16,'अग्ने यं यज्ञमध्वरं विश्वतः परिभूरसि । स इद्देवेषु गच्छति ॥','What is the English translation of the attached Sanskrit verse, with separate IAST transliteration, literal word meanings and interpretive notes?'),
    ClassicalSource(32,17,'וְהָאָרֶץ הָיְתָה תֹהוּ וָבֹהוּ וְחֹשֶׁךְ עַל־פְּנֵי תְהוֹם וְרוּחַ אֱלֹהִים מְרַחֶפֶת עַל־פְּנֵי הַמָּיִם׃','What is the English translation of the attached Biblical Hebrew passage, with separate literal rendering and grammatical ambiguity notes?'),
)
