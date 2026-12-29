"""New public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1731, 73, 'Ad eas res conficiendas biennium sibi satis esse duxerunt; in tertium annum profectionem lege confirmant.', 'Translate this Classical Latin text (Caesar, De Bello Gallico 1.3.2) into English with coherent literal rendering, word meanings and grammatical notes.'),
    ClassicalSource(1732, 78, 'וַיִּקְרָ֨א אֱלֹהִ֤ים לָאוֹר֙ י֔וֹם וְלַחֹ֖שֶׁךְ קָ֣רָא לָ֑יְלָה וַֽיְהִי עֶ֥רֶב וַֽיְהִי בֹ֖קֶר י֥וֹם אֶחָֽד', 'Translate this Biblical Hebrew text (Genesis 1:5) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1733, 79, 'Uṭṭhānenappamādena, saṁyamena damena ca; Dīpaṁ kayirātha medhāvī, yaṁ ogho nābhikīrati.', 'Translate this Pali text (Dhammapada 25) into English with literal translation and word meanings.'),
    ClassicalSource(1734, 16, 'asme vatsam pari ṣantam na vindan icchantaḥ viśve amṛtāḥ amūrāḥ', 'Translate this Vedic Sanskrit sentence (Rigveda 1.72, segmented IAST) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    ClassicalSource(1735, 77, 'jarāyu jaḥ prathamaḥ usriyaḥ vṛṣā vāta abhra jāḥ stanayan eti vṛṣṭyā', 'Translate this Vedic Sanskrit sentence (Atharvaveda Śaunaka 1.12.1ab, segmented IAST) into English with literal translation, word meanings and separate IAST transliteration.'),
    ClassicalSource(1736, 80, 'â-lêdon þâ leófne þeóden,\nbeága bryttan on bearm scipes,\n mærne be mäste.', 'Translate this Old English text (Beowulf lines 34–36, Harrison and Sharp edition) into modern English with coherent literal rendering and word meanings.'),
    ClassicalSource(1737, 74, 'ἔνθʼ ὅ γʼ ἐτέρπετο δαιτὶ παρήμενος· οἱ δὲ δὴ ἄλλοι\nΖηνὸς ἐνὶ μεγάροισιν Ὀλυμπίου ἁθρόοι ἦσαν.', 'Translate this Ancient Greek text (Homer, Odyssey 1.26–27) into English with coherent literal translation, word meanings and grammatical notes.'),
    ClassicalSource(1738, 99, 'Aftra du im Iesus rodida qaþuh: ik im liuhaþ manasedais; saei laisteiþ mik ni gaggiþ in riqiza, ak habaiþ liuhaþ libainais.', 'Translate this Gothic text (Gothic Bible, John 8:12) into English with coherent literal rendering, individual word meanings and grammar notes.'),
    ClassicalSource(1739, 76, 'ה֛וּא גָּלֵ֥א עַמִּיקָתָ֖א וּמְסַתְּרָתָ֑א יָדַע֙ מָ֣ה בַחֲשׁוֹכָ֔א וּנְהוֹרָ֖א עִמֵּ֥הּ שְׁרֵֽא', 'Translate this Biblical Aramaic text (Daniel 2:22, qere) into English with coherent literal rendering, word meanings and grammar. Distinguish language from writing system.'),
)
