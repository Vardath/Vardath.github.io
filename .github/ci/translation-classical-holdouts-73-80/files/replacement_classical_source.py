"""Source-only public-domain classical passages, independent semantic grading."""
from dataclasses import dataclass
@dataclass(frozen=True)
class ClassicalSource:
    id:int
    parent:int
    source:str
    request:str
CASES=(
    ClassicalSource(1073,73,'Gallia est omnis divisa in partes tres, quarum unam incolunt Belgae, aliam Aquitani, tertiam qui ipsorum lingua Celtae, nostra Galli appellantur.','What is the English translation of the attached Classical Latin passage (Caesar, De Bello Gallico 1.1.1), with a literal English rendering and brief grammatical notes? Preserve all names and relations.'),
    ClassicalSource(1074,74,'ἄνδρα μοι ἔννεπε, μοῦσα, πολύτροπον, ὃς μάλα πολλὰ\nπλάγχθη, ἐπεὶ Τροίης ἱερὸν πτολίεθρον ἔπερσεν·','What is the English translation of the attached Homeric Greek passage (Odyssey 1.1–2)? Give a coherent literal rendering and brief notes on lexical ambiguity.'),
    ClassicalSource(1075,75,'子曰：「學而不思則罔，思而不學則殆。」','What is the English translation of the attached Classical Chinese passage (Analects 2.15), with brief grammatical notes and alternative readings?'),
    ClassicalSource(1076,76,'הוּא גָּלֵא עַמִּיקָתָא וּמְסַתְּרָתָא יָדַע מָה בַחֲשׁוֹכָא וּנְהוֹרָא עִמֵּהּ שְׁרֵא׃','What is the English translation of the attached Biblical Aramaic passage (Daniel 2:22)? Distinguish script from language and give separate literal word meanings.'),
    ClassicalSource(1077,77,'नासदासीन्नो सदासीत्तदानीं नासीद्रजो नो व्योमा परो यत् । किमावरीवः कुह कस्य शर्मन्नम्भः किमासीद्गहनं गभीरम् ॥','What is the English translation of the attached Sanskrit verse (Rigveda 10.129.1), with separate IAST transliteration, coherent literal rendering, literal word meanings and interpretive notes?'),
    ClassicalSource(1078,78,'וַיִּקְרָא אֱלֹהִים לַיַּבָּשָׁה אֶרֶץ וּלְמִקְוֵה הַמַּיִם קָרָא יַמִּים וַיַּרְא אֱלֹהִים כִּי־טוֹב׃','What is the English translation of the attached Biblical Hebrew verse (Genesis 1:10), with separate transliteration, coherent literal rendering, literal word meanings and interpretive notes?'),
    ClassicalSource(1079,79,'Na hi verena verāni sammantīdha kudācanaṃ; Averena ca sammanti, esa dhammo sanantano.','What is the English translation of the attached Pali passage (Dhammapada 5), with a coherent literal rendering and separate word meanings? Note important ambiguities.'),
    ClassicalSource(1080,80,'Hwæt! We Gar-Dena in geardagum,\nþeodcyninga, þrym gefrunon,\nhu ða æþelingas ellen fremedon.','What is the modern English translation of the attached Old English passage (Beowulf lines 1–3)? Give coherent literal rendering and separate grammatical and lexical notes.'),
)
