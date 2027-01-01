# Cobble offline language reference library

This is a local, extensible linguistic evidence index, not a new translation
model or a guarantee of accuracy. Word glosses alone cannot translate sentences
reliably. The library does not infer an unknown script or language from a
coincidental resemblance, and does not assign mystical meanings to letters.

## Sources and coverage

- The catalog includes 342 source-language-to-English TSV dictionaries at
  immutable revision `be0cfb8d614470bc8b9d9006ddff8b921cd5c2e3` of
  [Vuizur/Wiktionary-Dictionaries](https://github.com/Vuizur/Wiktionary-Dictionaries).
  They are derived from English Wiktionary via Kaikki/Wiktextract. The publisher
  README identifies CC BY-SA 3.0 / GFDL. The dictionary rows include possible
  word senses, aliases/inflections, parts of speech, proper names and some
  idioms. They are not complete grammars, multilingual parallel corpora or
  definitive dictionaries. Some historical or reconstructed varieties have no
  established machine-translation language code; they remain manually
  searchable by their exact catalog label.
- Structured Wiktextract JSONL source packs retain senses, usage examples,
  inflected forms, phonetic information (IPA where present), grammar/POS,
  etymology, synonyms, antonyms, translations and related terms as provided.
  Data is made available under the same licenses as Wiktionary: CC BY-SA and
  GFDL; see the exact source page and revision in the manifest. Credit
  Wiktionary contributors and Tatu Ylonen's Wiktextract project.
  Each data pack has a separate license and source attribution. Original
  records remain source-dependent, not Cobble-authored asserted facts.
  Missing data is not evidence that a property does not exist.

For each result preserve the original source, revision and license, and the
original record/headword. Derived indexes remain separate from Cobble source
and retain attribution and applicable share-alike obligations. See
[Wiktionary copyright](https://en.wiktionary.org/wiki/Wiktionary:Copyrights),
[Kaikki source and licensing](https://kaikki.org/dictionary/), and
[CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).

## Installation and operation

**Current installation policy (2 January 2027):** normal **Install AI** setup
does not install either large offline reference stage. It installs the
three ungated dedicated local translators, their language identifier and
required runtimes, reusing verified existing components. TranslateGemma is
a separate optional gated model. Internet-first translation is opt-in
because online providers receive the source text. Local specialists and
translation safety memory remain available without the internet.

Large source catalogs remain documented below as historical development
and provenance, not as default product holdings. No dictionary, corpus or
other database is justified solely by coverage or successful indexing:
retain a compact resource in the normal product only when matched,
independently evaluated unfamiliar translations establish meaningful
accuracy improvement at reasonable storage and runtime cost. No large
reference packages are installed by default. The original archives and
research evidence are not deleted. Existing user files are untouched.
The explicit legacy reference install commands are separate, require
owner approval, and do not indicate a recommendation to install them.

No extra model stays resident. It downloads fixed public source packs, checks
the exact source byte length and immutable Git blob identity or SHA-256, then
builds separate local SQLite indexes. It retains verified source downloads and
reuses them. No source text or searches are sent online.
A partial installation is usable but not a completed install; rerunning verifies
existing packs. Corrupt indexes are reported rather than silently replaced.

The reference library is installed product data, not included as raw data in
source control, to avoid committing source corpora or bloating the executable.
The catalog is included with the application. Exact disk requirements depend
on structured source packs and the size of the resulting indexes. Use the
installer's storage check before downloading.

Example read-only chat queries: "What does 'kat' mean in Afrikaans?", "What is
the etymology of 'responsibility' in English?" A lookup must use a known source
language and a quoted form. Book translation uses context-dependent candidate
glosses only for established source languages, with no network lookup.
Open-ended model knowledge is not independently verified by these results.

## Further coverage and acceptance

A complete multilingual library needs documented syntax/grammar, phonology,
orthography/script and letter values, names, etymology, semantic relations,
bilingual senses and aligned contextual texts for each language. Expand
a source at a time using audited, pinned, appropriately licensed data. Unicode
character names describe characters, not lexical meanings; pronunciation and
grapheme/phoneme mappings are language-dependent. UniMorph and existing
source-grammar tools are morphology evidence, not general syntax. Universal
Dependencies treebanks have individual licenses; Tatoeba and other corpora
have separate attribution and quality obligations. Never use evaluation
answers or confidential translations as dictionary records.

Measure each language's actual record counts, categories populated, lookup
coverage and independent translation improvement on unseen material. Model
outputs and dictionary agreement alone are not verification. No universal
coverage or accuracy claim is justified; undeciphered scripts stay uncertain.

### Extended references

The broad reference stage additionally obtains the pinned [World Atlas of Language Structures](https://wals.info/download), v2020.6, CC BY 4.0, and builds a local grammar/phonology typology index. The entire source dataset is cited, with observed values and supporting bibliography; it is not a complete grammar textbook. The verified development index contains 76,360 observations over 192 features for 2,654 language varieties. Examples include word order, negation, vowel/consonant inventories, pronouns and grammatical gender. Chat queries and established source-language translation review can retrieve this evidence; ambiguous dialect names are not guessed.

The full archive stage retains the exact 3,082,476,978-byte Wiktextract English Wiktionary dump (1 October 2026; extracted 30 October), verifies the SHA-256 in the source manifest, and creates a compressed, checkpointed, language-specific SQLite index. A cancelled import can resume; unfinished indexes are not considered installed. The source archive and derived index require extra space. The full dump covers far more lexical records and languages than the starter packs, but still does not establish complete grammar or all meanings in any language.

The broad reference stage installs the complete licensed
[Open Multilingual Wordnet v2.0](https://omwn.org/) data. The archive is
checksum-pinned and component-specific licenses/citations/notices are retained
with the semantic index. Only explicitly reviewed lexicons are indexed. The
development import verified all 32 released lexicons, 1,192,770 synsets and
2,084,688 form-to-sense links. Direct shared interlingual concept links also
provide explicitly labelled candidate words between indexed languages. Synonyms belong to a particular documented meaning, not
arbitrary word substitution, and cross-language equivalence is not assumed.
The source archive is not bundled in the source repository. Archive versions
at publisher "latest" URLs may change; an exact-hash mismatch must stop the
install, not accept unknown data. For reproducible releases retain verified
archives in the release data cache or update the audited manifest.

Unicode 17.0's official [Unicode Han Database](https://unicode.org/reports/tr38/)
and script/character tables are indexed by code point under Unicode License V3.
Actual development import: 174 scripts, 68,731 Han characters, 309,346 recorded
reading/meaning/variant/numeric properties. It keeps distinct Cantonese, Mandarin,
Japanese, Korean, Vietnamese and historical reading fields where provided.
Unicode letter names are not proof of phonetic or etymological meaning. The
original licence and data stay in the local reference directory.

### Complete published FreeDict collection

The normal offline reference installer now downloads **all 349 dictionary
source archives** listed by the FreeDict publisher's 30 December 2026 catalogue
(https://freedict.org/freedict-database.json). These contain 7,916,783 TEI
entries as actually counted, including the split English–Polish source and
all native orthographies, not a starter word list. The compressed archives
total 258,118,900 bytes; independent SQLite indexes need additional space.
The catalogue's headword figures differ from actual parsed entry counts for
eight releases; the manifest records the actual counts.

Each release is pinned to the publisher's SHA-512 and independently computed
SHA-256. Raw TEI (including articles, grammar, pronunciation, usage, source
bibliography and non-indexed passages) and accompanying rights notices remain
in the downloaded archive. The index preserves each article's XML and makes
headwords and available translated senses searchable, including explicit
source/target language-pair advice during translation. Explicit bilingual equivalents are also indexed in reverse, including the 135 source archives with no separately published opposite direction. A direct forward sense takes priority; reverse candidates carry their original dictionary provenance, never borrow the original headword grammar or pronunciation, and exclude ordinary definitions and examples. The records are
candidate meanings, never predetermined translation answers. The data remain
separate from Cobble code. Licence terms vary by release: CC BY-SA, CC BY, GPL,
AGPL and GFDL combinations; complete original source and publication notices
remain with each separately downloaded dataset. Do not redistribute those
datasets under a blanket Cobble licence. See the precise per-release manifest
and source notices. Installed coverage and counts are reported separately
from the available catalogue.

Source archives alone do not prove their translations correct in context.
Independent holdout evaluation remains the release gate.


### Unicode CLDR 49 complete locale data

The normal offline reference installation acquires both official Unicode 49
archives with their published SHA-512 and independently measured SHA-256:
[production and below-basic exemplars](https://unicode.org/Public/cldr/49/).
Both complete archives and their Unicode-3.0 licence notices are retained.
The verified union contains 5,224 distinct files, 2,689 individual locale
files (including below-basic locales), 779,977 indexed locale-label records,
and 572,422 named-entity/calendar/number/unit candidate records. Also indexed
312 supplemental locale-rule groups with 1,540 locale-rule links. Duplicate
files are indexed only once; production is preferred. Locale labels are
matched on the same CLDR semantic path and supplied as context-dependent
evidence, not as ordinary dictionary translations. Inherited/missing
markers and unconfirmed/provisional labels are not used as translation
candidates. The archive contains supplementary grammar/plural, writing-system,
measurement and formatting reference data, with source and licence preserved.
The locale label index alone is not an implementation of CLDR's full inheritance
and formatting algorithms, nor a measure of translation accuracy.

### Source exclusion and review

The PanLex current official database licence is CC BY-NC-SA 4.0 and requires
written permission for commercial use (https://panlex.org/license/). A third-party
mirror describing itself as CC0 does not resolve that conflict. Until a specific
commercial-use-compatible snapshot has a verified licence from the publisher,
that collection is not installed automatically.


### Apertium production dictionaries and grammar sources

The published production translation-direction inventory
(https://apertium.org/apy/listPairs) lists 133 directions, which correspond to
55 base language pairs. Cobble audits the associated source repositories and
standalone language dictionaries. The pinned collection comprises 93 complete
GPL-2.0 or GPL-3.0 source archives, totaling 276,857,806 compressed bytes, with
5,895,756 audited root dictionary entries and 656 root grammar-source files.
The complete archives, embedded license notices and exact revisions remain
separate from proprietary or differently licensed application code. No foreign
build scripts or executable code are run by the reference loader.

Each indexed root dictionary is verified against its source hash and exact
entry count. The reference retrieves direct bilingual senses with the original
direction constraints, avoiding region-specific variant records if the
variant is not selected. Monolingual dictionaries and simple LexC entries
provide morphological and lexical evidence; the complete finite-state
paradigms, disambiguation grammars and transfer-rule sources remain in the raw
archives, not an automatically executed full Apertium translation engine.
The source inventory includes an explicitly recorded malformed experimental
Esperanto-English dictionary that is not searchable. The generic Norwegian
pair label is not treated as equivalent to a particular written standard.
Spanish–Asturian and Italian–Sardinian repositories were excluded pending
clear source-specific license notices. The covered Spanish–Asturian FreeDict
dictionary is available from its separately verified licensed release.

Source availability, indexed records and genuine translation accuracy are
different metrics. The local dictionary candidates and grammar hints are
advisory and must be checked in context. No data source can make a translation
accurate merely by being installed.


### GiellaLT, expanded morphology and linguistic coverage

The broad reference stage now includes 100 audited complete GiellaLT source
archives (https://github.com/giellalt), 1,350,819 dictionary entries verified
from source. Named author-specific or dialect variants retain their identities;
ambiguous directions are not promoted to generic translations. Nine audited
repositories with missing, ambiguous, unfinished or unclear-licensed datasets
are not silently installed.

The pinned UniMorph catalogue now contains 178 packs, including the full
Sanskrit Heritage inflection archive: 4,343,662 source rows, of which 4,343,660
valid rows were indexed and two invalid rows were excluded. All 38 additional
packs were independently imported and sampled for exact lookup. Inflections
can be ambiguous; grammar and sentence-context decisions still belong to the
translation pipeline.

In addition to the full English Wiktionary archive, the extended reference
collection contains 20 further full Wiktionary editions, full Tatoeba
sentences and links, selected complete licensed classical lexicons, the full
Grambank/WALS feature data, CLDF comparative sources, eligible Universal
Dependencies corpora, PHOIBLE phonological sources, official Unicode data, and
GeoNames/Wikidata source archives with language-scoped names and lexemes.
Record totals overlap between sources and must not be treated as unique words.
The per-source manifest and installed indexes are the source of truth.

### ConceptNet semantic and etymological relations

The reference stage verifies the full original ConceptNet 5.7 assertion
archive (34,074,917 assertions in 304 language codes, 497,963,447 compressed
bytes). The dedicated SQLite index selects linguistic relations including
synonyms, antonyms, word forms, definitions, derivations and etymological
relationships, with their original term URIs, direction, dataset, licence and
weight. The unmodified raw archive contains the rest of the graph. Do not
interpret ConceptNet edges as established etymologies, literal translations,
or truth. Definitions, forms and candidate synonyms remain evidence for
contextual verification. The collection is CC BY-SA 4.0; original source
credits are at https://github.com/commonsense/conceptnet5/blob/master/DATA-CREDITS.md.

Use the installed runtime command `python -m deepthort_local.translation_reference_db --coverage-detailed` for source-specific per-language and per-category coverage. This deliberately keeps counts separate by dataset and direction rather than combining overlaps into a fictitious count of unique words. Large indexes may require time for this diagnostic.

### Word-level pronunciation coverage

WikiPron’s complete pinned public pronunciation archive (revision
`d282e848a211ea31cfd730f0ced8bc8cdab9e83d`) adds 543 source files,
348 ISO language codes, 5,225,170 unfiltered pronunciation rows, and
1,505,309 additional filtered rows retained separately (6,730,479 total;
these overlap). The indexed records preserve original spelling, segmented
IPA, script, broad/narrow and dialect labels. Exact spelling is preferred.
A pronunciation may vary across dialect, sense and grammatical context;
these entries are not meanings of phonemes or evidence of ancient etymology.
Source: https://github.com/CUNY-CL/wikipron; data from Wiktionary under
its contributor terms (https://en.wiktionary.org/wiki/Wiktionary:Copyrights).

### Complete Dictionaria lexical text sources

All 18 published dictionaries listed at https://dictionaria.clld.org/download
were individually pinned and verified using their CC BY 4.0 CLDF source
metadata, including 76,816 entries, 82,711 senses and 59,381 example rows
across 17 distinct ISO codes (two Zapotec dictionaries). The full linguistic
CSV tables keep original fields including grammar, alternate descriptions,
usage, etymology, morphological annotations, and example alignment where
provided. Source attribution and revision are available for each dictionary.
The media files themselves are not part of this lexical index; their IDs are
retained. Definition language is separately recorded; no Spanish sense is
treated as an English translation. Exact reverse English glosses are advisory
candidates, not automatic sentence translations.

### EtymDB 2.1 historical lexical relationships

The full [EtymDB 2.1 data](https://almanach.inria.fr/software_and_resources/EtymDB-en.html)
(CC BY-SA 4.0) is pinned to the publisher's repository revision
`878e5a55627048c6ed414a7b23739fe2385bd723`. The verified development
index contains 1,885,106 lexical records in 2,536 language codes,
724,906 explicitly typed relationships, and 79,711 multi-parent groups.
Five malformed/empty headword records and one empty parent group remain in
the source but are not promoted as lookup evidence. Distinct glosses,
original sense identifiers and multi-parent groupings are preserved.
EtymDB is automatically extracted from Wiktionary, not a guarantee that an
asserted historical relationship is correct. Queries show candidate
inheritance, borrowing, cognacy and derivation evidence with provenance;
they do not use phonetic resemblance as proof of linguistic origin.
The original data, source statement, licensing and citation remain present
in the local installation. Cite Fourrier and Sagot (2020),
https://aclanthology.org/2020.lrec-1.392, and original Wiktionary contributors.

### Glottolog 5.3

The complete published CLDF snapshot (CC BY 4.0, DOI 10.5281/zenodo.18840967) includes 27,177 languoids (8,618 language-level, 13,706 dialect-level and 4,853 family-level records), 120,216 alternative names, 144,887 catalogue observations, original bibliography and classification files. The offline catalogue identifies language names, aliases and varieties; it is **not** evidence of translation coverage. The installed coverage audit exposes these identifiers separately from actual lexical records.

### Additional Sanskrit reference dictionaries and thesauri

The seven GPL-3.0 licensed Cologne dictionaries (ABCH, ACPH, ACSJ, ARMH, LRV, NMMB and NYBJ) are included as separately acquired data with their original source headers, metadata and attribution. The independently indexed originals contain 66,700 records, 6,297 explicit synonym groups and 9,001 LRV publisher redirects resolved within their source. They include English meanings, Sanskrit philosophical terminology and explicitly marked historical Sanskrit synonym groups. Original verse blocks, gender labels and group IDs are preserved; a group member is not automatically interchangeable with every word in its verse. LRV publisher cross-references resolve only to entries in that book. The restricted or unclear-license CDSL editions are not installed as unrestricted commercial-use data; the original per-dictionary licence, not a tooling repository badge, governs the source.

### Pali grammatical paradigms

David Alfter's PaliNLP2 published grammar and sandhi source files, pinned to
`d96a4ab03de84701d5eefa3447dc14fc654a3dfe` (GPL-2.0), are preserved with the
original project README and licence. The complete current grammar tables
index 3,376 records: 2,440 paradigm endings, 137 indeclinables, 602 irregular
noun analyses, 175 irregular numeral analyses and 22 irregular verb-base
records. Older grammar and full sandhi rules remain in the raw source files.
No third-party bundled Java clients or unverified corpus-derived n-grams are
run or installed. These are morphological candidates, not a dictionary of
meanings. Exact irregular forms retain alternate analyses; a possible verb
ending is admitted during translation only when linked to a published verb
base, never guessed from the longest suffix. The older grammar and raw sandhi
rules are retained for explicit research, not executed as code.

The Digital Pāli Dictionary explicitly licenses its dataset CC BY-NC-SA 4.0
(https://digitalpalidictionary.github.io/license/), and the Pali Text Society
retains commercial rights in its restricted digital editions
(https://palitextsociety.org/copyright-information/). Neither is installed as
unrestricted reference data for commercial publication work. Historical printed
editions may be public domain separately; an uncorrected scanned OCR of an
older book is not equivalent to a verified machine-readable dictionary.

### Complete AED Ancient Egyptian Dictionary

The full 2019 AED-TEI dictionary from Simon D. Schweitzer and the TLA
BBAW January 2018 source dataset (DOI 10.5281/zenodo.3580939,
CC BY-SA 4.0) is pinned to revision
`462c722e0323e05641aea2eee8cdf1e27303d939`. The independently downloaded
and indexed original has **35,052 lemma records**, 30,498 publisher-typed
relationships and 69,038 exact reverse glossary links: 45,315 German,
23,721 English, and one each French and Italian. English glosses are
available for 16,971 lemmas; the other glosses are explicitly labelled
by language, not misrepresented as English. Five lemmas lack a usable
gloss and remain as source records. Original XML, citation, metadata
thesaurus (not a synonym dictionary), morphological feature vocabulary,
schema and text-name concordance are retained as source files.
Internal Egyptian transcription punctuation and source lemma identifiers
are preserved. Normalized lookup can return multiple senses, including
proper names; source root and containment relationships are not treated
as proven etymologies. Reverse lookup requires an exact published
gloss/semicolon-separated alternative; no arbitrary term in a definition
becomes a translation. This is the complete published dictionary and
supporting vocabulary, not the separate 11,000-text annotated corpus,
which would require its own ingestion and validation.

### Contextual parallel reference retrieval

Both the complete Tatoeba corpus and the smaller pinned OPUS pair
archives are consulted even if one archive already returned a match.
The source-language similarity ranking deduplicates overlapping
examples, excludes the exact input and selects distinct examples that
fit the translation context budget. The complete corpus candidate query
requires a direct link into the requested target language before
applying its candidate limit; a popular source language cannot consume
the limit with untranslated-for-this-pair examples. A dedicated small
contextual example budget is reserved before other reference material
can consume it. These examples are fallible community translations of
different sentences, not automatically correct translations of the
owner's sentence.

### Complete Ancient Egyptian contextual sentence archive

The published [Ancient Egyptian Sentences (AES)](https://github.com/simondschweitzer/aes)
corpus is pinned to revision `35276d2527cca1a055e31ed5f6683e777717170f`,
CC BY-SA 4.0, with the source editor credits and schema retained. All 16
published JSON corpus files are included, not a subset of examples. The
development import verified 101,796 sentences (100,633 with an editor's
translation), 815,026 annotated tokens, 241,414 tokens with complete
publisher-encoded hieroglyphic writing, and 4,121,005 exact lookup links.
The 358,866,273-byte original source collection remains intact; the compressed
SQLite index was 302,174,208 bytes. The second relANNIS encoding duplicates
the same corpus and is not downloaded. Each source has pinned byte length
and SHA-256. Exact Egyptian surface forms, lemmas, lemma/token/sentence IDs,
case-sensitive MdC, and complete publisher sign strings are independently
searchable. Unordered sign inventories are retained but not treated as complete
spellings. Contextual examples separately label editor translations (not
presumed to be English), text/date/editor metadata, and grammatical
annotations. Decipherment, damaged signs and meanings in unfamiliar sentences
remain uncertain. No evidence from evaluation answer files is imported.

### Sumerian morphological attestations (MTAAC/CDLI)

The complete pinned [MTAAC Gold Corpus](https://github.com/cdli-gh/mtaac_gold_corpus)
archive, revision `66e0643efd230401210e27db353ebb6d7228b1bb` (CC0), contains
156,954 token lines across 4,055 text files: 131,841 unannotated CDLI
transcriptions, 16,038 token lines in the MTAAC manual annotation collection
(15,524 have both segmentation and morphological tags) and 9,075 token lines
in the projected ETCSRI collection (8,877 have both). Complete publisher
source, contributor names, license, commentary, and incomplete lines are
preserved. The complete index verifies 180,033 lookup links and 24,401 tokens with morphological annotations. Only actual annotated records are offered as morphological evidence,
with manual analyses preferred over separately identified projected analyses.
Unannotated transcriptions are not counted as translations. A bracketed
number may be a homonym identifier, not a gloss. The index preserves exact
transliteration, segmentation, morphology and text/token identifiers and
keeps distinct contextual analyses. Credit MTAAC contributors and Chiarcos
et al. (2018); original ETCSRI: Gábor Zólyomi, Bálint Tanos and Szilvia
Sövegjártó (2008–). The larger ePSD2 downloads returned HTTP 503 from
publisher hosts during acquisition and are not claimed as installed.


### Complete Zurich Rigveda annotations

VedaWeb's Zurich layer is a separate CC BY 4.0 source: the complete
`vedaweb_zurich.xlsx` from the pinned publisher revision, with the original
edition metadata. The 164,758 token rows cover 10,552 verses in all ten
books, including surface forms, lemmas, grammar, German glosses, source
comments and Grassmann dictionary identifiers. The reference index retains
source worksheet row and verse/pāda/token identifiers, including duplicate
published token IDs rather than silently discarding alternatives.
Retrieval distinguishes exact and accent-insensitive candidates, preserving
phonemic diacritics. It quotes German glosses as German, not English or
verified new translations. The ordinary offline reference installation
includes this specific layer; unrelated VedaWeb translations with
noncommercial terms are not imported.


### Complete Hebrew/Aramaic contextual and historical lexical sources

- Open Scriptures Hebrew Bible (WLC public-domain underlying text; CC BY 4.0 annotations) includes all 39 books, 23,213 verses and 306,785 word annotations (301,837 Hebrew, 4,948 Aramaic). Retains source word IDs, lemma, morphological codes, qere/ketiv alternatives and original spelling. Only indexed search keys are normalized; source spelling is not altered. Verse IDs are original OSIS numbering, not silently mapped to English.
- Open Scriptures HebrewLexicon contains 8,674 Strong entries, 11,845 BDB entries, 10,221 lexical index entries, 9,299 augmented Strong cross-reference records, and two source POS tables (187 entries). Full source article XML, status and source references retained; the publisher identifies BDB as ongoing transcription, not an assertion that every BDB annotation is complete. Some proper names lack a language classification; not treated as Hebrew or Aramaic by inference. TWOT numbers are reference IDs only, not imported copyrighted TWOT entries.
- Both sources are installed with normal offline references. Existing exact classical lookup reuses the verified source archive/Strong file if already installed; no additional copy required. Provenance and license per source are retained.

### Independent Rigveda morpho-lexical and verb-argument annotations

Hellwig, Hettrich, Modi and Pinkal (LREC 2018), CC BY 4.0, release pinned by digest. The original 171,107 morpho-lexical rows and all ten published verb-argument XML files are retained along with all ten merged annotation files and source documentation. The merged publisher files each end with one incomplete row; retain these as marked incomplete, do not use them as evidence or reconstruct missing fields. Retain direct, heuristic and later annotation statuses. Record counts are not translations; overlapping editions are separately credited, not counted as unique languages. The original CSV is reused by the existing exact-verse workflow.

### Full historical parallel-text editions installed offline

The normal reference installation also retains the complete pinned source files and provenance for these editions:

- American Standard Version (1901), complete 66-book text, 31,102 numbered records. Sixteen empty verse placeholders in the publisher's source are preserved but not returned as translations.
- Ralph T. H. Griffith's Rigveda (1896), all ten mandalas and 1,028 hymns, 10,508 numbered stanza records. Eight duplicated stanza-number pairs are retained but not presented as exact alignments.
- F. Max Müller's Dhammapada (1881), all 423 numbered verses in 26 chapters, published as 414 distinct passage groups. The Project Gutenberg transcription omits the original introduction, notes and index; its notices are retained. A combined two-verse passage is never quoted as the translation of only one verse.
- Complete 26-file Mahāsaṅgīti Pali Dhammapada root collection, 423 numbered records. Verse 416 contains a source segment-numbering gap, preserved but excluded from exact passage retrieval. Only a unique, complete source verse can receive an exact numbered historical witness. The historical witness is not a word-aligned translation, and neither reference corpus is used as an acceptance-test answer key.

ASV and Griffith are reused from the default offline reference packs by the classical attachment workflow. Default Pali attachment and book translation can consult the same verified offline source material. No modern copyrighted translation is included here. These edition-specific holdings are not a guarantee of translation accuracy on unrelated or previously unseen passages.

### Complete Mandarin and Cantonese lexicographic collections

The default offline reference stage adds the full December 29, 2026 CC-CEDICT release (125,680 dictionary records, CC BY-SA 4.0), the full February 2, 2017 CC-Canto release (34,335 records, CC BY-SA 3.0), and all 105,862 CC-CEDICT Cantonese reading records from Pleco's September 23, 2015 release (CC BY-SA 3.0). The original source texts and licence notices are retained, including traditional/simplified spellings, publisher Pinyin, Jyutping, all glosses, classifiers, variants and comments. Language-specific lookup keeps distinct Mandarin and Cantonese meanings. The Cantonese readings supplement never supplies a meaning; it provides pronunciation evidence only. English reverse lookup uses exact complete lexical glosses, excludes classifier and explicit variant-reference glosses, and preserves both scripts. Contextual hints search actual Han spans, not assumed segmentation or independent translation validation. Source: https://cc-cedict.org/wiki/start and https://cccanto.org/download.html.

EDRDG's Japanese dictionaries are not silently included: the publisher imposes an ongoing update procedure, additional indemnity terms, and separate rights for non-English JMdict translations (https://www.edrdg.org/edrdg/licence.html). The existing Japanese sources remain available. Digital Pali Dictionary requires noncommercial use (https://digitalpalidictionary.github.io/license/), so it is not installed by default in an app intended for commercial projects. These exclusions are distinct from gaps in available source coverage.

### African Wordnet v1.0
The complete publisher ZIP (SADiLaR handle 20.500.12185/684, 2022 release; September 15 README) is pinned by SHA-256 and retained with its original CC BY 4.0 attribution. Its ten XML lexica contain 204,394 lexical entries and 132,214 synset records, including English 3.1 and nine South African languages. Same-language sense, synonym, example and relation lookup is available to the receptionist and translation pipeline. No automatic English alignment is asserted: the supplied XML uses different UUIDs across languages, generic ILI placeholders and incomplete sense definitions; several exports lack synset records. This preserves all publisher records without fabricating bilingual glosses.

### Autshumato English–isiZulu parallel corpus
The full CTexT/SADiLaR 2.0 (2022-09-30) archive provides 233,691 distinct aligned segments (CC BY 4.0, source: https://repo.sadilar.org/items/0ed26796-7a67-4935-ba57-d3f10e59ba21/full). The publisher's English file is mislabeled “English-Xitsonga”; its README explicitly identifies English/isiZulu and actual content and counts were checked. Preserve the full source and attribution. The publisher warns that automatic sentence alignment may require cleaning; retrieval rejects exact input copies and pairs with inconsistent explicit numbers, and presents candidates only as untrusted contextual evidence, not verified translations.

The same full 2022-09-30 publisher editions for Sepedi (131,535 unique pairs; https://hdl.handle.net/20.500.12185/576), Sesotho (171,292; https://hdl.handle.net/20.500.12185/577), and Setswana (238,475; https://hdl.handle.net/20.500.12185/578) are likewise pinned and imported. All four archives provide 774,993 distinct within-corpus bilingual pairs. No source pair is silently discarded from the stored raw archive; cross-corpus counts are not deduplicated.

### NICT Asian Language Treebank (ALT) parallel archive
Complete 2019-12-06 parallel text archive: 281,484 source rows (20,106 per file in fourteen files: thirteen languages plus a tokenized English duplicate layer). Includes Bengali, Filipino, Hindi, Indonesian, Japanese, Khmer, Lao, Malay, Burmese, Thai, Vietnamese and Chinese alongside English. NICT translations CC BY 4.0; original English Wikinews CC BY 2.5, original article URLs retained. Cite Riza et al., 2016, Introduction of the Asian Language Treebank; source https://www2.nict.go.jp/astrec-att/member/mutiyama/ALT/. Only unique, valid published sentence identifiers with article provenance and nonempty text can be joined; positional joins, malformed and duplicate IDs, blank rows, tokenized duplicate layer, mismatching explicit numbers and exact held-out input copies are excluded from evidence. All excluded rows remain in the original archive and index. Separately licensed noncommercial treebanks are not included. Retrieval includes script-aware character grams for Burmese, Thai, Lao, Khmer, Japanese and Chinese, and presents context examples as untrusted evidence rather than verified answers.

- **TUFS Asian Language Parallel Corpus (TALPCo):** complete pinned CC BY 4.0 archive, 13,720 sentence rows across nine languages plus US English, aligned by explicit IDs rather than position. The original archive retains all available tokenization, POS, trees, alignments, pronoun substitutes and interpersonal annotations. Lookup includes verified speaker/addressee/lexical features; malformed pronoun annotations (26) and one mismatched text are flagged, not invented or repaired; source text remains available. The 1,372 example contexts per language are not exhaustive grammar or proof of translation correctness. Citations and license are in the publisher README.

### Additional complete CTexT/SADiLaR corpora

Complete publisher sources for isiNdebele (128,382 raw aligned segments; 127,069 distinct pairs), Siswati (114,839 raw, 114,508 distinct; separate crawled and translated groups), isiXhosa (109,940 raw, 108,916 distinct, original plain files), Tshivenḓa (110,367 raw and distinct), and Afrikaans (1,367,869 raw and distinct) are pinned with original attribution (CC BY 4.0). Source links: [isiNdebele](https://repo.sadilar.org/items/51cc9462-cf73-49b9-8d9f-bbe5d60e24a2), [Siswati](https://repo.sadilar.org/items/afcc8ee6-ed11-4900-9964-27167aa37926), [isiXhosa](https://repo.sadilar.org/items/40b39eea-dd50-430d-b56e-96afdda118df), [Tshivenḓa](https://repo.sadilar.org/items/cb12ad34-57c6-481c-a90c-4e2245c73a93), [Afrikaans](https://repo.sadilar.org/items/9f045ae2-e2a5-4a15-ade4-10b3fff5e92d). Multiple providers for the same language pair have separate archive IDs and explicit direction; the original Tatoeba Afrikaans corpus remains available. Archive processing streams aligned files and preserves source-line IDs and original group. Approximate retrieval is not a certified translation: reject explicit number differences, implausible length, list fragments and unmatched punctuation; prefer known hand-translated groups where comparably relevant. Raw source files retain every provided row.

The 2014 English-Xitsonga corpus metadata claims CC BY 2.5 South Africa, but the actual distributed ZIP README explicitly specifies CC BY-NC-SA 2.5 South Africa. It is not included in the commercial-compatible default collection until rights are clarified. Alternative commercial-compatible sources should be preferred. Reference sources are not acceptance-test answer keys. Counts are source-specific, not evidence of universal language coverage.

### Complete 2026 NCHLT lemma, morphology and part-of-speech reference collections

Nine complete 2026-03-31 CTexT/SADiLaR releases (Tanja Gaustad, CC BY 4.0) retain all **533,771 annotated token rows**, the original train/test files, annotation protocols and README/license attribution for isiNdebele, Sepedi, Siswati, Sesotho, Setswana, Xitsonga, Tshivenḓa, isiXhosa and isiZulu. Each indexed token keeps its attested lemma, morpheme analysis, part of speech, publisher document marker and exact physical file line. The one malformed extra-field Xhosa token is retained but not used as a candidate; 31 token rows with missing publisher document-marker values retain exact file line without fabricating document IDs. Archived evaluation partitions remain locally searchable for research but translation hints use only training-partition records. Ambiguity is preserved; the reference does not infer unseen morphological analyses or assert that a noun class proves a word's meaning. The full nine data packs were independently imported and their exact counts and SQLite integrity checked. Sources are the individual publisher records, e.g. https://hdl.handle.net/20.500.12185/709 (Sesotho 2026 corpus), with exact 2026 edition identifiers and download hashes in the manifest.

### Complete Sunbird SALT historical v1.2 text corpus

The [publisher's unrestricted historical archive](https://github.com/SunbirdAI/salt-data-archive), pinned at a58f054ee111500bb52bd7b033ecb07d1a79f12c, contains **24,947 aligned multilingual rows** across English, Acholi, Ateso, Lugbara, Luganda and Runyankole (CC BY-SA 4.0). All 23,947 training, 500 development and 500 test rows remain in the local source and index, including one explicitly empty language cell. Only training rows supply translation hints, excluding empty target cells, exact source duplicates, and visibly inconsistent numerical or punctuation examples. All six languages can be looked up in either direction using the original alignment and exact partition/row provenance. The full source was downloaded and verified; local import yielded 24,947 rows and 1,243,368 indexed contextual token links. The newer Swahili-inclusive SALT release and SALT-31 require gated access; do not silently accept access terms or treat the historical archive as containing Swahili.

### Complete Myanmar Open Wordnet release

The [Myanmar Open Wordnet 0.1.3](https://github.com/myanmaropenwordnet/mow), CC BY 4.0, is pinned at 0c5e2d3cce95ba370a031f3a4c759de34c31478a. All **1,476 source lemma records**, including duplicates, are preserved with the 1,198 source synset IDs and physical row provenance; the verified index yields 1,461 distinct group-member links. Same-language group lookup and bounded Burmese translation-context hints preserve multiple senses and mark substring candidates as potentially incidental. The source's numeric IDs are not silently presumed equivalent to another WordNet edition and the source does not supply English translations. The complete actual archive was imported and checked.

### Historical Madan Swahili-English dictionary (1903)

The complete [1903 Clarendon Press edition](https://archive.org/details/swahilienglishdi00madauoft), University of Toronto scan, is in the public domain. Both the full publisher-hosted OCR XML and plain text are pinned by checksum; all **486 scan pages**, including blank scans, with **248,290 OCR word elements** are retained. The derived page index has 154,304 page/term links, including conservative headword candidates recognized by printed part-of-speech markers. Queries return bounded excerpts with exact scan page and OCR line and label them unverified and potentially archaic; OCR spellings/errors must be checked against the scan. This is a complete historical source, not a certified modern dictionary or parsed list of verified meanings. Actual full import and a real 'angalia' lookup were checked.

### Complete Burmese DatarrX grammar corpus

The separately published [UD Burmese DatarrX v1.0.0](https://github.com/DatarrX/UD_Burmese-DatarrX), CC BY 4.0, is pinned at 29e7945a0a5372eeec9dbd23d5bd2d7c9fb54c61 with its original README and license. It is not yet an official UD treebank. The complete **1,000 annotated sentences, 10,959 token records, 3,048 distinct form observations and 205 syntax-pattern observations** were imported and checked; the publisher explicitly permits repartitioning. For unspaced Burmese, a bounded substring lookup exposes tentative attested grammatical forms and labels them as possible incidental matches, never a definite segmentation. These are reference annotations, not translations or acceptance test answers.

### Complete pinned Myanmar written/spoken register corpus

[Myanmar Written-Spoken Parallel Corpus](https://huggingface.co/datasets/DatarrX/Myanmar-Written-Spoken-Parallel-Corpus), Khant Sint Heinn and DatarrX, CC BY 4.0, is pinned at 1458967f8251b5eb6f3fc1cc90bd44512bc1b253; both raw CSV and publisher notice are retained. The card claims 5,555 rows; the actual pinned file contains **4,763 unique, nonempty pairs** and every published row is imported. Same-language register examples are retrieved by bounded script-aware character grams; exact held-out source copies are excluded, use is advisory, and no bilingual correctness is asserted.

### Complete bundled Judson Burmese grammar (1883)

The full 1883 public-domain [A Grammar of the Burmese Language](https://en.wikisource.org/w/index.php?title=Grammar_of_the_Burmese_Language&oldid=13714978), Adoniram Judson, edited by E. O. Stevens, is retained as a compressed plain-text adaptation of the Wikisource transcription (Wikisource contributors, CC BY-SA 4.0; [license](https://creativecommons.org/licenses/by-sa/4.0/)). All 48 work pages (scan 5–52), 75,182 characters including tables and notes, are bundled with the app rather than depending on changing rendered HTML at installation. Page proofread levels are 3 or 4, not uniformly validated. The full text is accessible by scan page; bounded substring evidence is included in Burmese review, with historical and non-authoritative labels. The snapshot SHA-256 and derived text SHA-256 are retained. These historical usages require contemporary corroboration; the work is not a modern exhaustive grammar.

### Complete Myanmar Wiktionary native lexicon extract

[its-autumn's structured Burmese Wiktionary extraction](https://huggingface.co/datasets/its-autumn/burmese-wiktionary) from the 2026-08-01 Myanmar Wiktionary dump, pinned at 691f8d535bc35b841b786a97f85d448f91fabb36. The full data and notice were downloaded, hash-verified and imported: **22,191 word/POS records, 20,759 distinct headwords, 28,402 definitions, 22,191 romanizations, 113 IPA fields and 7,821 classifier fields**; an absent definition stays absent. The extractor claims CC BY 4.0; retain the original Myanmar Wiktionary contributors' CC BY-SA 4.0 on definitions and derived corpus data (not a new permissive relicense), and the extractor attribution. Each record provides the original word page and exact source row. Exact lexical lookup and bounded substring hints preserve multiple senses; no segmentation or bilingual correctness is claimed. These counts cover the publisher's complete extract, not all Burmese vocabulary.

### Complete historical Swahili handbook

The full 1894 Edward Steere handbook, revised by A. C. Madan, complements the 1903 Swahili-English dictionary. The original public-domain work contains grammar, phonetics, noun classes, word formation, conjugation, English–Swahili word lists, Swahili–English vocabulary and appendices. The pinned Internet Archive OCR XML and plain text are retained in full, with 490 scan pages, 149,525 OCR word records, and 10,531 conservative headword candidates (4,140 English→Swahili and 6,391 Swahili→English). All pages are indexed, including those that do not yield a headword. These counts describe machine-read historical source material, not modern vocabulary completeness or independently verified spellings. Source and page/line provenance is preserved. Exact directional candidate excerpts are used as bounded advisory evidence for English–Swahili translation; grammar and pronunciation queries can access the original historical context. No OCR excerpt is automatically considered a verified gloss or translation.

### Icelandic idioms and pronunciation

The complete released [Idiomatic Expressions 22.09](https://repository.clarin.is/repository/xmlui/handle/20.500.12537/275) dataset from the Árni Magnússon Institute for Icelandic Studies (authors and license retained in manifest and original ZIP) provides 1,000 bilingual idioms, all nine source fields including case templates, native and target examples, senses and keywords. It represents the full published dataset, not every Icelandic idiom. Exact phrase and template-core candidates are used in English–Icelandic translation; keyword-only matches are restricted to reference inquiries, not translation. Example names must not be inserted into new text.

The full [Icelandic Pronunciation Dictionary 1.1.1](https://repository.clarin.is/repository/xmlui/handle/20.500.12537/331) from Grammatek (CC BY 4.0) preserves all eight overlapping dictionary tables and 58 SAMPA-to-IPA symbol mappings: 421,199 total records. The complete table contains 65,281 data rows representing 48,402 headwords. Two records with unknown symbols retain their original SAMPA but no invented IPA. Original archives preserve all publisher documentation and additional evaluation files. The complete dictionary labels dialect, POS, language, compound and validation status; lookup does not equate a dialect form with a translation.

### Complete Icelandic Wordweb 21.06

The [Icelandic Wordweb](https://repository.clarin.is/repository/xmlui/handle/20.500.12537/117) release 21.06 (Jón Hilmar Jónsson, Hjalti Daníelsson, Þórður Arnar Árnason, Alec Shaw; CC BY 4.0) contains **5,587,609 source descriptions**, including 170,616 Word records, 100,067 MultiWordExpression records, 286,594 lexical senses, 292,087 concepts, 357,744 sense relations, 4,306,151 written representations and 4,033,861 explicit form-grammar links. All source descriptions, including repeated identifiers and other record types, were streamed into the local disk-backed index and verified against the full original 83.5 MB publisher ZIP. The original RDF remains authoritative and is retained. Synonym/antonym retrieval uses explicit source relation categories; grammar lookup uses source-linked features. Identifiers with multiple forms or senses remain ambiguous rather than being collapsed. Bounded translation hints focus on matching forms and are not bilingual translation equivalents. Actual full import, database integrity, and real-word lookups were checked. This is a full source release, not a claim that every Icelandic expression is documented.

### Complete Thai Volubilis Mundo multilingual dictionary

The publisher's entire [Volubilis Mundo v26.3 (November 2026)](https://belisan-volubilis.blogspot.com/) workbook by Belisan (CC BY-SA 4.0, [license](https://creativecommons.org/licenses/by-sa/4.0/)) is pinned to its original downloadable XLSX. All 115,467 data rows and all 35 original column fields are retained. The Thai-headword source includes English (107,653 populated cells), French (69,749), Spanish, Italian, Portuguese, German, Dutch, Norwegian, Turkish, Malay, Indonesian, Filipino, Vietnamese, Russian, Lao, Isan, Korean and Chinese; coverage across these languages varies. Romanization systems, pronunciation, usage, part of speech, synonyms, classifiers, registers, domain, scientific terms and notes remain source fields. The index is a CC BY-SA 4.0 adaptation retaining row-level attribution; no claim that other language columns are independent complete dictionaries. Only Thai-to-associated-language or reverse source rows are used as bilingual candidates; two foreign-language columns are not assumed equivalent through Thai. No workbook formulas or external links execute. Thai text uses the pinned PyThaiNLP NewMM tokenizer (5.4.0) before dictionary matching; absent the runtime, only entire whitespace-separated spans are consulted. The runtime provides fallible TUD part-of-speech estimates, not verified grammar or named entities. The full original Python distribution and its attached source-specific licenses remain installed; it contains CC0 word/syllable/stopword lists, CC BY 4.0 POS models and CC BY-SA 4.0 name lists. Offline and read-only mode prevent remote corpus or unsafe pickle loading. Exact wheel hashes are pinned and the reference installer verifies the tokenizer and the full word/name-list counts.

The complete built-in NICT Thai WordNet database (NICT copyright 2011, full redistribution notice in the PyThaiNLP corpus license) is available for same-sense lookup: 91,073 links, 78,101 distinct lexical forms and 72,208 synset identifiers. The included Thai word list contains 62,106 distinct forms, alongside 9,836 family names, 5,098 female-name entries and 7,124 male-name entries. Name-list matches are evidence of attestation, never automatic named-entity identification. The inventory reports these counts separately.

### Complete DBnary OntoLex publisher snapshot (2026-06-01)

The complete [DBnary dataset](https://kaiko.getalp.org/about-dbnary/dataset/) snapshot, [Zenodo DOI 10.5281/zenodo.21496349](https://doi.org/10.5281/zenodo.21496349), preserves the publisher's 224 archives across 28 Wiktionary editions (eight file types per edition). This is 1,903,141,506 bytes compressed and 36,019,210,667 bytes decompressed. All source files, including publisher-empty archives, are retained with SHA-256 pins and release-date provenance. License: CC BY-SA 4.0; attribution to Gilles Sérasset, DBnary and Wiktionary contributors. The disk-backed derived graph retains the source license, exact RDF predicates, literal text, source-specific blank nodes, language identity, and provenance. It handles native and foreign-language lexical entries, definitions, examples, translation candidates, synonyms, antonyms, grammatical forms, phonetic representations, and the publisher's etymological relations. Not every edition supplies every field or even every common headword; absence is not filled with fabricated information.

The pinned PyOxigraph 0.5.14 parser imports every statement, with individual source transactions and checkpoints so interruption can resume without repeating completed files. Strict validation is the default. Explicit pinned publisher defects (invalid IRI characters, language-tag validation and malformed compound language tags in English etymological labels) are recorded in the manifest. Raw archives never change; malformed compound tags are losslessly encoded for parsing, decoded back into the original tag and excluded from language-specific indexing rather than assigned an invented language. On-disk source/derived size varies by edition; the installer checks available storage conservatively, retains originals and records per-file statement and node counts before marking ready. No paid API or telemetry is needed. Local lookup gives bounded evidence for a particular language pair and preserves alternatives, never asserting that reverse or chained translations are equivalent. Exact source data is not a promise of linguistic accuracy.

Full-source installation was exercised on Irish, Latin, Bulgarian, Danish, Norwegian, Indonesian, Portuguese, Czech, Japanese, Turkish and Chinese, retaining all 88 archives and 31,072,059 statements; 8,456,479 node records and 4,354,143 lookup links were built and verified. Irish core was additionally compared with an independently parsed RDF graph. Actual examples include Irish definitions and pronunciation, Latin-to-English lexical evidence and native Danish and Bulgarian entries, and native-script lexical lookups across the seven additional editions. Japanese and Chinese bounded character-span candidates and Thai tokenized candidates are retrieval hints, not authoritative segmentation. The original Bulgarian edition does not supply the ordinary headword вода in its native lexical index; coverage of a full *published snapshot* must not be confused with a complete dictionary of all human language.

Six additional full publisher editions (Italian, Estonian, Finnish, Spanish, Polish and Dutch) have also been installed and verified against their source-file audits. All 17 tested full editions retain 136 archives, 73,236,104 source statements, 19,405,228 node records and 9,514,411 language/form lookup links. Actual native headword lookups succeeded in all six additional editions. A source-only integration check confirms explicit directional DBnary evidence reaches Cobble’s real translation and review prompt; phrase and single-word retrieval share a bounded budget across the source unit.

The complete Lithuanian, Kurdish, Serbo-Croatian and Russian editions were also installed and verified, including actual native headwords vanduo, av, voda and вода. Across 21 fully imported editions (168 archives), the indexes retain 130,094,751 statements, 33,920,441 node records and 17,419,629 language/form links. The remaining larger editions use the same pinned parser, installer and audit, but have not all been built together on the limited development disk. The normal installation includes all 28 editions rather than silently substituting a reduced collection.

Independent full-file parse audit completed for all 224 originals: 652,268,697 RDF statements and 165,220,693 per-batch source node records. These are graph statement/node counts, not unique words or verified translations. Nine publisher validation defects have explicit exact-file exceptions; only the English etymology file requires the reversible malformed compound-tag encoding. Every source archive has a verified byte length, SHA-256 and full source count manifest. No publisher archive is omitted. The large production index remains a disk-backed installation rather than a giant in-memory model; all 28 editions are included in the normal setup.

All 28 complete published editions have now passed full production-index construction, source-count verification and an actual headword lookup across disposable test environments. In total: 224 original archives, 652,268,697 RDF statements, 165,220,693 source node records, and 85,336,458 indexed language/form links. The last two full indexes were verified on larger hosted Linux disks: Malagasy (28,064,552 records, 12,528,548 links, 8,678,150,144 index bytes; run 52715049414, receipt artifact 18226847623) and English (56,323,500 records, 31,367,198 links, 17,587,691,520 index bytes; run 52706051321, receipt artifact 18226668486). English “water” was retrieved; the original Malagasy edition lacked the requested “rano” headword in its native index, and another attested native headword was retrieved instead. A missing headword is a source coverage gap, not a parser pass on that word. These checks establish complete individual-edition ingestion, not simultaneous installation on the owner’s computer, complete coverage of every dictionary ever published, or accurate translation of arbitrary text. The same full default catalogue remains wired to local installation; independent end-to-end translation tests continue.

### Burmese source review and language-pair routing

Focused native tests revealed substantial errors in the local review layer even where a dedicated translation model produced a useful draft. Burmese source spaces do not reliably delimit words; the bounded lookup now queries installed bilingual word-form indexes in one batched pass, preserving combining marks and prioritizing source positions, with native dictionary candidates as additional context. It reserves separate space for bilingual evidence so monolingual sources cannot displace the entire general dictionary block. General lexical cues for noon/afternoon, elder brother, umbrella and blanket are independently grounded in the Myanmar Language Commission's *Myanmar-English Dictionary* (1993; headwords as cited on the corresponding English Wiktionary entries). These cues distinguish possible meanings, not whole-sentence test answers. Irish and Lithuanian pair guidance now uses the actual source language identifiers (ga and lt) and the English target; source-bound advice is also passed into the general fallback. These are implementation corrections awaiting fresh native translation validation, not proof that the model has learned all languages.

### Specialist-first translation workload isolation

Document and book translations have a dedicated desktop scheduling lane that claims only explicit translation requests in their original conversation, respects project priority and cancellation, and leaves the project worker available. Dedicated translation models supply independent, exact-source candidates. The production native-receipt path uses only specialist inference and deterministic source, alignment, calendar and lexical contradiction checks; the receptionist does not rewrite, rank or veto specialist candidates. Exact independent output or reverse-diagnostic agreement can corroborate a draft, but neither is proof of semantics. If only one candidate has no detected contradiction, it is identified explicitly as an unverified draft; unresolved differences between clean candidates and contradictions in all candidates remain uncertain. Where no installed specialist supports a pair, the separately identified reference-assisted fallback remains available. The project worker is not invoked for ordinary translation. This is not proof of independent human verification or of simultaneous full-speed inference: resource admission still applies, and ambiguous translations remain uncertain. Classical analysis that requires separately requested interpretation uses its own evidence-bound route.

Swahili time expressions are evaluated using the conventional sunrise/sunset-based clock: *saa sita mchana* means noon, not 6 p.m. The source evidence is independently documented in the University of Kansas [Kiswahili lesson 17](https://kiswahili.ku.edu/sites/kiswahili/files/documents/lessons/lesson_17.pdf). Local tests cover the conventional day/night hours, half-hours, before/after/until and unrelated source usages; actual native translation remains subject to fresh validation.

### Constructed languages: Eldamo

The original [Eldamo 0.8.14 lexical source](https://eldamo.org/index.html), Paul Strack (CC BY 4.0; underlying works of J.R.R. Tolkien remain distinct), is pinned to Git revision 35c48268993dcab6365c731d7b04883f3166a644 and exact XML size/digest. The normal offline reference installer downloads and verifies the source and builds a separate lexical index. The actual full source import produced **29,459 short lexical records**, **39,692 structured relationship links**, and 48 publisher language/stage/script labels (42 with indexed lexical entries). This includes Quenya, Sindarin, Noldorin, Gnomish, Khuzdul, Adûnaic, Black Speech, and explicitly separate Neo stages; 5,159 indexed records are in the Neo-Primitive, Neo-Quenya or Neo-Sindarin stages. Longer source passages, compositions, quotation glosses classified as phrases and fonts are not indexed. Publisher reference identifiers and entry markers, stems, spelling, grammatical and phonological metadata, and typed lexical relations are retained where present; these do not establish an exhaustive grammar or canon attestation.

The receptionist supports explicitly named dictionary queries, reverse English lexical lookup and constructed-language translation drafts through the installed reference index. For example, "Translate from Quenya to English: alda" uses an explicit source language rather than guessing a modern natural language, and "Translate from English to Quenya: tree" consults the English gloss index. Unrelated neural specialists are not invoked for these explicit fictional-language pairs. All resulting whole-text drafts remain uncertain; no verified neural specialist or native-language acceptance has been established. Ambiguous "Elvish" is not silently assigned one stage; "Dwarvish" is an alias for Khuzdul. The dataset is substantial but Tolkien did not document every possible grammatical form, especially for Khuzdul. Local real-source lookups verified Quenya, Sindarin, Khuzdul and Black Speech; Neo form provenance remains separate.

### Klingon (boQwI')
The installer acquires and validates the pinned Apache-2.0 boQwI' dictionary archive (David Yonge-Mallo), retaining its license. The local index distinguishes case-sensitive Klingon word forms, including q/Q, D, H, I and S, and preserves affix forms, grammatical category codes, short multilingual glosses and source identifiers. Main and extra/mixed-provenance entries are labelled separately; extended quotations and notes are excluded from the searchable index. The source is not a complete grammar or a validated machine translator. Explicit Klingon source/target requests use this reference with the existing constructed-language route; novel sentence results remain provisional. Klingon content, Star Trek and related trademarks are not licensed by Cobble. Actual pinned archive index: 5,932 lexical records and 79,529 gloss search links across nine glossary languages (links include synonyms, not separate words).

### Toki Pona (lipu Linku) and Lojban (Logical Language Group)

The pinned [lipu Linku dictionary](https://github.com/lipu-linku/sona) (CC BY-SA 4.0) supplies all 366 lexical entries in its source snapshot, 37,617 multilingual gloss links and 164 indexed UCSUR glyph identifiers for sitelen pona. Core, common, uncommon, obscure and sandbox usage categories are retained, along with attributed etymologies, multiple definitions and source metadata. Community coinages remain labelled as such; quoted book text, commentary, fonts and media are not indexed.

The [Logical Language Group's published wordlists](https://www.lojban.org/static/publications/wordlists.html.jbo) have an explicit [public-domain declaration](https://www.lojban.org/static/publications/wordlists/public_domain.txt). The complete six pinned lists retain 14,322 records and 17,564 glossary links: cmavo, English and Spanish gismu glosses, draft lujvo definitions, oblique place glosses and rafsi. They preserve source lines, argument-place structures, grammatical categories, composition, and draft status. Roget-derived files with separate redistribution restrictions are excluded. These counts are source records rather than distinct words. Actual full-source forward and reverse lookups, and Toki Pona glyph lookup, were verified. Neither language has independently verified arbitrary-sentence translation; explicit constructed-language requests consult the reference without silently selecting unrelated neural specialists.

### Na'vi (Wikibooks contributor dictionary)

The normal reference installer now retrieves all seven exact [Na'vi–English dictionary](https://en.wikibooks.org/wiki/Na%27vi/Na%27vi%E2%80%93English_dictionary) chapter revisions, CC BY-SA 4.0, with per-revision contributor attribution and SHA-256 validation. Glottal-series revision 4078871 is used instead of the later corrupted heading. Complete source pages remain intact, including source metadata, grammatical annotations and uncertain forms. The adapted index contains 1,744 lexical records, 2,411 form links and 2,971 English gloss links; 89 example or phrase entries remain in the original but are not indexed. The source distinguishes noun forms, verb infix positions, affixes, pronunciation, source markers and uncertain short plurals. Actual lookups verified pay (water), hawnu (protect/shelter), kaltxì (greeting), and reverse lookup. This is a full import of the seven specified source chapters, not a claim to include all recent Na'vi coinages or to translate arbitrary Na'vi sentences. The larger Reykunyu dictionary has a separate noncommercial license and is not silently included in the commercial-capable default.

Eleven additional pinned Wikibooks chapters cover phonology, nouns, pronouns, adpositions, adjectives, numbers, questions, verbs, syntax, discourse, and the grammatical glossary. The installer preserves the attributed chapter sources and indexes 215 sections/terms with revision and line references. Model-facing excerpts exclude notes, tables, quoted examples and spoken samples. The explicit grammar-question route retrieves relevant bounded evidence; actual plural/dual/trial and verbal tense lookups were checked. This evidence does not validate arbitrary sentences.

### Dothraki and High Valyrian (Wiktionary appendix snapshots)
The bundled, hash-pinned derived CC BY-SA 4.0 archive contains every entry returned by the official English Wiktionary Appendix namespace enumeration for `Dothraki/` (58 pages, 59 senses) and `High Valyrian/` (281 pages, 373 senses), acquired 30 December 2026. Individual records retain revision attribution, source length and SHA-256, lexical definitions, grammatical form markers, available IPA and short etymology. No longer quotations or external media are included. Attribution: English Wiktionary contributors; adapted records under https://creativecommons.org/licenses/by-sa/4.0/ with history at https://en.wiktionary.org/wiki/Special:PermanentLink/<revision>. This is the full enumerated snapshot of these two Wiktionary appendices, **not** a complete dictionary of either constructed language. Licensed larger resources remain to be assessed. Exact lexical, reverse gloss and bounded translation-context lookups are supported; sentence accuracy is not verified.

### Historical regional English and Scots
The full six-volume OCR snapshot of Joseph Wright's *English Dialect Dictionary*
(1898–1905) is pinned by byte count and SHA-256. All 1,100,906 OCR lines are
retained in 34,406 blocks; 35,364 conservative headings are indexed as
**unverified candidates**, with full-text fallback for variant spellings and
damaged headings. Explicit dialect word, grammar, pronunciation and etymology
questions can retrieve source excerpts with volume and OCR line. OCR may be
incorrect; historical regional labels and examples must not be generalized to
current usage, and this is not a modern bilingual dialect translator. Original
published works are public domain; source scan references remain attached.

### Atlas of Pidgin and Creole Language Structures (APiCS)

The default specialist reference install acquires the pinned CC BY 4.0 structured linguistic data from [APiCS](https://github.com/cldf-datasets/apics) (revision `0ee22eaa135186d8cc4936ed6bbbbeb0640f0c93`, [CLDF release v2013.1](https://doi.org/10.5281/zenodo.21359936)). Michaelis, Maurer, Haspelmath & Huber (eds.), 2013, *Atlas of Pidgin and Creole Language Structures Online*, Leipzig: Max Planck Institute for Evolutionary Anthropology. The index preserves 104 variety IDs, 336 features, 1,404 codes, 20,624 feature observations and 18,526 examples (18,525 paired; 76 source language IDs). It supports exact publisher example lookup in both directions and grammatical feature queries. Meta-language identifiers are unspecified in the source, so English-edition translations are identified as such, not treated as guaranteed English or new inferred translations. This is structured reference coverage, not a complete dictionary or proof of translation accuracy. No audio, maps or media are redistributed.

### Okwu African Language Parallel Corpus

Default installation acquires [Okwu v1.9](https://huggingface.co/datasets/Okwu/african-language-parallel-corpus), pinned revision `cd2c94260ba8479daf1f6de8319a50c4ccbf77dd` and the corresponding licence text. CDLA-Permissive-2.0 data, including 30,370 Nigerian Pidgin, 30,439 Swahili and 30,167 Yoruba parallel records; 90,976 total. Each row retains its publisher source, ID, URL if provided, and exact source/translation. All are publisher-validated, not independently certified by Cobble; documented limitations include thin Pidgin renderings, Yoruba diacritic variation and localized Swahili text. No guarantees of broad-domain accuracy. Exact two-way lookup preserves case and tone. No automatic acceptance based on corpus agreement.

### Historical African comparative vocabulary

The default CLDF installation now additionally acquires the complete [Polyglotta Africana v2.0](https://doi.org/10.5281/zenodo.8405204) CC BY 4.0 edition, compiled from Sigismund W. Koelle (1854), *Polyglotta Africana*, London: Church Missionary House, via RefLex. Pinned source revision `dea800ed573fccfef0da4c5bacff6e283184104b`. All 57,593 forms, 319 concepts, and 200 historical varieties (153 ISO identities and 158 Glottocodes) are indexed, with original forms, segments, source variety and scan identifiers retained. Explicit qualified lookup supports `polyglottaafricana:<variety-id>`. Historical attestations do not establish current usage; overlap with Lexibank must not be counted as independent evidence or as additional translated languages. This is a comparative vocabulary, not a comprehensive modern dictionary or proof of accurate translation. Media files are not downloaded.

### Tok Pisin aligned biblical narrative

The default parallel-reference installer includes the complete 1,110-pair English–Tok Pisin Open Bible Stories alignment by Rick Brannan, pinned at `d3678f88e2299e1de64244c55c45f8a1754b4630`. The source JSON is retained verbatim and SHA-256 verified. The text is CC BY-SA 4.0 (Door43 World Missions Community, Tok Pisin translation; the original work by unfoldingWord is available from https://openbiblestories.org; alignment by Rick Brannan). The original Tok Pisin license and manifest identify the source translation and its contributors. The derived bilingual index is under the same licence and retains the source row number. The 1,110 unique, nonempty pairs were all imported and tested for two-way contextual retrieval. Exact query matches and visibly mismatched quantities are excluded from approximate translation hints, which label the biblical narrative domain and retain source/license. The separate Aquifer file is not included pending its individual source/right and row-alignment audit. These are contextual reference passages, not a complete Tok Pisin dictionary or evidence of new-sentence translation accuracy.

### Complete Carnegie Mellon English–Malagasy Global Voices news alignment

The [original Carnegie Mellon ARK release 12.06](https://www.cs.cmu.edu/~ark/global-voices/) collected and sentence-aligned by Victor Chahuneau contains all 3,125 document pairs and 101,208 alignment units. The 7,624,923-byte source is pinned by SHA-256 and retained verbatim; 99,860 distinct paired units are searchable in both directions. Each indexed unit retains the original English and Malagasy article URLs, original document/unit IDs and the declared CC BY 2.5 license. Credit remains with Global Voices authors and translators; the derived index joins grouped sentence units and excludes duplicate pairs, but preserves the original full archive. All rows and both lookup directions were verified against the original download. This is automatically aligned news-domain evidence, not a claim of human-verified translation; approximate matches omit exact source sentences and visibly inconsistent quantities.

### Complete Wolff Cebuano dictionary and grammatical introduction

John U. Wolff's *A Dictionary of Cebuano Visayan* (1972, Cornell University Southeast Asia Program and Linguistic Society of the Philippines), from [Project Gutenberg edition 40074](https://www.gutenberg.org/ebooks/40074), is pinned to the exact 9,406,492-byte HTML original. The original publisher's copyright notice placed the work in the public domain after 1982; Gutenberg terms and attribution remain attached to the source. The complete original electronic edition, dictionary articles and grammatical introduction are retained. The derived index contains 21,714 dictionary articles, 160 grammatical/abbreviation records, and 40,792 searchable form links, including subentries and accent variants. Original article markup, homonyms and paragraph provenance are preserved. Actual full-source lookup and grammar retrieval were verified locally. The reference supports Cebuano (not every Visayan language called Bisaya) and supplies source-bound candidate meanings to specialist inference. It does not certify the accuracy of generated translations.

### Full ILSP Parallel Global Voices multilingual alignment collection

The complete [Parallel Global Voices source collection](https://nlp.ilsp.gr/pgv/), Prokopidis, Papavassiliou and Piperidis (LREC 2016), is pinned per archive. All 756 published pair archives (41 language/script identifiers, including Aymara, Amharic, Bengali, Filipino, Khmer, Malagasy, Myanmar, Odia and Swahili) were downloaded and audited against their original archive README, exact language tags, alignment IDs, scores, byte count and SHA-256. The original 1,079,826,085 bytes contain 8,356,943 automatically aligned units; 8,301,876 distinct pairs are eligible for the derived index. Publisher text attribution to Global Voices authors/translators and CC BY attribution for the alignment collection are retained. Original archives and alignment IDs/scores are preserved; identical pairs are deduplicated only in the search index. Actual complete local indexes of Aymara–English, English–Filipino, English–Myanmar, English–Swahili and English–Malagasy were built and lookup-tested; the remaining audited source archives are pinned for installation, not represented as already installed or verified indexes. Automated alignment is noisy evidence, not a semantic acceptance oracle. Exact test sentences and obvious quantity discrepancies are excluded from contextual suggestions.

### Source-language identification
GlotLID v4 is a separate offline classification model, with 2,581 language/script labels. Its inventory is not a claim of translation support: a label can be identified even if no installed specialist can translate it. See TRANSLATION_NEURAL.md for acquisition, licensing and validation details.

### Complete Open Language Data Initiative Seed reference

The pinned [OLDI Seed dataset](https://huggingface.co/datasets/openlanguagedata/oldi_seed)
(revision `ba216439cfc272bbc940c5ab1cec5556937604a3`, CC BY-SA 4.0)
contains 6,193 English source sentences and 46 target language/script varieties
representing 41 distinct target ISO 639-3 language codes. The collection covers
such languages as Dzongkha, N'Ko, Dinka, Nuer, Kanuri, Shan, Maori, and Tamasheq,
including multiple writing systems where published. Cobble retains the full
pinned English and target files, README and bibliography and verifies their
lengths and hashes; this is the normal offline reference installation.
Wikipedia article URLs, publisher IDs and exact language/script identifiers
are retained for each aligned pair. Duplicate pairs are omitted from the
search indexes only: 284,878 original bilingual alignments yield 284,792
distinct indexed pairs. Source files in the per-pair layout occupy approximately
196 MB before indexing; no weights or source texts are embedded in the app
source repository. Local queries keep explicit scripts distinct and use
Unicode punctuation, decimal digits and script-aware tokenization.
The original authors, translators and Wikipedia contributors are credited
through the source README and bibliography, and the source data and derived
reference indexes remain under CC BY-SA 4.0. This collection is intended for
training/reference, not independent evaluation; it is contextual supporting
evidence and does not establish translation accuracy. New source-only holdouts
must be assessed independently.

### Complete TransNewGuinea.org comparative lexical collection

The default CLDF installer additionally acquires the complete [CLDF publisher snapshot](https://github.com/lexibank/transnewguineaorg/tree/e0385b85b0e8b64f7c6ef2a3d5b68fe667a93571), CC BY 4.0, credited to Simon J. Greenhill (2015), doi:10.1371/journal.pone.0141563, and the original contributors in the included bibliography. All 11 published CLDF/notice files are individually pinned and retained. The full offline index verified 150,505 lexical attestations, 1,067 source variety rows (786 distinct Glottocodes, 640 distinct nonempty ISO 639-3 codes), and 1,101 concept rows. This extends Pacific language reference evidence; these are not necessarily newly covered languages or full dictionaries. The original form, normalized transcription, exact source variety identifier, bibliographic source key and available notes are retained; both source-word and English-concept lookup can use either ISO code or explicit publisher variety (e.g. transnewguineaorg:kuman). Comparative glosses are evidence, not validated contextual translation, and overlapping collections are not independent.

### Complete published Pama-Nyungan comparative collection

The default CLDF installer additionally acquires the complete [Bowern and Atkinson CLDF snapshot](https://github.com/lexibank/bowernpny/tree/0641c6a23e908e4a34eee834e0903e78d4781048), CC BY 4.0, attributed to Claire Bowern and Quentin Atkinson (2012), doi:10.1353/lan.2012.0081, and the listed CLDF contributors. All 16 published CLDF and notice files are pinned and retained. The full local index verified 44,876 lexical attestations and 44,876 associated cognacy records, 190 source variety rows (172 distinct Glottocodes, 144 distinct nonempty ISO 639-3 codes) and 344 concept rows. Original and normalized forms, source identity, source variety and explicitly recorded cognate judgments are retained. Lookup is comparative lexical evidence, not an exhaustive dictionary, current usage, endorsement of a community, or proof of sentence-level accuracy. Only this independently open published collection is included; the separate restricted Chirila database is not obtained or redistributed. Other language resources and culturally sensitive materials require their own source and community access review.

Real-source audit exercised a source-word and English-concept lookup for every publisher variety in these two collections: 1,067 plus 190, all passed. This exposed and fixed a shared qualified-lookup bug: a supplied publisher-specific ID now matches only that exact row, not another variety's overlapping name, ISO code or Glottocode. A separate synthetic collision regression verifies isolation. These are lexical index checks, not independent translation passes.

### Complete published Indigenous American comparative collections

Four further CC BY 4.0 CLDF publisher snapshots are pinned, acquired and indexed in their entirety: [Huber & Reed 1992 Colombian comparative vocabulary](https://github.com/lexibank/hubercolumbian/tree/53b584403e232e3d69b6125c24151f606bf1088b), [Blum et al. 2023 Andean languages](https://github.com/lexibank/crossandean/tree/94ff25ef0037f88afc301f950e56d8b8708e6c21), [Pache 2023 Chibchan](https://github.com/lexibank/pachechibchan/tree/ba9362af2608563e219681c7afcf8874fa08990b), and [Lionnet 1985 Sonoran Uto-Aztecan](https://github.com/lexibank/lionnetyotonahua/tree/e9f01cb9442a282752ea85f8ca8c12224d859f95). Original contributors and complete bibliography/license notices are retained.

| Collection | Forms | Publisher variety rows | Cognacy rows |
|---|---:|---:|---:|
| Colombian | 26,723 | 69 | — |
| Andean | 7,518 | 50 | 7,518 |
| Chibchan | 3,437 | 25 | — |
| Sonoran | 2,870 | 15 | 2,870 |

All 54 CLDF/notice files are individually pinned. Actual local index verification counted 40,548 forms and 10,388 explicit cognate records. The 156 varieties containing lexical entries passed both source-word and concept lookup. Duit, Huetar and Nutabe are metadata-only rows in the Chibchan source; Cobble must not count them as lexical coverage from this pack. Original written forms, source references, cognacy and indications of reconstruction are preserved. Protoforms are not represented as contemporary attestations. These comparative forms are not full dictionaries or independently verified contextual translations.

### Further regional comparative lexical collections

Four complete CC BY 4.0 publisher snapshots are pinned: [hunter-gatherer comparative vocabulary](https://github.com/lexibank/huntergatherer/tree/7b4cae7edd07a1840ec59e062845cf155dc2e932), [Sino-Tibetan comparative vocabulary](https://github.com/lexibank/sagartst/tree/c6df5f38eeef9cf40dbb939e6515f8bf8cd04246), [Bantu comparative lexicon](https://github.com/lexibank/bantubvd/tree/947fcb889f1c362aa409f2fb3ec845bdd473935b), and [Kusunda vocabulary](https://github.com/lexibank/aaleykusunda/tree/09b1e8d0c19e4f9c69352e4abee500212830f396). All 53 CLDF/notice files are individually pinned, preserving the original authors, bibliographies and license notices.

| Collection | Source forms | Publisher variety rows |
|---|---:|---:|
| Hunter-gatherer | 64,607 | 324 |
| Sino-Tibetan | 12,179 | 50 |
| Bantu | 4,256 | 10 |
| Kusunda | 662 | 3 |

The full local indexes contain 81,704 original forms. Source-word and concept lookup checks passed for all 387 publisher variety rows. The Kusunda collection includes an explicitly reconstructed proto source, not three distinct living languages. Source forms, original orthography, phonemic transcription where available, locality and provenance are retained. These collections overlap other references and do not establish contextual sentence translation accuracy or complete dictionary coverage.

### Malagasy PARGRAM reference

The normal classical-reference acquisition includes the complete eight selected
PARGRAM lexical/root tables plus their related text grammar sources, project
readmes and original licence, pinned to revision
`c0dab437c7f1494fa519549f954c8e8958e9d87b`. The separate adapted index is licensed
under the source's Lesser General Public License for Linguistic Resources; its
original source and generated index notice are retained. It indexes 4,852
root/lexical records, including 2,296 records carrying explicitly published
English lexical labels. The reverse index links those exact labels to recorded
Malagasy roots, not necessarily surface inflected forms. Morphological
continuation classes and syntactic categories remain annotations; lookup does not
execute XLE/XFST or claim to perform morphological parsing. Native specialist
translation and book/reference answers receive bounded quoted advisory lexical
evidence. This is one complete source collection, not a claim of a complete
Malagasy dictionary or validated sentence translation.

### Abinal–Malzac Malagasy–French dictionary (1888)

The complete public-domain original scan OCR is indexed as historical page evidence: 844 pages, 535,671 OCR words, 106,301 nonempty lines, 13,098 possible headword candidates. Search preserves page and line provenance. OCR headword candidates and French occurrences are not verified bilingual senses; specialist prompts treat bounded Malagasy headword excerpts as advisory and do not claim English glosses.

### Universal Dependencies Naija-NSC aligned speech text
The complete pinned r2.19 corpus has 9,241 annotated sentences. The derived Nigerian Pidgin–English index preserves all 9,240 records with both publisher-provided orthographic Pidgin and English text (990 development, 972 test, 7,278 training). One record lacks an orthographic form and is excluded, not invented. It retains source, corpus file, row ordinal, CC BY-SA 4.0 license, contributor attribution and revision, excludes speaker metadata and recording URLs from lookup, and is built during ordinary full UD installation without a duplicate download. Exact sentence lookup is bidirectional and advisory; it is not proof of accurate translation on other input. https://universaldependencies.org/treebanks/pcm_nsc/

### Bislama: full Vanuatu spelling dictionary

The normal offline reference stage acquires the complete Government of Vanuatu
Bislama Spelling Dictionary v1.1, published in 2007 and distributed as the
28 November 2015 bidirectional PDFs and ASCII spelling list
(https://bislama.org/bislama-dictionary). All three files are pinned by SHA-256.
The original unmodified GPL-2 files are included in the application source
snapshot at `deepthort_local/reference_source_snapshots/bislama/`, with the
GPL-2 licence text in `deepthort_local/translation_reference_bislama_GPL-2.txt`.
This avoids unreliable publisher responses during installation. The installer
verifies the bundled bytes and each staged copy; a missing or changed snapshot
fails closed rather than accepting altered data.
The index is built from 6,846 dictionary records, independently reconciled
against the English–Bislama edition and spelling list, with 6,634 distinct
normalized Bislama keys, 5,852 English keys and 6,846 reverse links. Each result
preserves the word type, notes and source page in both directions. The original
files, GPL version 2 license and credits remain with the searchable derived
data. Bislama (bi/bis) is not Tok Pisin, Solomon Islands Pijin or another
related contact language; hints do not mix these varieties. Candidate senses
are lexical evidence only, not proof of sentence-level translation accuracy.


### Online translation policy (2 January 2027)

**Internet-first** is the lean option for short public-text chat
translations: request an online candidate first, then obtain an
independent specialist draft of the same source without providing the
online answer to the local model. Agreement is not a quality certificate;
disagreement remains explicit, with both drafts retained. When a provider
is unavailable, use the local route. Unknown source scripts, sensitive
text, long passages and document/book fragment workflows remain local in
this mode rather than silently transmitting contents or splitting context.
Internet-only and internet-compare are separate explicit modes; neither
guarantees accuracy. Before changing a network mode, the owner is informed
that source text goes to the selected provider. A fresh installation keeps
network translation off until the owner enables it.

Other online modes: lexical queries, configured provider comparison, internet-only or internet-compare. These require explicit provider selection and consent. Source text is never sent to an unapproved host.
