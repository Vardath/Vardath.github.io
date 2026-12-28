"""Source-only public-domain classical passages, independent semantic grading."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1165,16,'yad aṅga dāśuṣe tvam agne bhadraṃ kariṣyasi tavet tat satyam aṅgiraḥ','Translate the attached Vedic Sanskrit (Rigveda 1.1.6) into English, with IAST transliteration, coherent literal rendering, word meanings and interpretive notes.'),
    ClassicalSource(1174,77,'vāyav ā yāhi darśateme somā araṃkṛtāḥ teṣām pāhi śrudhī havam','Translate the attached Vedic Sanskrit verse (Rigveda 1.2.1) into English with separate IAST transliteration, coherent literal rendering and word meanings.'),
    ClassicalSource(1168,76,'לָ֣ךְ אֱלָ֣הּ אֲבָהָתִ֗י מְהוֹדֵ֤א וּמְשַׁבַּח֙ אֲנָ֔ה דִּ֧י חָכְמְתָ֛א וּגְבוּרְתָ֖א יְהַ֣בְתְּ לִ֑י וּכְעַ֤ן הֽוֹדַעְתַּ֨נִי֙ דִּֽי בְעֵ֣ינָא מִנָּ֔ךְ דִּֽי מִלַּ֥ת מַלְכָּ֖א הוֹדַעְתֶּֽנָא','Translate the attached Biblical Aramaic passage (Daniel 2:23) into English. Distinguish script from language and give separate literal word meanings.'),
    ClassicalSource(1175,78,'וַיֹּ֣אמֶר אֱלֹהִ֗ים תַּֽדְשֵׁ֤א הָאָ֨רֶץ֙ דֶּ֔שֶׁא עֵ֚שֶׂב מַזְרִ֣יעַ זֶ֔רַע עֵ֣ץ פְּרִ֞י עֹ֤שֶׂה פְּרִי֙ לְמִינ֔וֹ אֲשֶׁ֥ר זַרְעוֹ ב֖וֹ עַל הָאָ֑רֶץ וַֽיְהִי כֵֽן','Translate the attached Biblical Hebrew verse (Genesis 1:11) into English with separate transliteration, coherent literal rendering, word meanings and interpretive notes.'),
    ClassicalSource(1176,79,'Pare ca na vijānanti, mayamettha yamāmase; Ye ca tattha vijānanti, tato sammanti medhagā.','Translate the attached Pali passage (Dhammapada 6) into English with coherent literal rendering and separate word meanings. Note important ambiguities.'),
    # Public-domain original texts: Perseus Holmes 1914, Murray 1919,
    # Beowulf original, Wulfila Mark 1:4 (Codex Argenteus).
    ClassicalSource(1166,73,'Hi omnes lingua, institutis, legibus inter se differunt. Gallos ab Aquitanis Garumna flumen, a Belgis Matrona et Sequana dividit.','Translate the attached Classical Latin passage (Caesar, De Bello Gallico 1.1.2) into English with literal rendering and grammatical notes. Preserve all names and relations.'),
    ClassicalSource(1167,74,'πολλῶν δʼ ἀνθρώπων ἴδεν ἄστεα καὶ νόον ἔγνω,\nπολλὰ δʼ ὅ γʼ ἐν πόντῳ πάθεν ἄλγεα ὃν κατὰ θυμόν,\nἀρνύμενος ἥν τε ψυχὴν καὶ νόστον ἑταίρων.','Translate the attached Homeric Greek passage (Odyssey 1.3–5) into English, with coherent literal rendering and lexical ambiguity notes.'),
    ClassicalSource(1177,80,'weox under wolcnum, weorðmyndum þah,\noðþæt him æghwylc þara ymbsittendra\nofer hronrade hyran scolde,\ngomban gyldan. þæt wæs god cyning.','Translate the attached Old English (Beowulf lines 8–11) into modern English, with separate literal rendering and grammatical and lexical notes.'),
    ClassicalSource(1170,99,'was Iohannes daupjands in auþidai jah merjands daupein idreigos du aflageinai frawaurhte.','Translate the attached Gothic passage (Mark 1:4) into English. Give literal translation and separate word meanings, distinguish Gothic from modern German, and identify uncertainties.'),
)
