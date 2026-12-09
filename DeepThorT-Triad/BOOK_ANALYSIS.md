# Read books with Cobble

In a chat, use **Attach files** to select TXT, Markdown, reStructuredText, DRM-free EPUB, DOCX, or PDFs with a text layer. Ask normally, for example:

- “Index these books.” This imports the books without generating a summary.
- “Compare the attached books and explain how the character changes.”
- “What does the author say about migration in the books?” This searches the indexed passages in this chat without reattaching the files.
- “Summarise the whole series.” This processes every indexed passage in batches before combining findings, so it can take much longer than a targeted question.

The collection is private to the selected chat and kept locally. Later messages can add books to the same collection. Reattach an updated edition at the same path to update the index. Answers list source locations and excerpts. These are model interpretations, not independently verified claims. An indexed book can still contain extraction gaps (e.g. images or a missing PDF text layer on some pages).

Limits: 8 files per message, 64 per chat, 24 MiB per book, and 1,500 pages per PDF. ZIP and extracted-text limits also apply. DRM, scanned-only PDFs, and image-only book content are not supported. Convert those to a readable local text format first.

Say “Stop book analysis” in the same chat to stop a reading job. Completed indexing and model exchanges remain saved so sending the same question again can reuse completed reading passes. The books are never run as code.
