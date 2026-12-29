"""New public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1333, 79, 'Idha nandati pecca nandati, Katapuñño ubhayattha nandati; “Puññaṁ me katan”ti nandati, Bhiyyo nandati suggatiṁ gato.', 'Translate this Pali text (Dhammapada 18) into English with literal translation and word meanings.'),
    ClassicalSource(1340, 99, 'jah stibna qam us himinam: þu is sunus meins sa liuba, in þuzei waila galeikaida.', 'Translate this Gothic text (Mark 1:11) into English with literal translation and word meanings. Distinguish Gothic from modern German.'),
    ClassicalSource(1341, 80, 'Him þâ Scyld gewât tô gescäp-hwîle\nfela-hrôr fêran on freán wære;\nhi hyne þâ ätbæron tô brimes faroðe.', 'Translate this Old English text (Beowulf lines 26–28, Harrison and Sharp edition) into modern English with coherent literal rendering and word meanings.'),
    ClassicalSource(1342, 16, 'vāyav ā yāhi darśateme somā araṃkṛtāḥ teṣām pāhi śrudhī havam', 'Translate this Vedic Sanskrit text (Rigveda 1.2.1) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    ClassicalSource(1343, 77, 'dasrā yuvākavaḥ sutā nāsatyā vṛktabarhiṣaḥ ā yātaṃ rudravartanī', 'Translate this Vedic Sanskrit text (Rigveda 1.3.3) into English, with word meanings, separate IAST transliteration and coherent literal translation.'),
    ClassicalSource(1344, 78, 'וַיַּ֣עַשׂ אֱלֹהִ֔ים אֶת שְׁנֵ֥י הַמְּאֹרֹ֖ת הַגְּדֹלִ֑ים אֶת הַמָּא֤וֹר הַגָּדֹל֙ לְמֶמְשֶׁ֣לֶת הַיּ֔וֹם וְאֶת הַמָּא֤וֹר הַקָּטֹן֙ לְמֶמְשֶׁ֣לֶת הַלַּ֔יְלָה וְאֵ֖ת הַכּוֹכָבִֽים', 'Translate this Biblical Hebrew text (Genesis 1:16) into English with separate transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1345, 76, 'בְּרַ֡ם אִיתַ֞י אֱלָ֤הּ בִּשְׁמַיָּא֙ גָּלֵ֣א רָזִ֔ין וְהוֹדַ֗ע לְמַלְכָּא֙ נְבֽוּכַדְנֶצַּ֔ר מָ֛ה דִּ֥י לֶהֱוֵ֖א בְּאַחֲרִ֣ית יוֹמַיָּ֑א חֶלְמָ֨ךְ וְחֶזְוֵ֥י רֵאשָׁ֛ךְ עַֽל מִשְׁכְּבָ֖ךְ דְּנָ֥ה הֽוּא', 'Translate this Biblical Aramaic text (Daniel 2:28) into English, with coherent literal translation, separate word meanings and notes distinguishing the script from language.'),
    ClassicalSource(1365, 74, 'τὸν δʼ οἶον νόστου κεχρημένον ἠδὲ γυναικὸς\nνύμφη πότνιʼ ἔρυκε Καλυψὼ δῖα θεάων', 'Translate this Ancient Greek text (Homer, Odyssey 1.13–14) into English with coherent literal translation, word meanings and grammatical notes.'),
)
