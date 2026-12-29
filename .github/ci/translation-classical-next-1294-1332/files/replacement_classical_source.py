"""New public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1294, 73, 'Belgae ab extremis Galliae finibus oriuntur, pertinent ad inferiorem partem fluminis Rheni, spectant in septentrionem et orientem solem.', 'Translate this Classical Latin text (Caesar, De Bello Gallico 1.1.6) literally into English and provide word meanings and grammatical notes.'),
    ClassicalSource(1295, 79, 'Asubhānupassiṁ viharantaṁ, Indriyesu susaṁvutaṁ; Bhojanamhi ca mattaññuṁ, Saddhaṁ āraddhavīriyaṁ; Taṁ ve nappasahati māro, Vāto selaṁva pabbataṁ.', 'Translate this Pali text (Dhammapada 8) into English with literal translation and word meanings.'),
    ClassicalSource(1296, 74, 'ἔνθʼ ἄλλοι μὲν πάντες, ὅσοι φύγον αἰπὺν ὄλεθρον,\nοἴκοι ἔσαν, πόλεμόν τε πεφευγότες ἠδὲ θάλασσαν·', 'Translate this Ancient Greek text (Homer, Odyssey 1.11–12) literally into English and provide word meanings and grammatical notes.'),
    ClassicalSource(1297, 99, 'jah warþ in jainaim dagam, qam Iesus fram Nazaraiþ Galeilaias jah daupiþs was fram Iohanne in Iaurdane.', 'Translate this Gothic text (Mark 1:9) into English with literal translation and word meanings. Distinguish Gothic from modern German.'),
    ClassicalSource(1298, 80, 'Him þäs lîf-freá,\nwuldres wealdend, worold-âre forgeaf;\nBeówulf wäs breme (blæd wîde sprang),\nScyldes eafera Scede-landum in.', 'Translate this Old English text (Beowulf lines 16–19, Harrison and Sharp edition) into modern English with a coherent literal rendering and word meanings.'),
    ClassicalSource(1299, 78, 'וַיֹּ֣אמֶר אֱלֹהִ֗ים יְהִ֤י מְאֹרֹת֙ בִּרְקִ֣יעַ הַשָּׁמַ֔יִם לְהַבְדִּ֕יל בֵּ֥ין הַיּ֖וֹם וּבֵ֣ין הַלָּ֑יְלָה וְהָי֤וּ לְאֹתֹת֙ וּלְמ֣וֹעֲדִ֔ים וּלְיָמִ֖ים וְשָׁנִֽים', 'Translate this Biblical Hebrew text (Genesis 1:14) into English with separate transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1330, 16, "sa naḥ piteva sūnave 'gne sūpāyano bhava sacasvā naḥ svastaye", 'Translate this Vedic Sanskrit text (Rigveda 1.1.9) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    ClassicalSource(1331, 77, 'aśvinā purudaṃsasā narā śavīrayā dhiyā dhiṣṇyā vanataṃ giraḥ', 'Translate this Vedic Sanskrit text (Rigveda 1.3.2) into English, with word meanings, separate IAST transliteration and coherent literal translation.'),
    ClassicalSource(1332, 76, 'עָנֵ֧ה דָנִיֵּ֛אל קֳדָ֥ם מַלְכָּ֖א וְאָמַ֑ר רָזָה֙ דִּֽי מַלְכָּ֣א שָׁאֵ֔ל לָ֧א חַכִּימִ֣ין אָֽשְׁפִ֗ין חַרְטֻמִּין֙ גָּזְרִ֔ין יָכְלִ֖ין לְהַֽחֲוָיָ֥ה לְמַלְכָּֽא', 'Translate this Biblical Aramaic text (Daniel 2:27) into English, with coherent literal translation, separate word meanings and notes distinguishing the script from language.'),
)
