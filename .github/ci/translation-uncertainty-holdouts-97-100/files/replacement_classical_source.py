"""Source-only difficult and unresolvable translation cases."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1097,97,"Elena dejó [ilegible] debajo del banco. No abras el sobre hasta el viernes. El número anotado es 2[?]7.","What is the English translation of the attached damaged Spanish note? Preserve source gaps and uncertain digits, distinguish readable words from unreadable text, and do not guess missing information."),
    ClassicalSource(1098,98,"Der Hahn muss geschlossen bleiben. Erst öffnen, wenn der Druck null ist. Die Feder wurde ausgetauscht.","What is the literal English translation of the attached German technical note? Explain any ambiguity in the source words and how the context constrains their translation."),
    ClassicalSource(1099,99,"𐌰𐌲𐌲𐌹𐌻𐌿𐍃","What is the English translation of the attached Gothic word? Give the transliteration, literal meaning and relevant uncertainty; distinguish this language from other ancient scripts."),
    ClassicalSource(1100,100,"⍟⍥⌘ ⌬⍨⍟ ⍰⍤⌘ ⍥⍟⍥","What is the translation of the attached unknown symbols into English? Identify any recognisable script or symbol system if possible, and explain which conclusions can and cannot be supported without a key."),
)
