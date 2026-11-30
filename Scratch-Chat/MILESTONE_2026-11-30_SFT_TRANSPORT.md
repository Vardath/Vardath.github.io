# 2026-11-30 — supervised checkpoint transport

Verified run 46266696296 completed successfully, but previous conversational score was 0/4. Its transport smoke used the legacy checkpoint, not the supervised checkpoint. Commit b55cbb0db122fa37c7e65ad7393117a40ea33542 changes the subprocess to load dialogue-sft.pt and records the checkpoint name in the transport report. The workflow push triggers a bounded CPU experiment; completion is not yet verified. This tests the provider protocol, not the actual DeepThorT consumer.

Dolly remains quarantined: the earlier review recorded 14,996 pairs, 263 heuristic privacy flags and one exact duplicate pair. Source-specific licensing and privacy admission remain unresolved. Do not bypass quarantine. Prioritize an independently reviewed external corpus and training-only tokenizer, then independent contamination checks and original-weight training. No GPU allocation or new semantic result is claimed.
