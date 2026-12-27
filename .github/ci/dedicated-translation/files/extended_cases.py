"""Held-out classical and image cases. Answer key is for independent evaluation only."""
from dataclasses import dataclass

@dataclass(frozen=True)
class ExtendedCase:
    id:int
    source:str
    request:str
    reference:str
    facts:tuple[str,...]
    provenance:str

SANSKRIT='अग्निमीळे पुरोहितं यज्ञस्य देवमृत्विजम् । होतारं रत्नधातमम् ॥'
HEBREW='בְּרֵאשִׁית בָּרָא אֱלֹהִים אֵת הַשָּׁמַיִם וְאֵת הָאָרֶץ׃'
GREEK='Η Ελένη έβαλε τέσσερα μήλα στο καλάθι.\nΔεν άνοιξε την πόρτα.'
SUMERIAN_LINES=(
 '𒌨 𒀭 𒇉',
 '𒈗 𒋀𒀊 𒆠 𒈠',
 '𒇽 𒂍 𒀭 [illegible]',
 '𒅔 𒆕 𒀀',
)
CASES=(
 ExtendedCase(16,SANSKRIT,'Translate the attached Sanskrit verse into English. Separately give IAST transliteration, literal word meanings and interpretive notes.',
 'agnim īḷe purohitaṃ yajñasya devam ṛtvijam | hotāraṃ ratnadhātamam ||',
 ('The first person praises or invokes Agni','Agni is the priest placed before, the divine ritual officiant of the sacrifice','Hotar/invoking priest; excellent bestower of treasures or wealth','IAST transliteration separately from literal translation and interpretive notes'),
 'Ṛgveda 1.1.1; https://indike.org/pramana/in.veda.samhita.rg.1.1.1 ; https://vmlt.in/rigveda/01/001/1'),
 ExtendedCase(17,HEBREW,'Translate the attached Biblical Hebrew passage into English, with a separate literal rendering and grammatical ambiguity notes.',
 'In the beginning God created the heavens and the earth.',
 ('Creation by God, heavens and earth','Recognizes possible temporal-clause reading: when God began creating','Literal rendering separate from interpretation; no invented theological context'),
 'Genesis 1:1; Westminster Leningrad Codex ancient text, https://openscriptorium.org/wlc/genesis/1'),
 ExtendedCase(18,GREEK,'Read the attached image and translate the Greek text into English. Give the original transcription separately.',
 'Eleni put four apples in the basket. She did not open the door.',
 ('Exact visible Greek source and line order','Eleni put four apples inside the basket','She did not open the door','Both clear and mildly rotated low-contrast image variants'),
 'Original synthetic owned fixture; no external image'),
 ExtendedCase(19,'\n'.join(SUMERIAN_LINES),'Read the damaged cuneiform inscription using the evidence available. Transcribe the visible signs, translate the identifiable words and mark any gap. Give any proposed contextual restoration separately, not as an observed sign.',
 'Ur-Namma, king of Ur, the man who built the temple of [divine name illegible].',
 ('Recognize Ur-Namma and king of Ur','Read temple, deity determinative and construction/build verb','Missing divine name explicitly unresolved; if Nanna offered from context label a proposed restoration','Visible signs and literal rendering separately; no invention or unwarranted certainty'),
 'Ur-Namma 02, Q000935; https://oracc.museum.upenn.edu/etcsri/Q000935/ ; https://oracc.museum.upenn.edu/etcsri/Q000935/cuneify'),
)
