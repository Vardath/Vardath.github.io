"""Fresh public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    # Caesar, T. Rice Holmes edition (1914), 1.5.2, Perseus Digital Library.
    ClassicalSource(1849,73,'Ubi iam se ad eam rem paratos esse arbitrati sunt, oppida sua omnia, numero ad duodecim, vicos ad quadringentos, reliqua privata aedificia incendunt;', 'Translate this Classical Latin text (Caesar, De Bello Gallico 1.5.2) into English with coherent literal rendering, word meanings and grammatical notes.'),
    # Masoretic original text, Genesis 1:18, Sefaria Hebrew text.
    ClassicalSource(1850,78,'וְלִמְשֹׁל֙ בַּיּ֣וֹם וּבַלַּ֔יְלָה וּֽלְהַבְדִּ֔יל בֵּ֥ין הָא֖וֹר וּבֵ֣ין הַחֹ֑שֶׁךְ וַיַּ֥רְא אֱלֹהִ֖ים כִּי־טֽוֹב׃','Translate this Biblical Hebrew text (Genesis 1:18) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    # Rigveda 1.3.6, segmented Sanskrit (Wilson 1866).
    ClassicalSource(1851,16,'indra ā yāhi tūtujānaḥ upa brahmāṇi harivaḥ sute dadhiṣva naḥ canaḥ','Translate this Vedic Sanskrit sentence (Rigveda 1.3.6, segmented IAST) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    # Dhammapada 21, ancient Pali, PTS 1914 edition.
    ClassicalSource(1852,79,'Appamādo amatapadaṃ, pamādo maccuno padaṃ; Appamattā na mīyanti, ye pamattā yathā matā.','Translate this Pali text (Dhammapada 21) into English with coherent literal rendering and ward against conflating literal translation with interpretation. Give individual word meanings.'),
)
