"""Source-only classical holdout; evaluator reference separate from app."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1162,16,'अग्ने यं यज्ञमध्वरं विश्वतः परिभूरसि । स इद्देवेषु गच्छति ॥','What is the English translation of the attached Sanskrit verse, with separate IAST transliteration, coherent literal rendering, literal word meanings and interpretive notes?'),
)
