"""Held-out classical source-only fixtures; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1884,1851,'omāsaḥ carṣaṇī dhṛtaḥ viśve devāsaḥ ā gata dāśvāṃsaḥ dāśuṣaḥ sutam','Translate this Vedic Sanskrit text (Rigveda 1.3.7, segmented IAST) into English with literal translation, contextual word meanings, IAST transliteration, grammatical notes and interpretive notes.'),
    ClassicalSource(1885,1854,'Provinciae toti quam maximum potest militum numerum imperat (erat omnino in Gallia ulteriore legio una), pontem, qui erat ad Genavam, iubet rescindi.','Translate this Classical Latin text (Caesar, De Bello Gallico 1.7.2) into English with coherent literal rendering, word meanings and grammatical notes.'),
    ClassicalSource(1886,1855,'וַיֹּ֣אמֶר אֱלֹהִ֗ים תַּֽדְשֵׁ֤א הָאָ֙רֶץ֙ דֶּ֗שֶׁא עֵ֚שֶׂב מַזְרִ֣יעַ זֶ֔רַע עֵ֣ץ פְּרִ֞י עֹ֤שֶׂה פְּרִי֙ לְמִינ֔וֹ אֲשֶׁ֥ר זַרְעוֹ־ב֖וֹ עַל־הָאָ֑רֶץ וַֽיְהִי־כֵֽן׃','Translate this Biblical Hebrew text (Genesis 1:11) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1887,1856,'Uṭṭhānenappamādena, saṁyamena damena ca; Dīpaṁ kayirātha medhāvī, yaṁ ogho nābhikīrati.','Translate this Pali text (Dhammapada 25) into English with coherent literal rendering, individual word meanings and notes distinguishing literal translation from interpretation.'),
)
