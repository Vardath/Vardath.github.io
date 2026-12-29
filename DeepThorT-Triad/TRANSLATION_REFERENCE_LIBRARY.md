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

The normal **Install AI** setup includes the starter library and full structured archive, with their download/storage requirements visible in the setup approval. To install or retry the starter alone, explicitly request **Install translation reference library** from ordinary Cobble chat. To retry the full archive separately, request **Install full translation reference library**. The approved install uses the existing resource-capped child process.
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

The starter installer additionally obtains the pinned [World Atlas of Language Structures](https://wals.info/download), v2020.6, CC BY 4.0, and builds a local grammar/phonology typology index. The entire source dataset is cited, with observed values and supporting bibliography; it is not a complete grammar textbook. The verified development index contains 76,360 observations over 192 features for 2,654 language varieties. Examples include word order, negation, vowel/consonant inventories, pronouns and grammatical gender. Chat queries and established source-language translation review can retrieve this evidence; ambiguous dialect names are not guessed.

The optional full archive installer retains the exact 3,082,476,978-byte Wiktextract English Wiktionary dump (1 October 2026; extracted 30 October), verifies the SHA-256 in the source manifest, and creates a compressed, checkpointed, language-specific SQLite index. A cancelled import can resume; unfinished indexes are not considered installed. The source archive and derived index require extra space. The full dump covers far more lexical records and languages than the starter packs, but still does not establish complete grammar or all meanings in any language.

The starter library also installs selected commercial-use-compatible
[Open Multilingual Wordnet v2.0](https://omwn.org/) data. The archive is
checksum-pinned and component-specific licenses/citations/notices are retained
with the semantic index. Only explicitly reviewed lexicons are indexed. The
development import verified 16 lexicons, 591,576 synsets and 1,119,182
form-to-sense links. Synonyms belong to a particular documented meaning, not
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
