# Read books with Cobble

In a chat, use **Attach files** to select TXT, Markdown, reStructuredText, DRM-free EPUB, DOCX, or PDFs with a text layer. Ask normally, for example:

- “Index these books.” This imports the books without generating a summary.
- “Compare the attached books and explain how the character changes.”
- “What does the author say about migration in the books?” This searches the indexed passages in this chat without reattaching the files.
- “Summarise the whole series.” This processes every indexed passage in batches before combining findings, so it can take much longer than a targeted question.

The collection is private to the selected chat and kept locally. Later messages can add books to the same collection. Reattach an updated edition at the same path to update the index. Answers list source locations and excerpts. These are model interpretations, not independently verified claims. An indexed book can still contain extraction gaps (e.g. images or a missing PDF text layer on some pages).

Limits: 8 files per message, 64 per chat, 24 MiB per book, and 1,500 pages per PDF. ZIP and extracted-text limits also apply. DRM, scanned-only PDFs, and image-only book content are not supported. Convert those to a readable local text format first.

Say “Stop book analysis” in the same chat to stop a reading job. Completed indexing and model exchanges remain saved so sending the same question again can reuse completed reading passes. The books are never run as code.

## Draw up a passage-aligned translation

Ask “Translate this book into French” with a supported book attached, or
“Translate the indexed books into French” in their existing chat. The app uses the
local model and saves a private HTML draft, with the original and translated
fragments side by side, their source locations and the indexed edition's hash.
This is a draft, not a certified or independently checked translation. The report
counts ambiguous and untranslated fragments separately and covers only the
indexed text (not scanned pages, illustrations, or inscriptions).

Say “Stop book translation” in the same chat to cancel. An interrupted export
is not published. Repeating the same request against the same editions can reuse
completed model passes. Reattaching a new edition while work is running will
prevent publication of a stale draft.

If an approved local OPUS-MT specialist is installed, Cobble first checks source
language evidence with the pinned offline py3langid identifier (BSD-3-Clause;
original BSD-2-Clause). It asks the local planning model to select the matching
pack or decline to general translation. Ambiguous, mixed or unsupported evidence
uses the general draft path. The identifier is not a translation or a guarantee
of language accuracy, and nothing is sent to an external language service.
