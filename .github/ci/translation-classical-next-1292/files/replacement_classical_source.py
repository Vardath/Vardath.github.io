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
    ClassicalSource(1292, 76, 'וְ֠הוּא מְהַשְׁנֵ֤א עִדָּנַיָּא֙ וְזִמְנַיָּ֔א מְהַעְדֵּ֥ה מַלְכִ֖ין וּמְהָקֵ֣ים מַלְכִ֑ין יָהֵ֤ב חָכְמְתָא֙ לְחַכִּימִ֔ין וּמַנְדְּעָ֖א לְיָדְעֵ֥י בִינָֽה', 'Translate this Biblical Aramaic text (Daniel 2:21) into English, with literal translation, word meanings and notes distinguishing the script from language.'),
    ClassicalSource(1293, 77, 'aśvinā yajvarīr iṣo dravatpāṇī śubhas patī purubhujā canasyatam', 'Translate this Vedic Sanskrit text (Rigveda 1.3.1) into English, with word meanings, separate IAST transliteration and literal translation.'),
    ClassicalSource(1257,78,'וַתּוֹצֵ֨א הָאָ֜רֶץ דֶּ֠שֶׁא עֵ֣שֶׂב מַזְרִ֤יעַ זֶ֨רַע֙ לְמִינֵ֔הוּ וְעֵ֧ץ עֹֽשֶׂה פְּרִ֛י אֲשֶׁ֥ר זַרְעוֹ ב֖וֹ לְמִינֵ֑הוּ וַיַּ֥רְא אֱלֹהִ֖ים כִּי טֽוֹב','Translate this Biblical Hebrew text (Genesis 1:12) into English with literal translation, separate transliteration and word meanings.'),
)
