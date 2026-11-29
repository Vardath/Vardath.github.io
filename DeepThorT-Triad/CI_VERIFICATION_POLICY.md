# Necessary-only CI verification

Routine PRs compare the actual tested merge tree to the pull request base SHA. Previously the push-only `github.event.before` value was empty on pull requests, causing the full fallback on every pass. The restriction ledger was also missing from the documentation allowlist.

- Documentation-only changes: no application/runtime tests.
- Known isolated components: only mapped regression suites, on Ubuntu and Windows. A changed mapped test alone runs that test. Mixed known components combine their necessary suites without duplicates.
- GUI-only changes: only existing GUI regressions.
- CI routing changes: selector regression tests and a small source-generation smoke suite to verify the focused execution path.
- Unknown or shared changes (desktop composition root, native worker, transport, shared runtime dependencies, unclassified fixtures): conservative full integration fallback until a defensible narrower dependency mapping is established.
- Explicit workflow dispatch: unchanged full integration suite, for final phase or release validation.

All required tests must pass before merging. Skipped tests are not claimed to have passed on the new revision. Add or refine exact component mappings as dependencies change. Never choose scope using commit-message assertions or arbitrary skip flags. A failed or missing comparison, unclassified change, or missing selected test must not silently produce a green scoped result. Full integration and actual native-model/owner-device acceptance remain distinct evidence.

The full matrix is retained, not deleted. Routine localized work must not repeatedly install OpenVINO, FFmpeg, OCR or document dependencies or exercise unrelated application capabilities.
