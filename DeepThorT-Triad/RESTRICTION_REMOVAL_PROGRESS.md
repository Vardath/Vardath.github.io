# DeepThorTriad — Restriction Removal Progress Ledger

Companion to [RESTRICTION_REMOVAL_REGISTER.md](RESTRICTION_REMOVAL_REGISTER.md). Established 29 November 2026. This ledger records evidence, not promises. Update the relevant row after each implementation pass, then append a dated entry with the exact commit/PR, tests, result and blocker. Do not mark a row complete on the strength of a source edit alone.

## Current position

**Predecessor verification:** PR [#385](https://github.com/Vardath/Vardath.github.io/pull/385) merged as `8341297015864f599d7003971e3cdb9f8534167c` after run [#1765](https://github.com/Vardath/Vardath.github.io/actions/runs/46211563521) passed all scope, source and Windows jobs. RR-01 first implementation now in [PR #387](https://github.com/Vardath/Vardath.github.io/pull/387), head `0e5bc2baa7b6e9adaf0a0a6820e9b875b9b07558`, verification pending.

**Closure count: 0/8 fully accepted.** Earlier implementations are credited below, but their remaining acceptance criteria have not been met. This count does not mean none of the restriction-removal work has been implemented.

| ID | State | Existing implementation/evidence | Next action |
|---|---|---|---|
| RR-01 | Implemented first pass; verification pending | Expanded output budgets and transport; measured native generation metadata (fcad143, 2befb16); incomplete client continuation hook deferred in PR #385. | Verify PR #387; review near-full-context fallback and native long-response behavior. |
| RR-02 | Partial | Existing source range assembly; per-file repair quotas removed (3676557); exact traceback-linked Python span repair (06da2ff, db424d8, 9be6fef); reviewed-generation quota change (2b6d56f). | Remove eight-unit decomposition ceiling, page interface evidence and validate multi-unit assembly. |
| RR-03 | Partial | Earlier indexed-plan and requirement provenance quotas removed (historical register). | Inspect ordinary planner and implement automatic indexed transition and durable milestones. |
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
