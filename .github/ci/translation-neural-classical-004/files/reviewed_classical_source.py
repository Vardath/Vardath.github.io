"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1895,1885,'Dux militibus imperavit ut pontem ante noctem rescinderent; una legio in castris mansit.','Translate this Classical Latin text into English with coherent literal rendering, word meanings and grammatical notes.'),
    ClassicalSource(1896,1886,'וַתּוֹצֵ֨א הָאָ֜רֶץ דֶּ֠שֶׁא עֵ֣שֶׂב מַזְרִ֤יעַ זֶ֨רַע֙ לְמִינֵ֔הוּ וְעֵ֧ץ עֹֽשֶׂה־פְּרִ֛י אֲשֶׁ֥ר זַרְעוֹ־ב֖וֹ לְמִינֵ֑הוּ וַיַּ֥רְא אֱלֹהִ֖ים כִּי־טֽוֹב׃','Translate this Biblical Hebrew text (Genesis 1:12) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1897,1887,'Pamādamanuyuñjanti, bālā dummedhino janā; Appamādañca medhāvī, dhanaṁ seṭṭhaṁva rakkhati.','Translate this Pali text (Dhammapada 26) into English with coherent literal rendering, individual word meanings and notes distinguishing literal translation from interpretation.'),
    ClassicalSource(1898,1884,'viśve devāsaḥ apturaḥ sutam ā ganta tūrṇayaḥ usrāḥ iva svasarāṇi','Translate this Vedic Sanskrit text (Rigveda 1.3.8, segmented IAST) into English with literal translation, contextual word meanings, IAST transliteration, grammatical notes and interpretive notes.'),
)
