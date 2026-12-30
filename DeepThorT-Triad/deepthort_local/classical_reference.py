"""Pinned, source-bound reference aid for classical translation.

Downloads only public reference data from fixed immutable URLs; no text,
attachment, or query is sent to a provider. The corpus is matched locally.
The annotation is supporting evidence, not an authoritative translation.
"""
from __future__ import annotations
import csv,hashlib,itertools,json,os,re,unicodedata,urllib.request,zipfile
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
from .script_transliteration import devanagari_iast
from .source_security import linked

ROOT=Path(__file__).resolve().parents[1]/'models'/'classical-reference'
PACKS={
 'rigveda-griffith.txt':('https://raw.githubusercontent.com/SanonRa/rigveda-text/1f39c0e3c6930728e45dfa2271e74c8185696b9b/rigveda.txt',1706147,'7f26c8fcb10caf9dce6ebdf4f0cf05678724450a11b975ace47c4656e2b17067'),
 'rigveda.csv':('https://raw.githubusercontent.com/sanskrit-texts/rigveda/a295f6c0e719affe5dcd714b8a490c4b99b4d020/morpho-lexical/rigveda.csv',28910923,'cee551fb32abc19da80b3232c603a51654ab48fafbdc893c5ac3afb1398f434c'),
 'morphhb.zip':('https://codeload.github.com/openscriptures/morphhb/zip/db6c5c9b46b8f39346f10915ddb1a70dcd429901',20856245,'607f76d5def08654c2ef59ac1d318794cec7fcf6c9f3c6c445adfc9d35467c8a'),
 'asv.json':('https://raw.githubusercontent.com/scrollmapper/bible_databases/59b18c5af5845728c275d5b7178ad0d024172b1f/formats/json/ASV.json',8401279,'602445e22c280a682ac4c489117ead179271f5ee50a78ee4531b249c71e7ce99'),
 'HebrewStrong.xml':('https://raw.githubusercontent.com/openscriptures/HebrewLexicon/a961acd2be93a96696a3d328b2b01b4ab36d0039/HebrewStrong.xml',2749042,'a628f4f89f8bdaf2483fd3faf1abc8653cc6717758dfc9f24beb7571d9bdd0c4'),
}
# Complete Dhammapada verse collection, exact immutable source and English alignment.
PALI_PACKS={'dhp1-20-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp1-20_root-pli-ms.json', 4616, 'a7147ce1275b5de1b877956586b55de71e0764112919941a4a6215c9d8aa2cea'), 'dhp1-20-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp1-20_translation-en-sujato.json', 4943, '0f4104ecc71702f56dd8a84ee3b3adbdfe3c544e10bbcf7a1d22c9b0c0975ac3'), 'dhp100-115-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp100-115_root-pli-ms.json', 3872, '3758c891e228c698b6d18cb29df5dd67fb5aef61e7601befee6fd4fd032fe5ed'), 'dhp100-115-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp100-115_translation-en-sujato.json', 3637, 'b9c52d3a794187900007211c6006caf6cae68456791cea7c2246b90fc6676a8a'), 'dhp116-128-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp116-128_root-pli-ms.json', 3268, '3fe7f712292d9663310c8b4ac5912401c3c7a6d183d9acbd6702d0c1ba82746c'), 'dhp116-128-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp116-128_translation-en-sujato.json', 3157, '78b70cd2217cc0008f5f4aca04f921214ba8c1e44aa445f013047134a266857c'), 'dhp129-145-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp129-145_root-pli-ms.json', 3899, '8990c7bbf6b78287e8d68f7dc3df5bbdb23f661679bc3800b59b64cfbf0c883d'), 'dhp129-145-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp129-145_translation-en-sujato.json', 3722, '0a9af9c21322aee07d46cdc296a75b3b0f4a7585062737d4550631966854d166'), 'dhp146-156-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp146-156_root-pli-ms.json', 2635, 'a8f7c411772a9806bccf8935d47ca1479d23e2681c66c3322c14168b15066570'), 'dhp146-156-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp146-156_translation-en-sujato.json', 2511, 'f6e80908d7371ef4d6351c78b6454fe40498641259e7434e0765647e422aeb0d'), 'dhp157-166-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp157-166_root-pli-ms.json', 2535, 'c8dd7bc1c2d4710cb820694950575c9f7bcffbe19833de9e0270e65fed21dbe9'), 'dhp157-166-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp157-166_translation-en-sujato.json', 2531, 'd52783478ba6dfca20319b46c8a8b326e94a6579c73ccde2be2ae106b1745821'), 'dhp167-178-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp167-178_root-pli-ms.json', 2773, '4520313e18ee77239531a09e0f3d4278cbaafa37ac2cf4afde44583ba03d8883'), 'dhp167-178-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp167-178_translation-en-sujato.json', 2663, '7024141c6fe1d2426eea0c0431fd39f5d347fcf88f44407db1cba2f67145553c'), 'dhp179-196-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp179-196_root-pli-ms.json', 3942, 'bd4b478b1b65d97165b24532ab64223ce2de3824dbbf1cddc65935757b645cc0'), 'dhp179-196-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp179-196_translation-en-sujato.json', 4194, '249d0fb2dd3dc278339adfd252f65be40b7b3b721419fd368a42fca7205087b9'), 'dhp197-208-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp197-208_root-pli-ms.json', 2691, '669db9779c8435e115fbd4b2bb349428dac7d990ce4c8e8e1cc9d5ca1e3ca35c'), 'dhp197-208-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp197-208_translation-en-sujato.json', 2729, '70d5735a6cf64d690e8ad3f5017a42fbac574370f2548c34167194d097abb230'), 'dhp209-220-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp209-220_root-pli-ms.json', 2625, '54ef8f0f569167631cf1d78f8332792f9bc408d8f655bd0fb7c945046f450bf6'), 'dhp209-220-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp209-220_translation-en-sujato.json', 2754, '1960779aa7616dc81e6f79075173450a53988de255986936b41230719cf55e3a'), 'dhp21-32-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp21-32_root-pli-ms.json', 2684, '371ac8e7d2b948a76d7a78cf7397ebee7d22af4d04fb4885c27ac4efb8119f1a'), 'dhp21-32-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp21-32_translation-en-sujato.json', 2757, 'f096c59006e49b44d89f31f1832ef972e208dbf9df1fb29cfc1a790062aa0e7d'), 'dhp221-234-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp221-234_root-pli-ms.json', 3080, '374807ca82b92ef9a1eb4f4641580c4fb6c8de10de9e8ae0744014ece1e4cc01'), 'dhp221-234-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp221-234_translation-en-sujato.json', 3117, '27d3d62b326b8939447d05f79b3ddd2d8a3732a32e1c4a3238f649589402014c'), 'dhp235-255-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp235-255_root-pli-ms.json', 4614, 'c01788ebf7926c90be65cfa15aed02667d98b44e92946fe09398d01fa7f3476c'), 'dhp235-255-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp235-255_translation-en-sujato.json', 4695, 'bc407e870de2cf008308fc12424f034222332735c6c2bb8a3fa8bbc17ae0284f'), 'dhp256-272-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp256-272_root-pli-ms.json', 3655, 'abdfd6d2be8a14fde434ed3172a3883eb15222d34c01bed02387fee216f016e2'), 'dhp256-272-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp256-272_translation-en-sujato.json', 3856, 'ef8a25889adf8115cd5d50a9cb0d1285bc8dfd71d54911685d262fcd65811a52'), 'dhp273-289-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp273-289_root-pli-ms.json', 3872, 'e70fc70e9e239aefb4bd90b9c2032c5a2914f3471e939fb75d3d630d30355a0b'), 'dhp273-289-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp273-289_translation-en-sujato.json', 3999, 'c142644fd1b1ca994e7b0579a050af30ad71fd72d28a264bc3dcff546da3aac3'), 'dhp290-305-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp290-305_root-pli-ms.json', 3572, '34bc8e2d7565e2c25da3ad88847ef367c479d49b0bb2368337355330bec9fbdc'), 'dhp290-305-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp290-305_translation-en-sujato.json', 3583, 'b50dc5cc2fc6f0b3c24ff8509ddd2f325e17498f5e3bcde62b2ad41f2e596828'), 'dhp306-319-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp306-319_root-pli-ms.json', 3244, '2b0e1e63b5f020835fcbfdb094e4b2f071e32b725a676c832da980a7b1292eee'), 'dhp306-319-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp306-319_translation-en-sujato.json', 3175, '8cf2825c829d933a4083ca426fdcc9bfd8b2e4d0c1f55d9558f0fa1ac9ce5fe4'), 'dhp320-333-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp320-333_root-pli-ms.json', 3211, 'fef02ac6b3b86e504d4fc720485638f5d3a9b5e72c706116efad107715b7c9b7'), 'dhp320-333-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp320-333_translation-en-sujato.json', 3314, 'cbda4277a55820b037ed758d86e9040aec6826fe8cfef35094e90fd7aadf44bd'), 'dhp33-43-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp33-43_root-pli-ms.json', 2470, 'ebfb761edc23a0b6b0da9830e940d588f0391f944eb1ed4d58f3ee18ec5a48e4'), 'dhp33-43-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp33-43_translation-en-sujato.json', 2359, '31a489eefb5efeee94e4f80a61393a586e312e6bc20657c1f1d5f58c6afee3e6'), 'dhp334-359-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp334-359_root-pli-ms.json', 5758, '86f1d979fd7fed3a1b42fdde8b96b64edf9a6397d07a6ded01f8692f851a940b'), 'dhp334-359-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp334-359_translation-en-sujato.json', 6291, '752dd239e5f047adbc9ddb684f5234fc93694130210a7831eb9e0b192566f14b'), 'dhp360-382-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp360-382_root-pli-ms.json', 5028, '3a65f5a59610e3d225a201228a00420c2c04c0e55586b734f08b339b1315bf69'), 'dhp360-382-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp360-382_translation-en-sujato.json', 5331, '45de02e10876988df63e468e47ec211ddea44fc8d315fa607bb35ddc564879f9'), 'dhp383-423-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp383-423_root-pli-ms.json', 12869, 'df2220b447e24e565523a6800470922229e0d495a5153fd24ca0f9dc4556c23e'), 'dhp383-423-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp383-423_translation-en-sujato.json', 10898, '763b866edbd9f5b6587b1eb916674c4f556bff5d44a3b429681a3e09dbe6a10f'), 'dhp44-59-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp44-59_root-pli-ms.json', 3563, 'e9d21d24286230ab68b9c66e12a046ab4d20ab489ecafe86a510959b34c45de7'), 'dhp44-59-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp44-59_translation-en-sujato.json', 3506, '1be53faceb24db2f3c2c24f5a557df40fde1cfe12f101686a329403ea109ebac'), 'dhp60-75-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp60-75_root-pli-ms.json', 3744, 'd223aa95d15c076b57efe9d20e391b2a12098bd2051774c791cffa3a198606ef'), 'dhp60-75-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp60-75_translation-en-sujato.json', 3843, '61c8b0d8afbbc8a69c365b299b4340ccb8361f8ee10a2f0808b3079781ceb36b'), 'dhp76-89-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp76-89_root-pli-ms.json', 3268, 'b242e5eefbc3e8d34e40e35ee2d5b759f1f66378aa4f592d7d14cf4dd081556b'), 'dhp76-89-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp76-89_translation-en-sujato.json', 3264, 'f62251cf03af5cf3b355546f0a47a7f9faa6549bfc4ca34bb866979dd33a44ae'), 'dhp90-99-pli.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/root/pli/ms/sutta/kn/dhp/dhp90-99_root-pli-ms.json', 2462, '4c14683ece1e58442e54e55528b01192658a63cd079449b715f1e9a388043592'), 'dhp90-99-en.json': ('https://raw.githubusercontent.com/suttacentral/bilara-data/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0/translation/en/sujato/sutta/kn/dhp/dhp90-99_translation-en-sujato.json', 2458, '66e453e1140b9a60d0efb040205878522503a5a031ea33d35e34d8a8b0180506')}
PACKS.update(PALI_PACKS)
PALI_CREDIT='Dhammapada Pali root text (Mahāsaṅgīti edition) and Bhikkhu Sujato English translation, SuttaCentral Bilara, CC0, https://github.com/suttacentral/bilara-data/tree/8851e5e80806bf9983f0da10ddb0a9cb2032d8a0'
SANSKRIT_CREDIT='Hellwig, Hettrich, Modi and Pinkal, Multi-layer Annotation of the Ṛgveda (LREC 2018), CC BY 4.0; https://github.com/sanskrit-texts/rigveda'
GRIFFITH_CREDIT='Ralph T. H. Griffith, The Hymns of the Rigveda, second edition (1896), public-domain translation; Wikisource digital transcription CC BY-SA 3.0, corpus curation Arishinapally Saketh Rayudu (MIT), https://github.com/SanonRa/rigveda-text/tree/1f39c0e3c6930728e45dfa2271e74c8185696b9b'
ASV_CREDIT='American Standard Version (1901), public-domain English edition; digitized by scrollmapper/bible_databases, https://github.com/scrollmapper/bible_databases/tree/59b18c5af5845728c275d5b7178ad0d024172b1f'
HEBREW_CREDIT='Open Scriptures Hebrew Bible, Westminster Leningrad Codex; lemma/morphology CC BY 4.0; https://github.com/openscriptures/morphhb. Strong’s public-domain definitions, Open Scriptures transcription CC BY 4.0; https://github.com/openscriptures/HebrewLexicon'
# Source-only grammatical annotation, not a translation corpus. See the
# exact release data and its CC BY-SA 4.0 attribution in VEDIC_CREDIT.
VEDIC_REV='3ce6c31c379d4fc65a4f5073d126b1b24b45dadf'
VEDIC_CREDIT=('Hellwig, Scarlata, Ackermann, Widmer, et al., UD Sanskrit-Vedic, '
              'CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/), '
              'source annotation fields selected and role labels expanded; '
              'https://github.com/UniversalDependencies/UD_Sanskrit-Vedic/tree/'+VEDIC_REV)
VEDIC_PACKS={
    'sa_vedic-ud-dev.conllu':(3484944,'f103e93cea236173afe93652c1ed251bc1dd2716c230ab95eab31a8090527871'),
    'sa_vedic-ud-test.conllu':(3035277,'242546c3d6709c7c30d9c443039eb1483bc6d8f45b4873f821b60c19756cce43'),
    'sa_vedic-ud-train.conllu':(23873734,'05829c606047956b25aa6ebbd1fd2b11255ed04840fb90c3661f102b556c791d'),
}
PACKS.update({name:('https://raw.githubusercontent.com/UniversalDependencies/UD_Sanskrit-Vedic/'+VEDIC_REV+'/'+name,size,digest)
              for name,(size,digest) in VEDIC_PACKS.items()})

def vedic_requested(question):
    return bool(re.search(r'\b(?:Vedic Sanskrit|Rigveda|Ṛgveda|Atharvaveda|Yajurveda|Samaveda|Brāhmaṇa|Brahmana|Upanishad)\b',question,re.I))

def requested(question):
    if re.search(r'\b(?:what (?:would|will) happen if|what if|if I were to|could I|can I)\b',question,re.I):return None
    if not re.search(r'\b(?:translat(?:e|ion|ing)|literal rendering|word meanings|glosses)\b',question,re.I):return None
    if re.search(r'\bSanskrit\b',question,re.I) or vedic_requested(question):return 'sanskrit'
    if re.search(r'\b(?:Pali|Pāli|Dhammapada)\b',question,re.I):return 'pali'
    if re.search(r'\b(?:Biblical Aramaic|Aramaic)\b',question,re.I):return 'aramaic'
    if re.search(r'\b(?:Biblical Hebrew|ancient Hebrew|Masoretic|Hebrew Bible)\b',question,re.I):return 'hebrew'
    return None

def validated(path,name):
    if not path.is_file() or linked(path) or path.stat().st_size!=PACKS[name][1]:return False
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()==PACKS[name][2]

def pali_locator(question):
    # A cited verse is a retrieval hint, never a substitute for exact source matching.
    matches={int(n) for n in re.findall(r'\bDhammapada\s+(?:verse\s+)?([0-9]{1,3})\b',question,re.I)}
    return next(iter(matches)) if len(matches)==1 and all(1<=n<=423 for n in matches) else None

def pali_packs(question):
    verse=pali_locator(question)
    if verse is None:return tuple(PALI_PACKS)
    selected=[]
    for name in PALI_PACKS:
        m=re.fullmatch(r'dhp([0-9]+)-([0-9]+)-(?:pli|en)\.json',name)
        if m and int(m[1])<=verse<=int(m[2]):selected.append(name)
    return tuple(selected)

def _source_path(root,name):
    root=Path(root)
    local=root/name
    if local.exists() or local.is_symlink() or root!=ROOT:return local
    from .translation_reference_db import ROOT as offline_root
    mapping={"morphhb.zip":("oshb-context","morphhb.zip"),"HebrewStrong.xml":("oshb-lexicon","HebrewStrong.xml"),
             "rigveda.csv":("hellwig-rigveda","morpho-lexical/rigveda.csv"),
             "rigveda-griffith.txt":("griffith-1896","rigveda.txt"),"asv.json":("asv-1901","formats/json/ASV.json")}
    if name in mapping:
        layer,rel=mapping[name];candidate=offline_root/"classical-lexica"/layer/rel
        if not any(linked(x) for x in candidate.parents if x==offline_root or offline_root in x.parents) and validated(candidate,name):return candidate
    return local

def prepare(question,root=ROOT):
    """Explicit classical-translation requests may fetch public reference files."""
    kind=requested(question)
    if kind is None:return None
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    if linked(root) or linked(root.parent):raise ValueError('Linked reference cache refused')
    if kind=="pali" and root==ROOT:
        from .translation_reference_db import ROOT as offline_root
        from .translation_reference_historical import PALI,MULLER,pali_ready
        if not pali_ready(offline_root):
            from .translation_reference_classical import acquire,build
            for name in (PALI,MULLER):
                acquire(name,offline_root);build(name,offline_root)
        return root
    names=('rigveda.csv','rigveda-griffith.txt') if kind=='sanskrit' else pali_packs(question) if kind=='pali' else ('morphhb.zip','HebrewStrong.xml','asv.json')
    if kind=='sanskrit' and vedic_requested(question):names+=tuple(VEDIC_PACKS)
    for name in names:
        p=_source_path(root,name)
        if validated(p,name):continue
        optional=name in VEDIC_PACKS
        if p.exists() or p.is_symlink():
            if optional:continue  # Fail closed for dependency evidence; retain other independent sources.
            raise ValueError('Existing classical reference failed integrity check')
        url,size,expected=PACKS[name]
        tmp=None
        try:
            with NamedTemporaryFile(dir=root,prefix='reference-',suffix='.part',delete=False) as out:
                tmp=Path(out.name);h=hashlib.sha256();count=0
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Cobble classical reference library'}),timeout=35) as r:
                    for block in iter(lambda:r.read(1024*1024),b''):
                        count+=len(block)
                        if count>size:raise ValueError('Classical reference download exceeds exact release size')
                        h.update(block);out.write(block)
                if count!=size or h.hexdigest()!=expected:raise ValueError('Classical reference release digest mismatch')
            if p.exists():
                if not validated(p,name):raise ValueError('Unexpected classical reference cache collision')
            else:os.replace(tmp,p)
        except (ValueError,OSError):
            if not optional:raise
        finally:
            if tmp and tmp.exists():tmp.unlink()
    return root

def _skey(text):
    return ''.join(c for c in unicodedata.normalize('NFC',text).casefold().replace('ṁ','ṃ') if c.isalpha() or unicodedata.category(c)=='Mn')

def vedic_dependencies(source,paths):
    """Match a complete attested UD sentence, never a guessed fragment."""
    try:reading=devanagari_iast(source)
    except ValueError:reading=source
    target=_skey(reading)
    if not target:return None
    matches=[]
    for path in paths:
        block=[]
        def inspect(lines):
            meta={line[2:].split('=',1)[0].strip():line.split('=',1)[1].strip()
                  for line in lines if line.startswith('# ') and '=' in line}
            if _skey(meta.get('text',''))!=target:return None
            rows=[]
            for line in lines:
                if line.startswith('#'):continue
                cols=line.split('\t')
                if len(cols)!=10:return None
                if not cols[0].isdigit():continue  # multiword surface or empty node
                if not cols[6].isdigit():return None
                rows.append(cols)
            ids={row[0]:row[1] for row in rows}
            if len(ids)!=len(rows) or not rows or any(row[6]!='0' and row[6] not in ids for row in rows):return None
            if any(not meta.get(k) for k in ('sent_id','citation_text','citation_chapter')):return None
            rel={'nsubj':'subject','csubj':'clausal subject','obj':'direct object',
                 'iobj':'indirect object','vocative':'direct address','root':'main predicate',
                 'amod':'adjectival modifier','nmod':'nominal modifier','det':'determiner'}
            terms=[]
            for row in rows:
                role=row[7]; expanded=rel.get(role.split(':')[0],role)
                terms.append([row[1],row[2],row[3],row[5],role+' ('+expanded+')',
                              ids.get(row[6],'ROOT')])
            return {'edition':meta['citation_text']+' '+meta['citation_chapter']+' (UD sentence '+meta['sent_id']+')',
                    'credit':VEDIC_CREDIT,'source_key':'exact complete annotated sentence',
                    'orthographic_IAST':reading,
                    'columns':'form, lemma, part of speech, morphology, syntactic role, governing form',
                    'grammar':'Source morphology and dependency annotation, not word meanings or a finished translation. Preserve subject/object/address distinctions; dictionary alternatives remain context-dependent.',
                    'terms':terms}
        with Path(path).open(encoding='utf8') as f:
            for line in f:
                if line.strip():
                    block.append(line.rstrip('\r\n'))
                    if len(block)>512:raise ValueError('Unexpected oversized Vedic annotation record')
                else:
                    if result:=inspect(block):
                        matches.append(result)
                        if len(matches)>1:return None
                    block=[]
        if block and (result:=inspect(block)):
            matches.append(result)
            if len(matches)>1:return None
    return matches[0] if len(matches)==1 else None

def _hkey(text):
    # Consonants are used for retrieval only; original vocalization and source
    # forms are always retained separately as evidence.
    return ''.join(c for c in unicodedata.normalize('NFD',text) if '\u05d0'<=c<='\u05ea')

def griffith_stanza(path,locator,expected_numbers):
    # A historical translation is a separate interpretive witness. Skip
    # hymns where its numbered verse sequence differs from the source edition.
    try: book,hymn,verse=map(int,locator.split('.'))
    except (ValueError,AttributeError):return None
    active_book=active_hymn=None; rows={}
    with Path(path).open(encoding='utf8') as f:
        for line in f:
            stripped=line.strip()
            if m:=re.fullmatch(r'MANDALA (\d+)',stripped):
                if rows:break
                active_book=int(m[1]);active_hymn=None
            elif m:=re.fullmatch(r'HYMN (\d+)',stripped):
                if rows:break
                active_hymn=int(m[1])
            elif active_book==book and active_hymn==hymn:
                if m:=re.fullmatch(r'(\d+)\. (.{1,1500})',stripped):
                    n=int(m[1])
                    if n in rows:return None
                    rows[n]=m[2]
    if set(rows)!=expected_numbers or verse not in rows:return None
    return {'edition':f'Griffith 1896, {locator}','credit':GRIFFITH_CREDIT,
            'quoted_published_translation':rows[verse],'reference_only':True,
            'numbering_check':'The hymn verse-number set matches the source corpus; compare exact Sanskrit before adopting any reading.'}

def sanskrit(source,path,griffith=None):
    try:reading=devanagari_iast(source)
    except ValueError:reading=source
    target=_skey(reading)
    if not target:return None
    matches=[]; hymn_numbers={}
    with Path(path).open(encoding='utf8',newline='') as f:
        rows=csv.DictReader(f,delimiter='#')
        for key,group in itertools.groupby(rows,key=lambda r:(r['book'],r['chapter'],r['strophe'])):
            data=list(group)
            try:hymn_numbers.setdefault(key[:2],set()).add(int(key[2]))
            except ValueError:pass
            words=[r['word'] for r in data if r['substring_position']=='1']
            segmented=[r['surface_form'] for r in data]
            # Padapatha-style segmented input may spell the same complete
            # stanza with sandhi removed. Match the attested segmentation,
            # not an approximate or partial sequence. Allow only the
            # explicitly recorded final s/visarga transcription variant.
            source_forms=[_skey(w) for w in reading.split() if _skey(w)]
            reference_forms=[_skey(w) for w in segmented]
            def same_form(a,b):
                return a==b or (len(a)==len(b) and len(a)>1 and
                    a[:-1]==b[:-1] and {a[-1],b[-1]}=={'s','ḥ'})
            continuous=_skey(' '.join(words))==target
            segmented_match=(len(source_forms)==len(reference_forms) and
                all(same_form(a,b) for a,b in zip(source_forms,reference_forms)))
            if not continuous and not segmented_match:continue
            source_key=('exact stanza' if continuous else
                'complete attested segmented stanza; final s/visarga transcription variants only')
            terms=[]
            for r in data:
                senses=[s.split('~')[0] for s in r.get('synsets','').split('+') if '~' in s]
                case={'1':'nominative','2':'vocative','3':'accusative','4':'instrumental','5':'dative','6':'ablative','7':'genitive','8':'locative'}.get(r['case'],r['case'])
                number={'1':'singular','2':'dual','3':'plural'}.get(r['number'],r['number'])
                person={'1':'first person','2':'second person','3':'third person'}.get(r['person'],r['person'])
                # Some corpus pronouns are tagged ADJ and the dictionary
                # supplies headword senses rather than inflected meanings.
                # Keep both evidence types but expand unambiguous pronoun
                # person/number/case, so a plural form isn't glossed as I.
                lemma=r['lemma']
                pronoun={
                    ('mad','1'):('I','me','my'),
                    ('mad','2'):('we two','us two','our (dual)'),
                    ('mad','3'):('we','us','our'),
                    ('tvad','1'):('you (singular)','you (singular)','your (singular)'),
                    ('tvad','2'):('you two','you two','your (dual)'),
                    ('tvad','3'):('you (plural)','you (plural)','your (plural)'),
                }.get((lemma,r['number']))
                if pronoun and r['case'] in ('1','3','5','7'):
                    ix={'1':0,'3':1,'5':1,'7':2}[r['case']]
                    gloss=pronoun[ix]
                    if r['case']=='5':gloss='to/for '+gloss
                    senses=['inflected pronoun: '+gloss]
                    person='first person' if lemma=='mad' else 'second person'
                    rpos='PRONOUN'
                else:rpos=r['coarse_pos']
                grammar=' '.join(v for v in (rpos,case,number,person,r['tense_mode']) if v and v!='_')
                row=[r['surface_form'],r['lemma'],grammar,r['gender'],' / '.join(senses[:3])]
                terms.append(row)
            matches.append({'edition':'Ṛgveda '+'.'.join(key),'credit':SANSKRIT_CREDIT,'source_key':source_key,'orthographic_IAST':reading,'source_corpus_words':words,
                    'source_corpus_segmented_forms':segmented,
                    'columns':'form, lemma, expanded corpus grammar, original gender code, possible dictionary senses',
                    'grammar':'Expanded morphology is corpus annotation, not conjecture. A verb subject may be implicit; do not treat an accusative noun as the subject. Senses are alternatives, not context-resolved meanings.','terms':terms})
            if len(matches)>1:return None
    if not matches:return None
    result=matches[0]
    if griffith is not None:
        locator=result['edition'].split()[-1]
        pair=tuple(locator.split('.')[:2])
        comparison=griffith_stanza(griffith,locator,hymn_numbers.get(pair,set()))
        if comparison:result['published_reference_translation']=comparison
    return result

def _word_readings(verse):
    # The written (ketiv) form and its read-aloud (qere) alternative
    # are alternatives, never consecutive words. Keep both as evidence;
    # match a complete coherent reading against the owner's exact source.
    slots=[]
    for child in verse:
        kind=child.tag.rsplit('}',1)[-1]
        if kind=='w':
            slots.append([child])
        elif kind=='note' and child.attrib.get('type')=='variant' and slots:
            variants=[e for e in child.findall('.//{*}w') if e.attrib.get('lemma')]
            # Associate only an explicitly marked ketiv with its qere.
            if slots[-1][0].attrib.get('type')=='x-ketiv' and variants:
                slots[-1].extend(variants)
    count=1
    for slot in slots:
        count*=len(slot)
        if count>64:return []
    return itertools.product(*slots)

def _asv_verse(asv,locator,book_chapter_numbers):
    if asv is None:return None
    try:
        code,chapter,verse=locator.split('.'); chapter,verse=int(chapter),int(verse)
    except (AttributeError,ValueError):return None
    # OSIS identifiers mapped to the English edition's book titles.
    osis='Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal'.split()
    index=osis.index(code) if code in osis else -1
    if index<0:return None
    with Path(asv).open(encoding='utf8') as f: data=json.load(f)
    if data.get('translation')!='ASV: American Standard Version (1901)':return None
    names='Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|I Samuel|II Samuel|I Kings|II Kings|I Chronicles|II Chronicles|Ezra|Nehemiah|Esther|Job|Psalms|Proverbs|Ecclesiastes|Song of Solomon|Isaiah|Jeremiah|Lamentations|Ezekiel|Daniel|Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|Haggai|Zechariah|Malachi'.split('|')
    if [b.get('name') for b in data.get('books',[])[:39]]!=names:return None
    book=data['books'][index]
    rows=next((c['verses'] for c in book['chapters'] if c['chapter']==chapter),[])
    actual={r['verse'] for r in rows}
    if actual!=book_chapter_numbers or len(actual)!=len(rows):return None
    item=next((r for r in rows if r['verse']==verse),None)
    if item is None:return None
    return {'edition':f"ASV 1901, {book['name']} {chapter}:{verse}",
            'credit':ASV_CREDIT,'quoted_published_translation':item['text'],
            'reference_only':True,'numbering_check':'The chapter verse-number set matches the exact source edition. Compare source morphology before adopting the English rendering.'}

def hebrew(source,archive,lexicon,asv=None,kind='hebrew'):
    target=_hkey(source)
    if not target:return None
    matches=[]; chapter_numbers={}; morph_labels={}
    with zipfile.ZipFile(archive) as z:
        code_files=[i for i in z.infolist() if re.fullmatch(r'morphhb-[0-9a-f]{40}/parsing/Oshm\.xml',i.filename) and i.file_size<1_000_000]
        if len(code_files)==1:
            codes=ET.fromstring(z.read(code_files[0]))
            morph_labels={e.attrib.get('n',''):' '.join(''.join(e.itertext()).split()) for e in codes.findall('.//{*}entryFree')}
        for i in z.infolist():
            if not re.fullmatch(r'morphhb-[0-9a-f]{40}/wlc/[A-Za-z0-9]+\.xml',i.filename):continue
            if i.file_size>6_000_000:raise ValueError('Unexpected morphology file size')
            tree=ET.fromstring(z.read(i))
            for verse in tree.findall('.//{*}verse'):
                locator=verse.attrib.get('osisID','')
                try:
                    book,chapter,number=locator.split('.')
                    chapter_numbers.setdefault((book,chapter),set()).add(int(number))
                except ValueError:continue
                for elements in _word_readings(verse):
                    if _hkey(''.join(''.join(e.itertext()) for e in elements))!=target:continue
                    words=[(''.join(e.itertext()),e.attrib.get('lemma',''),e.attrib.get('morph','')) for e in elements]
                    language='aramaic' if words and all(m.startswith('A') for _,_,m in words) else 'hebrew' if words and all(m.startswith('H') for _,_,m in words) else 'mixed'
                    if kind!=language:continue
                    match=(locator,words)
                    if match not in matches:matches.append(match)
    if len(matches)!=1:return None
    locator,words=matches[0]
    ids={re.findall(r'\d+',lemma)[-1] for _,lemma,_ in words if re.findall(r'\d+',lemma)}
    entries={}
    for e in ET.parse(lexicon).getroot().findall('{*}entry'):
        key=e.attrib.get('id','').removeprefix('H')
        if key not in ids:continue
        definition=e.find('{*}meaning')
        if definition is None:definition=e.find('{*}usage')
        if definition is not None:entries[key]=' '.join(''.join(definition.itertext()).split())[:220]
    terms=[]
    for form,lemma,morph in words:
        numbers=re.findall(r'\d+',lemma)
        terms.append([form,lemma,morph_labels.get(morph,morph),entries.get(numbers[-1],'') if numbers else ''])
    result={'edition':locator,'credit':HEBREW_CREDIT,'source_key':'exact consonantal verse, compare original vowel points and written/read variants',
            'language':kind,'script':'Hebrew alphabet',
            'columns':'annotated form, Strong lemma number, OSHB morphology (expanded when available), possible dictionary meanings',
            'grammar':'OSHB codes: H Biblical Hebrew, A Biblical Aramaic, C conjunction, T particle, R preposition, N noun, V verb; p participle where appropriate. Dictionary alternatives are not fixed translations.','terms':terms}
    comparison=_asv_verse(asv,locator,chapter_numbers.get(tuple(locator.split('.')[:2]),set()))
    if comparison:result['published_reference_translation']=comparison
    return result

def pali(source,root,*,verse_number=None):
    # Exact whole-verse alignment, never a loose similarity lookup. Segment
    # IDs must match between the two editions; skip ambiguous matches.
    target=_skey(source)
    if not target:return None
    matches=[]
    for name in PALI_PACKS:
        if not name.endswith('-pli.json'):continue
        enname=name.replace('-pli.json','-en.json')
        if not validated(root/name,name) or not validated(root/enname,enname):continue
        with (root/name).open(encoding='utf8') as f: original=json.load(f)
        with (root/enname).open(encoding='utf8') as f: english=json.load(f)
        verses={}
        for k,line in original.items():
            m=re.fullmatch(r'(dhp[0-9]+):([1-9][0-9]*)',k)
            if m:verses.setdefault(m[1],[]).append((int(m[2]),k,line))
        for verse,rows in verses.items():
            if verse_number is not None and verse!=f'dhp{verse_number}':continue
            rows.sort()
            if [n for n,_,_ in rows]!=list(range(1,len(rows)+1)):continue
            # Bilara assigns the closing chapter title (and, for the last
            # chapter, editorial appendix) to the final verse's segment IDs.
            # Recognize that boundary only at the last verse of a pinned
            # chapter. Match the complete canonical verse before the title,
            # or the complete edition entry if the user included its closure.
            # No arbitrary partial verse or fuzzy match is admitted.
            chapter=re.fullmatch(r'dhp([0-9]+)-([0-9]+)-pli\.json',name)
            canonical=rows
            if chapter and verse=='dhp'+chapter.group(2):
                for index,(_,_,line) in enumerate(rows):
                    if index>=4 and re.fullmatch(r'\w+vaggo\s+\w+\.',line.strip(),re.I):
                        canonical=rows[:index];break
            if _skey(' '.join(line for _,_,line in rows))!=target:
                if canonical is rows or _skey(' '.join(line for _,_,line in canonical))!=target:continue
                rows=canonical
            if not all(k in english and english[k].strip() for _,k,_ in rows):continue
            matches.append({'edition':'Dhammapada '+verse.removeprefix('dhp'),
                'credit':PALI_CREDIT,'source_key':'exact full verse',
                'columns':'Pali segment, aligned published English interpretation',
                'terms':[[line.strip(),english[k].strip()] for _,k,line in rows],
                'published_reference_translation':{
                    'edition':'Bhikkhu Sujato, Dhammapada '+verse.removeprefix('dhp'),
                    'credit':PALI_CREDIT,'reference_only':True,
                    'quoted_published_translation':' '.join(english[k].strip() for _,k,_ in rows)}})
    return matches[0] if len(matches)==1 else None

def aid(question,records,root=ROOT):
    kind=requested(question)
    if not kind:return []
    root=Path(root)
    if kind=="pali" and root==ROOT:
        from .translation_reference_db import ROOT as offline_root
        from .translation_reference_historical import pali_evidence
        evidence=[]
        for record in records:
            result=pali_evidence(record["content"],offline_root,verse_number=pali_locator(question))
            if result:evidence.append({"filename":record["name"],**result})
        return evidence
    sources=('rigveda.csv','rigveda-griffith.txt') if kind=='sanskrit' else pali_packs(question) if kind=='pali' else ('morphhb.zip','HebrewStrong.xml')
    if not all(validated(_source_path(root,name),name) for name in sources):return []
    evidence=[]
    for record in records:
        content=record['content']
        result=sanskrit(content,_source_path(root,'rigveda.csv'),_source_path(root,'rigveda-griffith.txt')) if kind=='sanskrit' else pali(content,root,verse_number=pali_locator(question)) if kind=='pali' else hebrew(content,_source_path(root,'morphhb.zip'),_source_path(root,'HebrewStrong.xml'),_source_path(root,'asv.json') if validated(_source_path(root,'asv.json'),'asv.json') else None,kind)
        if result:evidence.append({'filename':record['name'],**result})
        if kind=='sanskrit' and vedic_requested(question) and all(validated(root/name,name) for name in VEDIC_PACKS):
            dependencies=vedic_dependencies(content,[root/name for name in VEDIC_PACKS])
            if dependencies:evidence.append({'filename':record['name'],**dependencies})
    return evidence

