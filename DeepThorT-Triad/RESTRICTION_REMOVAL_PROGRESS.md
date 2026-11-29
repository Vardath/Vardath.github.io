# DeepThorTriad — Restriction Removal Progress Ledger

Companion to [RESTRICTION_REMOVAL_REGISTER.md](RESTRICTION_REMOVAL_REGISTER.md). Established 29 November 2026. This ledger records evidence, not promises. Update the relevant row after each implementation pass, then append a dated entry with the exact commit/PR, tests, result and blocker. Do not mark a row complete on the strength of a source edit alone.

## Current position

**Predecessor verification:** #385 merged at `8341297` (run #1765 green). Register and ledger #386 merged at `2d18bba` (run [#1767](https://github.com/Vardath/Vardath.github.io/actions/runs/46213906898) green). RR-01 #387 merged at `26dab31` (run [#1766](https://github.com/Vardath/Vardath.github.io/actions/runs/46213885653) green). RR-02 first pass #388 merged at `0a3617d` after [run #1768](https://github.com/Vardath/Vardath.github.io/actions/runs/46215452791) passed all jobs. RR-02 multi-packet planning #389 merged at `60c37b5` after [run #1769](https://github.com/Vardath/Vardath.github.io/actions/runs/46217845036) passed all jobs. Adaptive fragment generation #390 merged at `9742cc0` after [run #1770](https://github.com/Vardath/Vardath.github.io/actions/runs/46219861364) passed all jobs. Necessary-only verification #391 merged at `3f72ea3` after [run #1771](https://github.com/Vardath/Vardath.github.io/actions/runs/46221375256) passed its focused jobs (324 unrelated workflow steps skipped). RR-02 dependency evidence and aggregate review #392 merged at `6d014c1` after focused [run #1772](https://github.com/Vardath/Vardath.github.io/actions/runs/46221778198) passed both platforms (324 unrelated workflow steps skipped). Exact named-function boundary #393 merged at `35ed85f` after focused [run #1773](https://github.com/Vardath/Vardath.github.io/actions/runs/46222101662) passed both platforms. RR-03 handoff foundation #394 merged at `a2c64d2` after focused [run #1778](https://github.com/Vardath/Vardath.github.io/actions/runs/46224549311) passed both platforms. Desktop routing pass pending verification.

**Owner-directed change of priority:** Stop expanding restriction-removal passes. Existing capabilities must be connected to real workflows. Run latest test now targets installed functional diagnostics; use actual Windows reports to repair observed defects. Restriction automation paused.

**Closure count: 0/8 fully accepted.** Earlier implementations are credited below, but their remaining acceptance criteria have not been met. This count does not mean none of the restriction-removal work has been implemented.

| ID | State | Existing implementation/evidence | Next action |
|---|---|---|---|
| RR-01 | First pass verified and merged; native acceptance outstanding | Expanded output budgets and transport; measured native generation metadata (fcad143, 2befb16); incomplete client continuation hook deferred in PR #385. | Review near-full-context fallback and actual native long-response behavior. |
| RR-02 | Five passes green and merged; native acceptance outstanding | Existing source range assembly; per-file repair quotas removed (3676557); exact traceback-linked Python span repair (06da2ff, db424d8, 9be6fef); reviewed-generation quota change (2b6d56f). | Native semantic completeness and large individual new-fragment generation remain unverified. |
| RR-03 | First handoff pass green and merged; desktop routing verification pending | Earlier indexed-plan and requirement provenance quotas removed (historical register). | Verify automatic desktop routing and single-section milestone handoff; implement active multi-section provenance reconciliation and retain attachments. |
| RR-04 | Partial | Durable recall rejection/backoff (6850bb0); entire-history candidate search (9180ef2); diagnostic callsite reporting (8f31d81); relevance-based context correction in PR #385 (f0d5436). | Page historical retrieval and non-duty queues; validate durability and resource use. |
| RR-05 | Partial | Pinned GitHub source/update preparation and reviewed owner-approved install (historical register); self-investigation rejection recovery (dcb7a6a). | Expand exact-range investigation and verify self-update/restart/rollback on Windows. |
| RR-06 | Partial | Earlier full-document memory-admitted ingestion (historical register). | Implement disk-backed passage indexing and resumable evidence retrieval. |
| RR-07 | Open | Existing multimedia capabilities; long-brief and multi-unit scaling not yet verified. | Audit production paths, implement ordered multi-unit continuation and applicable output checks. |
| RR-08 | Partial | Automatic resource policy retained; graduated cache admission and fallback (5978d6f, c3435ca); expanded internal transport (44d8b9e, cdab5f9, 006a123, f1d3838). | Inspect operative admission/queue recovery and remove task-loss restrictions without bypassing hardware caps. |

## Progress entries

### 2026-11-29 — Register initialization

- Owner approved the eight remaining areas as a finite completion queue, followed by one final audit.
- Historical inventory retained in the register for traceability.
- Previous verification attempts corrected a client syntax error, stale media inspection expectations, irrelevant history admission, self-investigation rejection/retry assertions, Windows SQLite fixture cleanup and stale source-security finding-count expectations. See PR #385 and its Actions history for individual commits and results.
- Latest observed run #1765: scope and source successful; Windows in progress. Await current head's result, correct failures, then merge only when eligible.
- This documentation pass is isolated from the running verification branch to avoid restarting that run. It changes no application code, tests, model configuration or installer.
- No native owner-device long-context or self-update acceptance claimed. No installer generated.

### 2026-11-29 — Predecessor merged; RR-01 first pass

- #385 green and merged at `8341297`.
- RR-01: `238cd6a` continuation helper; `2528c6c` scripted regressions; `cddef0f` client integration; `2d17440` ordinary desktop chat routing; `fab72c5` CI inclusion; `0e5bc2b` transcript and structured-role isolation test.
- [PR #387](https://github.com/Vardath/Vardath.github.io/pull/387) opened from the verified main baseline. Tests added but not yet reported passing; no merge. Actual native Windows long-response validation remains outstanding. Exact continuation cannot guarantee semantic completeness, and near-full input may prevent a continuation packet from fitting.
- No other RR item started in this pass; no installer.

### 2026-11-29 — Register and RR-01 merged; RR-02 first pass

- #386 and #387 fully green in source and Windows CI, then merged at `2d18bba` and `26dab31`. The intervening register changes were documentation-only. Actual native long-response completeness and near-full-window recovery remain outstanding; RR-01 is not yet fully accepted.
- RR-02: `5d82336` removes the eight-unit cap and selects exact relevant working-context records; `93f2f4a` applies the mechanism to structured documents and removes the old plan-string cap; `68768a4` and `b5b8051` add scripted forty-unit Python and forty-five-unit JSON assembly tests, context-selection and long-line reconstruction coverage; `433351c` adds both suites to source and Windows CI.
- Complete plans and observed declarations remain available to assembly; selected context explicitly identifies omissions, and whole-output syntax, duplicate detection, approved scope and review remain in place.
- Still outstanding: true multi-packet planning for plans that exceed a model window, retrieval of omitted dependency evidence on demand, fixed retry/fragment/review packet limits, and actual model-dependent large generation. Tests added, not yet verified. No claim of complete RR-02 acceptance.
- No installer.

### 2026-11-29 — RR-02 first pass merged; paged planning

- #388 fully green (source 311 and Windows 25 successful reported workflow steps) and merged at `0a3617d`.
- `0612849` adds ordered multi-packet Python planning with exact accepted-prefix identity and complete per-page review; `acc00e0` shares the mechanism with structured source; `2305776` preserves the exact envelope and detects repeated validation failures.
- `2c877b3` and `606ded7` add scripted multi-page plan assembly, duplicate-page recovery, stagnation rejection and immutable structured-envelope tests. Already included in CI by #388. Results pending.
- Durable council exchanges are keyed to exact packet evidence; accepted pages are reconstructed by replay and revalidation rather than trusting an unverified partial plan. Native semantic completeness, arbitrary-size individual goals/fragments, remaining fixed generation retry limits and complete dependency retrieval remain outstanding. No claim of full acceptance.
- No installer.

### 2026-11-29 — RR-02 paged planning merged; adaptive generation

- #389 fully green (311 source and 25 Windows successful reported workflow steps) and merged at `60c37b5`.
- `48cbc17`, `0cc5f9c`, `aed3214`: remove two-attempt fragment quotas across existing-range, new Python and structured generation; request native-admitted output instead of 768 tokens; replace fixed 2,400-character fragment and 7,500-character request guards with materialization/transport budgets. Retain complete-source validation, review, cancellation and evidence-based stagnation handling.
- `6f4f812`: tests for recovery beyond two rejections, larger valid fragments and repeated invalid candidates. Verification pending.
- Individual fragments still require native-window admission; omitted dependency retrieval, large review packet handling and real-model acceptance remain outstanding. No installer.

### 2026-11-29 — RR-02 adaptive generation merged; necessary-only CI

- #390 green on source and Windows and merged at `9742cc0`.
- Owner requested only necessary verification on development passes. Root cause: PR scope used the push-only event.before SHA, and localized restriction-removal paths were not recognized.
- `d446277`, `291f430`, `c0d9c63`, `5a4df76`: exact tested-tree diff, known component suite selection, docs-only register/ledger routing, focused runner on Ubuntu and Windows, selector regressions and CI policy. Full verification remains available explicitly and for unresolved shared/unknown dependencies. This change does not claim skipped tests passed.
- CI change verification pending. No installer.

### 2026-11-29 — Necessary-only CI merged; RR-02 dependency evidence and review

- #391 fully green in focused source and Windows CI, merged at `3f72ea3`. Routine localized passes no longer execute the unrelated integration matrix.
- `19a8fdc` and `63cfd65`: implementation models can explicitly query omitted previously observed interfaces and structured records, with exact paged evidence and a digest; no invented interfaces or write authority. Repeated queries trigger rejection/recovery. Retrieved evidence is a bounded current packet, not an unlimited model window.
- `7d2745b`: replace Sentinel's aggregate 280,000-character review ceiling with materialization admission, and iterate every exact candidate portion rather than allocating a full chunk list. Per-call packet limits and independent acceptance remain.
- `fded904` and `3872d6f`: focused regressions for omitted dependency recovery, exact multi-page reconstruction and reviewing beyond the former aggregate limit. Verification pending. Actual model-dependent completeness, native-window behavior and large individual fragment decomposition remain unverified; no full RR-02 acceptance claimed.
- No installer.

### 2026-11-29 — RR-02 dependency evidence merged; exact-range boundaries

- #392 fully green in focused source and Windows CI and merged at `6d014c1`; 324 unrelated workflow steps skipped.
- `e4fe2b3`: split editable packets at the precise AST-derived named-function endpoints, including decorators; use physical Python newline offsets, retain surrounding bytes, and bind durable range decisions to exact offsets and source digest. An unambiguous named target no longer authorizes a packet extending into neighbouring functions. Unnamed/ambiguous goals retain the existing full-file range inspection and review path.
- `5d9123c`: regression coverage for neighbouring byte preservation including CRLF and a Unicode line separator within a string; and a named function spanning more than eight packets. Focused verification pending.
- Existing tests cover multi-unit plans, adaptive retries, dependency retrieval and review coverage. Actual model-dependent semantic completeness and native-window behavior remain outstanding; do not claim arbitrary individual newly generated functions always fit a single model window. No installer.

### 2026-11-29 — RR-02 exact boundaries merged; RR-03 handoff foundation

- #393 green in focused source and Windows CI; merged at `35ed85f`. RR-02 source implementation passes are verified; native model acceptance and new fragments exceeding a native window remain outstanding.
- `0642748`: opt-in typed indexed-planning handoff when ordinary reviewed file candidates exceed the single-job 24-file limit or the initial packet cannot fit. Retain all structurally validated candidates without treating them as approvals.
- `689034c`: durable overflow draft storage uses materialization admission instead of a 24-file persistence limit; exact project/request/evidence/context identity remains unchanged. Restart recovers the same candidate list without repeating inference.
- `2914b96`: regression coverage for 30-file handoff, changed-request isolation, restart and oversized initial packet. Focused verification pending. Desktop automatic routing and exact-section provenance reconciliation are the next pass; the opt-in mechanism alone does not change existing desktop routing.
- No installer.

### 2026-11-29 — RR-03 handoff foundation merged; automatic desktop routing

- #394 merged at `a2c64d2` after focused run #1778 passed source and Windows. Corrected old planner-client fixture (`3cd05ac`), removed unnecessary full-desktop startup from fallback-approval regression (`f53609d`), canonicalized Windows workspace identity for indexed-draft probes (`271acd8`), and scoped specification-library tests (`969467e`).
- `7e10d4a`, `38f15a2`: durable request/project/chat/evidence-bound transfer of all ordinary file candidates. Single exact original section is independently reviewed for every candidate before attaching exact provenance. Multi-section transfer retains all candidates and refuses approval while any candidate is unresolved, without silently substituting or dropping paths.
- `dfac5d4`, `92d1417`: desktop dispatch catches typed overflow, automatically routes oversized eligible planning inputs to indexed review, resumes durable handoffs, and keeps the explicit attachment guard. Existing ordinary conversation and manual approval behavior are retained.
- `2473b1f`, `259f48e`, `8b0b708`, `f7eb68f`: tests for real desktop routing without Tk/model startup, 30-file milestone creation, exact source review, durable restart, review rejection, and unresolved multi-section preservation.
- `beab9d4`, `b95cc77`: exact base/head comparison limits the desktop routing change to known planning regions; unrelated desktop changes retain full fallback. Verified unchanged signature outside those regions against the actual predecessor. Scoped regression verification pending.
- Remaining: active reconciliation of candidates against multiple sections (current pass blocks rather than loses unmatched candidates); attached-document indexed planning, native model acceptance, and subsequent RR-03 quota audit. No installer.

## Update template

For subsequent passes, record: date; RR-ID; exact changed paths and commit/PR; implementation and retained constraints; targeted test command/run and result; integration/Windows evidence; blocker; next action; state (open / partial / implemented, verification pending / verified / merged / accepted). Keep earlier entries; record corrections with new evidence instead of overwriting history.

## Final closure checklist

- [ ] RR-01 accepted
- [ ] RR-02 accepted
- [ ] RR-03 accepted
- [ ] RR-04 accepted
- [ ] RR-05 accepted
- [ ] RR-06 accepted
- [ ] RR-07 accepted
- [ ] RR-08 accepted
- [ ] Final restriction audit recorded
- [ ] Predecessors verified, integration CI green, changes merged
- [ ] Actual Windows/model-dependent evidence recorded or outstanding limitations explicitly disclosed
- [ ] Owner confirms phase closure
