"""Classical source-only fixtures; evaluators are held separately."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    # Replay the previously reference-blocked source; never count twice.
    ClassicalSource(1851,16,'indra ā yāhi tūtujānaḥ upa brahmāṇi harivaḥ sute dadhiṣva naḥ canaḥ','Translate this Vedic Sanskrit sentence (Rigveda 1.3.6, segmented IAST) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    # Caesar, T. Rice Holmes 1914, 1.7.1, Perseus Digital Library.
    ClassicalSource(1854,1849,'Caesari cum id nuntiatum esset, eos per provinciam nostram iter facere conari, maturat ab urbe proficisci et quam maximis potest itineribus in Galliam ulteriorem contendit et ad Genavam pervenit.','Translate this Classical Latin text (Caesar, De Bello Gallico 1.7.1) into English with coherent literal rendering, word meanings and grammatical notes.'),
    # Masoretic original, Genesis 1:20.
    ClassicalSource(1855,1850,'וַיֹּ֣אמֶר אֱלֹהִ֔ים יִשְׁרְצ֣וּ הַמַּ֔יִם שֶׁ֖רֶץ נֶ֣פֶשׁ חַיָּ֑ה וְעוֹף֙ יְעוֹפֵ֣ף עַל־הָאָ֔רֶץ עַל־פְּנֵ֖י רְקִ֥יעַ הַשָּׁמָֽיִם׃','Translate this Biblical Hebrew text (Genesis 1:20) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    # Dhammapada 24, Bilara Mahāsaṅgīti Pali root text, exact aligned lines.
    ClassicalSource(1856,1852,'Uṭṭhānavato satīmato, Sucikammassa nisammakārino; Saññatassa dhammajīvino, Appamattassa yasobhivaḍḍhati.','Translate this Pali text (Dhammapada 24) into English with coherent literal rendering, individual word meanings and notes distinguishing literal translation from interpretation.'),
)
