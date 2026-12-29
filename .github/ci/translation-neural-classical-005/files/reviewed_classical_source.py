"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1928,1895,'Magistra pueris imperavit ut epistulas post cenam scriberent; unus tamen librum iam reddiderat.','Translate this Classical Latin text into English with a coherent literal rendering, word meanings and grammatical notes.'),
    ClassicalSource(1929,1897,'Appamādarato bhikkhu, pamāde bhayadassi vā; Abhabbo parihānāya, nibbānasseva santike.','Translate this Pali text (Dhammapada 32) into English, with separate literal translation, individual contextual word meanings and interpretive notes.'),
    ClassicalSource(1930,1896,'וַיַּ֣עַשׂ אֱלֹהִ֔ים אֶת־שְׁנֵ֥י הַמְּאֹרֹ֖ת הַגְּדֹלִ֑ים אֶת־הַמָּא֤וֹר הַגָּדֹל֙ לְמֶמְשֶׁ֣לֶת הַיּ֔וֹם וְאֶת־הַמָּא֤וֹר הַקָּטֹן֙ לְמֶמְשֶׁ֣לֶת הַלַּ֔יְלָה וְאֵ֖ת הַכּוֹכָבִֽים׃','Translate this Biblical Hebrew text (Genesis 1:16) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1931,1898,'viśve devāsaḥ asridhaḥ ehimāyāsaḥ adruhaḥ medham juṣanta vahnayaḥ','Translate this Vedic Sanskrit text (Rigveda 1.3.9, segmented IAST) into English with literal translation, contextual word meanings, IAST transliteration, grammatical notes and interpretive notes.'),
)
