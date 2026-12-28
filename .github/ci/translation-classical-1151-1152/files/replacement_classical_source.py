"""Source-only classical holdout; evaluator reference separate from app."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1151,16,'अग्निना रयिमश्नवत् पोषमेव दिवेदिवे । यशसं वीरवत्तमम् ॥','What is the English translation of the attached Sanskrit verse, with separate IAST transliteration, literal word meanings and interpretive notes?'),
    ClassicalSource(1152,17,'וַיֹּאמֶר אֱלֹהִים יְהִי רָקִיעַ בְּתוֹךְ הַמָּיִם וִיהִי מַבְדִּיל בֵּין מַיִם לָמָיִם׃','What is the English translation of the attached Biblical Hebrew passage, with separate literal rendering and grammatical ambiguity notes?'),
)
