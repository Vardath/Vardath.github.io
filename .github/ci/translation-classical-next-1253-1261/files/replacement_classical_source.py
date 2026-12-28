"""New public-domain original-language passages; no evaluator answers."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1253,16,'upa tvāgne dive dive doṣāvastar dhiyā vayam namo bharanta emasi','Translate this Vedic Sanskrit text (Rigveda 1.1.7) into English with literal translation, word meanings, IAST transliteration and interpretive notes.'),
    ClassicalSource(1254,76,'עָנֵ֤ה דָֽנִיֵּאל֙ וְאָמַ֔ר לֶהֱוֵ֨א שְׁמֵ֤הּ דִּֽי אֱלָהָא֙ מְבָרַ֔ךְ מִן עָלְמָ֖א וְעַ֣ד עָלְמָ֑א דִּ֧י חָכְמְתָ֛א וּגְבוּרְתָ֖א דִּ֥י לֵֽהּ הִֽיא','Translate this Biblical Aramaic text (Daniel 2:20) into English, with literal translation, word meanings and notes distinguishing the script from language.'),
    ClassicalSource(1255,77,'vāya ukthebhir jarante tvām acchā jaritāraḥ sutasomā aharvidaḥ','Translate this Vedic Sanskrit text (Rigveda 1.2.2) into English, with word meanings, a separate IAST transliteration, and literal translation.'),
    ClassicalSource(1256,73,'Horum omnium fortissimi sunt Belgae, propterea quod a cultu atque humanitate provinciae longissime absunt.','Translate this Classical Latin text (Caesar, De Bello Gallico 1.1) literally into English and provide word meanings and grammatical notes.'),
    ClassicalSource(1257,78,'וַתּוֹצֵ֨א הָאָ֜רֶץ דֶּ֠שֶׁא עֵ֣שֶׂב מַזְרִ֤יעַ זֶ֨רַע֙ לְמִינֵ֔הוּ וְעֵ֧ץ עֹֽשֶׂה פְּרִ֛י אֲשֶׁ֥ר זַרְעוֹ ב֖וֹ לְמִינֵ֑הוּ וַיַּ֥רְא אֱלֹהִ֖ים כִּי טֽוֹב','Translate this Biblical Hebrew text (Genesis 1:12) into English with literal translation, separate transliteration and word meanings.'),
    ClassicalSource(1258,79,'Subhānupassiṁ viharantaṁ, indriyesu asaṁvutaṁ; Bhojanamhi cāmattaññuṁ, kusītaṁ hīnavīriyaṁ; Taṁ ve pasahati māro, vāto rukkhaṁva dubbalaṁ.','Translate this Pali text (Dhammapada 7) into English with literal translation and word meanings. Distinguish simile from interpretation.'),
    ClassicalSource(1259,74,'ἀλλ’ οὐδ’ ὣς ἑτάρους ἐρρύσατο, ἱέμενός περ·\nαὐτῶν γὰρ σφετέρῃσιν ἀτασθαλίῃσιν ὄλοντο.','Translate this Ancient Greek text (Homer, Odyssey 1.6–7) literally into English and provide word meanings and grammatical notes.'),
    ClassicalSource(1260,99,'wasuþ-þan Iohannes gawasiþs taglam ulbandaus jah gairda filleina bi hup seinana jah matida þramsteins jah miliþ haiþiwisk.','Translate this Gothic text (Mark 1:6) into English with literal translation and word meanings. Distinguish Gothic from modern German.'),
    ClassicalSource(1261,80,'Ðæm eafera wæs æfter cenned,\ngeong in geardum, þone God sende\nfolce to frofre; fyrenðearfe ongeat,\nþæt hie ær drugon aldorlease\nlange hwile.','Translate this Old English text (Beowulf lines 12–16) into modern English with a coherent literal rendering and word meanings, separating interpretive alternatives.'),
)
