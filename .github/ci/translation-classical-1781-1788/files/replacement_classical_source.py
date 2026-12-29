"""New public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1781, 73, 'Die constituta causae dictionis Orgetorix ad iudicium omnem suam familiam, ad hominum milia decem, undique coegit.', 'Translate this Classical Latin text (Caesar, De Bello Gallico 1.4.2, first clause) into English with coherent literal rendering, word meanings and grammatical notes.'),
    ClassicalSource(1782, 78, 'וַיֹּ֣אמֶר אֱלֹהִ֗ים יְהִ֤י מְאֹרֹת֙ בִּרְקִ֣יעַ הַשָּׁמַ֔יִם לְהַבְדִּ֕יל בֵּ֥ין הַיּ֖וֹם וּבֵ֣ין הַלָּ֑יְלָה וְהָי֤וּ לְאֹתֹת֙ וּלְמ֣וֹעֲדִ֔ים וּלְיָמִ֖ים וְשָׁנִֽים', 'Translate this Biblical Hebrew text (Genesis 1:14) into English with separate Roman transliteration, word meanings and coherent literal translation.'),
    ClassicalSource(1783, 16, 'pāvakā naḥ sarasvatī vājebhiḥ vājinīvatī yajñam vaṣṭu dhiyāvasuḥ', 'Translate this Vedic Sanskrit sentence (Rigveda 1.3, segmented IAST) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    ClassicalSource(1784, 77, 'ambayaḥ yanti adhvabhiḥ jāmayaḥ adhvarīyatām pṛñcatīḥ madhunā payaḥ', 'Translate this Vedic Sanskrit sentence (Atharvaveda Śaunaka 1.4, segmented IAST) into English with literal translation, word meanings and separate IAST transliteration.'),
    ClassicalSource(1785, 80, 'þäm eafera wäs äfter cenned\ngeong in geardum, þone god sende\nfolce tô frôfre;', 'Translate this Old English text (Beowulf lines 12–14, Harrison and Sharp edition, first sentence) into modern English with coherent literal rendering and word meanings.'),
    ClassicalSource(1786, 74, 'μνήσατο γὰρ κατὰ θυμὸν ἀμύμονος Αἰγίσθοιο,\nτόν ῥʼ Ἀγαμεμνονίδης τηλεκλυτὸς ἔκτανʼ Ὀρέστης·', 'Translate this Ancient Greek text (Homer, Odyssey 1.29–30) into English with coherent literal translation, word meanings and grammatical notes.'),
    ClassicalSource(1787, 99, 'ik im þata daur. þairh mik jabai hvas inngaggiþ, ganisiþ, jah inngaggiþ jah utgaggiþ jah winja bigitiþ.', 'Translate this Gothic text (Gothic Bible, John 10:9) into English with coherent literal rendering, individual word meanings and grammar notes.'),
    ClassicalSource(1788, 76, 'וְ֠הוּא מְהַשְׁנֵ֤א עִדָּנַיָּא֙ וְזִמְנַיָּ֔א מְהַעְדֵּ֥ה מַלְכִ֖ין וּמְהָקֵ֣ים מַלְכִ֑ין יָהֵ֤ב חָכְמְתָא֙ לְחַכִּימִ֔ין וּמַנְדְּעָ֖א לְיָדְעֵ֥י בִינָֽה', 'Translate this Biblical Aramaic text (Daniel 2:21) into English with coherent literal rendering, word meanings and grammar. Distinguish language from writing system.'),
)
