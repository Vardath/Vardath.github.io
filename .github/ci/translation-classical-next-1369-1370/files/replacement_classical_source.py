"""New public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1369, 73, 'Apud Helvetios longe nobilissimus fuit et ditissimus Orgetorix.', 'Translate this Classical Latin text (Caesar, De Bello Gallico 1.2.1) into English with coherent literal rendering, word meanings and grammatical notes.'),
    ClassicalSource(1370, 78, 'וַיִּתֵּ֥ן אֹתָ֛ם אֱלֹהִ֖ים בִּרְקִ֣יעַ הַשָּׁמָ֑יִם לְהָאִ֖יר עַל הָאָֽרֶץ', 'Translate this Biblical Hebrew text (Genesis 1:17) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1376, 79, 'Bahumpi ce saṁhita bhāsamāno, Na takkaro hoti naro pamatto; Gopova gāvo gaṇayaṁ paresaṁ, Na bhāgavā sāmaññassa hoti.', 'Translate this Pali text (Dhammapada 19) into English with literal translation and word meanings.'),
    ClassicalSource(1377, 16, 'vāya ukthebhir jarante tvām acchā jaritāraḥ sutasomā aharvidaḥ', 'Translate this Vedic Sanskrit text (Rigveda 1.2.2) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    ClassicalSource(1378, 77, 'indrā yāhi citrabhāno sutā ime tvāyavaḥ aṇvībhis tanā pūtāsaḥ', 'Translate this Vedic Sanskrit text (Rigveda 1.3.4) into English with literal translation, word meanings and separate IAST transliteration.'),
    ClassicalSource(1379, 80, 'Þær ät hýðe stôd hringed-stefna,\nîsig and ûtfûs, äðelinges fär;', 'Translate this Old English text (Beowulf lines 32–33, Harrison and Sharp edition) into modern English with coherent literal rendering and word meanings.'),
    ClassicalSource(1380, 74, 'ἀλλʼ ὅτε δὴ ἔτος ἦλθε περιπλομένων ἐνιαυτῶν,\nτῷ οἱ ἐπεκλώσαντο θεοὶ οἶκόνδε νέεσθαι\nεἰς Ἰθάκην, οὐδʼ ἔνθα πεφυγμένος ἦεν ἀέθλων', 'Translate this Ancient Greek text (Homer, Odyssey 1.16–18) into English with coherent literal translation, word meanings and grammatical notes.'),
    ClassicalSource(1387, 99, 'in imma libains was, jah so libains was liuhaþ manne.', 'Translate this Gothic text (Gothic Bible, John 1:4) into English with coherent literal rendering, individual word meanings and grammar notes.'),
    ClassicalSource(1388, 76, 'עָנֵה דָנִיֵּאל וְאָמַר לֶהֱוֵא שְׁמֵהּ דִּי אֱלָהָא מְבָרַךְ מִן עָלְמָא וְעַד עָלְמָא דִּי חָכְמְתָא וּגְבוּרְתָא דִּי לֵהּ הִיא', 'Translate this Biblical Aramaic text (Daniel 2:20) into English with coherent literal rendering, word meanings and grammar. Distinguish language from writing system.'),
)
