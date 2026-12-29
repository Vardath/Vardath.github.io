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

## Intelligence integration scope

The exact tested-tree selector now maps the pinned intelligence package manifest, fixed private-runtime probe, existing library modules and their consumers. Localized evaluator changes select the evaluator suite; shared intelligence installer/runtime changes select the affected library, host, installation, memory/reasoning and diagnostic contracts. Changes exclusively inside the existing chat candidates or multimedia install_plan function are checked by AST comparison, and select relevant host regressions without unrelated MP4/GUI/full-matrix tests. Any unrelated or unknown changed module still retains the full fallback. Native intelligence smoke is a separate selector output, independent of full mode, and always installs hash-pinned binary packages into the private Windows runtime and exercises them when an intelligence package path changes. Explicit full dispatch or missing diff still requires native smoke. Focused host tests are not repeated inside the native smoke step. New library modules need explicit dependency mappings. The full integration suite remains available for shared runtime changes and phase/release validation.

### Intelligence wheel pin preflight

For a PR changing `requirements-intelligence.txt`, the scope job checks only added or changed exact pins against official PyPI release metadata before native verification. Verify non-yanked wheel digests, applicable Windows x64 CPython 3.10–3.13 compatibility, and Python requirements. Audit implementation changes recheck a small sample of previously repaired pins. This is a lightweight dependency preflight, not a substitute for existing hash-enforced native installation and execution. Unrelated changes do not fetch release metadata; no user-runtime or model changes. Metadata service failures remain actionable CI failures rather than silently bypassing hash verification.
