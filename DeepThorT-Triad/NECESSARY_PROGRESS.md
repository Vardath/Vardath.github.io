# Necessary Progress — DeepThorTriad

## Continuation handover — 29 November 2026 (user-approved)

**Read first when continuing in a new chat or with a different assistant.** The user's objective, non-negotiable architectural invariants, role-specific responsibilities and detailed acceptance contracts are now in `NECESSARY_REGISTER.md` under Binding continuation brief and Approved advanced reasoning work. Follow those requirements; do not ask the user to repeat them. Repository: `Vardath/Vardath.github.io`, path `DeepThorT-Triad`. Read the current register and the entries below, inspect source, workflow doctrine and CI policy, and verify actual GitHub status rather than assuming this snapshot is still current.

### GitHub task queue and continuation procedure

The register now includes a mandatory nine-step development protocol. At every continuation, inspect the oldest outstanding PR and its exact head/checks; resolve red or cancelled checks; wait for required source and Windows green; squash-merge with expected head SHA; confirm main; update progress; promote the next queued item. Queue tasks in the ledgers with dependencies, not as speculative code changes based on unverified work. While verification runs, non-mutating source investigation and independent documentation are allowed; no dependent implementation or later merge. A queued task is not an active remote job. Only actual GitHub Actions runs are background verification. No claims of autonomous background development, and no new watcher unless requested. Use focused checks when isolated and preserve integration gates when necessary. Check logs/timings for stalls; do not repeatedly cancel/restart a healthy run.

| Queue order | Pass / dependency | State at 29 November 2026 handover update |
|---|---|---|
| 1 | N04 B — PR #407, head `a88f27c5ead3a680e7393add18edc36126273ef7`, run 46253543408 | Green and squash-merged at `f560ab5cbe47ef057178b984227f2ed543a0ce27`; all required checks passed. |
| 2 | Reasoning and workflow handover — PR #408, dependent merge after #407 | Green and merged: run 46254751008, main `106b4fa3e88c070a1d54140bd244ab401272a8bb`. |
| 3 | N04 remaining existing tool contracts and natural-language invocation | N04 G3 green and merged; remaining specialist breadth and native semantic acceptance tracked for N10. |
| 4 | N05 planning reliability → N06 Sentinel → N07 Memory → N08 Granite/Gemma → N09 actual autonomous execution | N05 A–C green and merged; active N06 A — exact independent council evidence and prompt identity. N07–N09 queued below. |
| 5 | N09-R01 → R02 → R03 → R04 → R05 → R06 → R07 → R08 → R09 | Queued after repaired production baseline; follow register's dependency/acceptance details. R09 conditional on measured benefit. |
| 6 | N10 installed end-to-end acceptance, then N11 consolidation | Queued; no premature completion or packaging. |

This is a resume snapshot, not permanently current GitHub status. Recheck on each turn and update the active queue entry, run and verified merge SHA as work advances.

### Resume state at this handover

- N01, N02 A–C, N03 A–B and N04 A: green and merged, through main commit `b15bc3b8efdbbf5f3c5a303b0c32fe58f5f412b5` (PR #406). Physical installed native intelligence and game-present acceptance still outstanding. Existing 365 operation bindings preserved.
- N04 B: PR #407, candidate `a88f27c5ead3a680e7393add18edc36126273ef7`, run 46253543408. Scope, source and native Windows all passed; squash-merged at `f560ab5cbe47ef057178b984227f2ed543a0ce27`. Source provisioning was unusually delayed; final checks passed without cancelling/restarting. The repair fixes actual FLAC/MP3 typed preparation, not a new capability. Installed native semantic acceptance remains outstanding.
- Next after N04 B: inspect remaining N04 gaps (all existing tool contracts, supported formats, exact inputs/prerequisites, specialist selection and genuine natural-language invocation); finish necessary repair work N05–N09 in order. Do not confuse structural CI success with installed model behavior. Preserve existing chat-to-tool/complete-project paths, approvals and role separation.
- New user authorization: add nine advanced reasoning mechanisms to the existing architecture, not more models or UI. These are N09-R01 through N09-R09, staged after the repaired production baseline, then included in N10 live evaluation and N11 consolidation. Existing mechanisms may be repaired earlier under the appropriate N05–N09 item. No reasoning code has been added in this documentation pass. All nine entries are pending audit/implementation and native acceptance.

| Reasoning ID | State | Purpose / primary owners |
|---|---|---|
| N09-R01 | Pending | Metacognition: strategy switching and uncertainty-aware control — JANUS, Sentinel, all roles. |
| N09-R02 | Pending | Symbolic reasoning: deterministic rules and independent consistency checks — Sentinel, Granite, shared. |
| N09-R03 | Pending | Constraint solving: feasible plans, dependencies, resources and requirements — JANUS, Sentinel, Granite. |
| N09-R04 | Pending | Tree of Thoughts: distinct alternatives, evidence scoring, backtracking — JANUS, Granite, Gemma, Sentinel. |
| N09-R05 | Pending | Causal reasoning: falsifiable hypotheses and measured root-cause diagnosis — Granite, Sentinel. |
| N09-R06 | Pending | Reflexion: persist validated corrective lessons and avoid repeated failed approaches — Memory, Granite, JANUS, Sentinel. |
| N09-R07 | Pending | Analogical reasoning: transferable verified solutions with contextual checks — Memory, Granite, Gemma, JANUS. |
| N09-R08 | Pending | Bayesian evidence updating: revise uncertain hypotheses without invented calibration — Sentinel, Memory, JANUS. |
| N09-R09 | Pending, conditional on measured benefit | MCTS/selective lookahead: explore genuine simulated consequences only when useful — JANUS, Granite, Gemma. |

### Reasoning implementation handoff

Existing code inspection confirmed `core_deliberation.py` (eleven-core neural cycles and persistent peer reconsideration), `janus_recursive.py` (deterministic seven-faculty readout), `reasoning_council.py` (separate JANUS/Sentinel inference), `recovery_council.py` (source-bound retranslation), `self_evaluation.py` (acceptance-evidence analysis), `hierarchical_planning.py` and `knowledge_graph.py` (reviewed source-located edges; not proof of truth). Relevant supporting modules include `planning_recovery.py`, `planning_journal.py`, `task_graph.py`, `workflow_graph.py`, Memory index/reranking/consolidation, `supervision_policy.py` and `agent_doctrine.py`. These are a starting inventory, not a claim of end-to-end working reasoning. Audit callsites, actual dataflow and lifecycle before changing them. Do not introduce duplicated frameworks or force every chat through all nine methods. The detailed reasons, approaches and per-item acceptance gates in the register are the binding work specification. Baseline comparisons should measure successful outputs, exact requirements retained, changed decisions from evidence, failed attempts, inference calls, memory and duration; run with game active and verify restart/cancellation and honest failure. No unsupported numerical confidence or proof from model consensus.

### Per-pass recording contract

For every subsequent code pass append: ID and narrow scope; actual root cause/evidence and files/calls changed; why the chosen change preserves the above invariants; tests and results (including failure and corrective commit if applicable); exact PR/run/head/merged SHA; actual native PC evidence or explicit outstanding acceptance; next unresolved item. Check prior green before later code or merges. Keep test scope focused where safe, never weaken necessary gates. Do not create an updater until requested or N11 packaging is due. No other feature development is authorized by this handover.


## Baseline

Main: `5d06d4b0a163f8acf29171b52e41358fcc72f6fe` (prior integration PR #399 passed source and native-Windows checks and merged).

User diagnostic: 29 November 2026 17:10 local. Latest test had 9/17 checks passed, 8 blocked; 27 databases passed integrity checks. 80 memory conversation failures and 9 self-development deferrals in the exported desktop log; historical planning failure also recorded. Role instructions already exist (`triad-doctrine-v2`); actual task execution/role understanding not demonstrated by scripted probes.

## N01 — implementation candidate

- Keep automatic Medium/High CPU and cooperative admission budgets, shared Windows Job Object, real RAM/storage protection, user pause/cancel, and exact authority.
- Remove game-only desktop vetoes for queue, roadmap advancement, recovery, independent roles, native tests, approved tools, research and media.
- Remove game-only JANUS scheduler/process cancellation; retain game detection as observed state. Disk copy remains paced; no indefinite game wait.
- Quiet playtest preempts only on measured critical RAM pressure. Native test must report actual outcome and not relabel backend errors as gaming deferrals.
- Candidate verification pending; review any failed existing expectations and correct them before merge.
- Remaining N01 acceptance: audit remaining modules and real Windows operation while gaming. User PC live inference has not been established by CI.

N02–N11 pending. Do not begin a later change until this candidate is green.

### N01 corrective verification

Initial run 46237858219: source failed on stale diagnostic manifest and CI workflow scope expectations in test_triad_resident.py (not a resource-policy failure). Correct tests to current installed diagnostic contract and focused CI policy. Remove residual game veto from Sentinel independent review, Interface outbox and artificial gaming-only urgency/risk suppression. Add actual game-present approved process fixture and explicitly wire resource/coordinator regression suites to both CI jobs. Broader integration still pending; standalone capability dialogs and specialist hosts must be audited before N01 is complete. No N02 changes yet.

### N01 corrective pass 3

Run 46238261196: actual game-present JANUS subprocess, native-check wrapper and prior resource checks passed; Windows quiet-playtest fixture failed due to short-name versus canonical paths; source queue fixture used a nonexistent project and was correctly blocked by storage admission. Fix both fixture paths. Remove game-only vetoes from 27 specialist dialogs, five supervised specialist hosts, and standalone benchmark game detection (production-worker exclusion retained). Correct old online search and game-detection test expectations. Reserve-based admission now reduces to one native inference slot even below the cooperative memory reserve when a valid sample reports positive available RAM; no extra concurrency, no removal of the real OS job cap. Actual memory allocation failures are not evidence of completed work. Remaining N01 work: verify this candidate and review durable recovery from genuine allocation/admission failures without re-executing previously completed side effects. No N02 implementation yet.

### N01 corrective pass 4

Run 46239018682: source resource/coordinator suites passed; broader source suite failed at test_reactive_interface_v42.py because it still required suppression of a fully reviewed Interface finding during gaming. Correct the fixture to require publication through Front during a game and continued deduplication after restart. Add cancellable bounded backoff for explicit local broker worker_busy and memory_pressure responses at the inference boundary (5/15/30 seconds between retries). Preserve the exact request and output budget, avoid replay of ambiguous transport failures, persist one completed exchange only; ordinary failures still propagate. Actual permanent exhaustion cannot be made successful by retries. Durable job-specific recovery after exhausted inference retries, without repeating completed side effects, is tracked in N02. Verification pending.

## N01 — green and merged

All scope, source (313 steps) and native-Windows (27 steps) jobs succeeded in run 46239486733. PR #400 squash merged at de17297149f48b9a579f0c5f35b8f07e9b3dc061. Physical PC game-present acceptance remains outstanding.

## N02 — runtime repairs, pass A

Source review identifies reproducible failure paths, not a proven explanation of every historical ValueError: conversation recall only deferred schema ValueErrors; native resource/transport errors escaped without durable per-packet retry, and self-investigation inference errors occurred before its rejection handler. Repair both with typed phase/error code diagnostics (no private prompt/reply logging), durable backoff that escalates for the same evidence across changed invalid answers, and exact-scope resumption. Reduce recall packet overhead and use task-appropriate output budgets, including short non-thinking Sentinel JSON review. Keep exact host evidence, schema and authority checks; do not manufacture recall or stage unverified changes. Tests exercise native failure, invalid selection, restart/backoff and recovery. Pending CI. N02 further work: actual planning exhaustion and durable job-specific recovery; use fresh installed diagnostics to establish remaining live causes. N03–N11 pending.

### N02 A corrective verification

Run 46241221146: scope passed; nine selected Memory suites completed on the source runner before the reviewed-install fixture failed on both platforms. The fixture supplied a MagicMock project to actual filesystem admission and still listed gaming as a blocking safety state. Use a real temporary state directory, no project, explicit non-standing policy, and require exact reviewed installation to pass even during gaming. Retain actual low-storage, consent and persistent-audit assertions. No production installation guards changed. Verification pending.

## N02 A — green and merged

Run 46241722463: scope, source and native-Windows passed. PR #401 merged at 65ad35b414105ca917222163129228a524d575ca.

## N02 B — indexed planning recovery candidate

The indexed planner previously persisted attempt numbers but lost the rejection strategy on each invocation. Add exact section/evidence-bound failure ledger with response fingerprints, repeat counts and validator feedback, durable revised prompts and alternating Granite proposal attempts after repeated JANUS failures. Preserve original section and current scope, existing validation and independent reviewer, no build approval, existing 40-call no-progress boundary. Regression exercises rejection, restart and alternate model completion; prior reviewed sections remain unchanged. CI pending. This addresses a source-level recurrence mechanism; native model planning quality requires installed acceptance. N02 C (durable task resumption) still pending.

## N02 B — green and merged

Run 46243964097 passed all jobs. PR #402 merged at ee7c24381640f26b727d3532c3a0e160994f817a.

## N02 C — durable resource resumption candidate

For known inference-only chat/draft routes, explicit worker_busy/memory_pressure leaves the exact request pending with persisted, escalating cooldown (30s to 15min). Same-thread ordering, independent requests, user cancellation and restart remain intact. For supervised ordinary approved source assignments (excluding special corrective retries), defer to the existing checkpoint/grant/graph reconciliation path after 60s, not direct reexecution. Non-inference media, external commands, ambiguous transport and uncertain mutations do not acquire automatic replay permission. Tests cover queue ordering, cooldown, restart, cancellation and checkpoint mismatch. CI pending; actual physical PC resumption and nonordinary execution-stage recovery remain to be evaluated under N09/N10. N03 not started.

## N02 C — green and merged

Run 46244888578 passed scope, source and native-Windows checks. PR #403 squash merged at a83324f628f1fd76e38017fc7895bf5d5d8322a9. Physical installed acceptance remains outstanding.

## N03 A — existing conversation role and persistence repair

Confirmed ordinary user chat and collaborative fallback used the Granite-default client, not the existing JANUS client. Confirmed successful collaborative chat called a diagnostic-only persistence method that rejects normal model output. Route ordinary chat through the existing JANUS client (same transcript, normal history and continuation), retain Granite technical consultation, have JANUS compose the collaborative response and Sentinel verify that response, and persist the result as a normal complete exchange. No new tool, UI, model, authority or feature. Tests cover role routing, exact follow-up history, reviewed-answer persistence and rejection. CI pending; actual native role quality remains unverified.

### N03 A — corrective verification

Run 46246109516 failed the same legacy queue migration fixture on both source and native Windows: its fake response was attached to Granite's former ordinary chat entry point. Bind the fixture to JANUS, explicitly forbid Granite answering that turn, assert the actual response and retain the game-active queue migration assertions. Align the older ordinary-chat GUI fixture to the same routing and continuation contract. No production changes or weakened acceptance in this correction. Verification pending.

## N03 A — green and merged

Run 46246404943 passed scope, source and native Windows. PR #404 squash merged at 100909bc4d9f708ef6a3868d6e769bb00a9397a6.

## N03 B — durable conversational continuity repair

Existing tool and media replies were stored in the durable conversation database but ordinary model inference read only the separate model exchange history; isolated operation selection and collaborative review also lacked prior-turn context. Use exact completed earlier chat exchanges in the same project/thread, including actual operation status and artifact replies, for JANUS conversation; provide bounded whole-exchange evidence to the existing operation selector, typed preparation and collaborative reviewer. No new capability, permission, tool or UI. Future/pending/failed and cross-project turns cannot enter this packet; standalone client calls retain their existing history behavior. Previous legacy-only model messages remain in the transcript but are not authority or a substitute for scoped durable context. Preserve original request and approvals. All 365 existing bindings retained. Regression tests cover restart, scope, current intent, broker payload and operation selection. CI pending; native semantic acceptance remains outstanding.

## N03 B — green and merged

Run 46248163294 passed scope, source and native Windows. PR #405 squash merged at 042dc455617a3c5bf556ffb78a37fdbf99cf5dbe. Windows full integration took 14m32s; its broad conversational/fourth-core batch took 9m47s, including unrelated Git commit (190s) and worktree batch (129s) tests. Shared component changes still require the full gate; isolated capability fixes use exact-diff focused coverage.

## N04 A — existing operation discovery and capability knowledge candidate

Improve existing candidate ranking using actual registry contracts, format and related vocabulary; expose bounded operation descriptions (project/specification/review requirements and default output format) to JANUS selection while retaining exact allowlisted ID validation and all existing approvals. Correct stale read-only chat capability statements, include observed registry count, role responsibilities and relevant existing operation names. No new tool or model. Extend focused CI mapping for the isolated capability-context module and selector tests, retaining Windows checks and fail-closed shared component policy. Tests cover XLSX natural request, contract visibility, non-execution statements and focused scope. Remaining N04 work includes precise format-specific typed operation preparation and native intent/execution acceptance. CI pending.

## N04 A — green and merged

Run 46249837213 passed scope, source and native Windows with focused verification. PR #406 merged at b15bc3b8efdbbf5f3c5a303b0c32fe58f5f412b5.

## N04 B — existing typed preparation format repair

The audio conversion registry's .flac default incorrectly excluded the installed engine's supported MP3 output in conversational preparation. Use the existing audio module's actual FORMATS map, pass it to the model, validate requested format/specification/extension agreement, and retain exact project path checks and existing reviewed execution. Other typed tools retain their current contracts; do not infer unsupported extensions. Regression checks both formats and refusal of mismatched requests without writing anything. No new feature. CI pending.

## N04 B — green and merged

Run 46253543408 passed scope, source and native Windows. PR #407 squash merged at f560ab5cbe47ef057178b984227f2ed543a0ce27. Source FFmpeg provisioning took 12m58s; actual focused suites took 7s. No cancellation or test bypass.

## Handover and queue protocol — green and merged

Run 46254751008 passed; documentation-only PR #408 squash merged at 106b4fa3e88c070a1d54140bd244ab401272a8bb. Nine approved advanced reasoning items and mandatory continuation protocol now authoritative on main.

## N04 C — natural typed operation entry and precise verification candidate

A natural-language request identical to a typed tool label was incorrectly sent directly to the manual JSON picker instead of the existing model-authored specification route. Natural typed requests now prepare from the original brief/history or return concrete missing information; explicit /action and exact supplied JSON paths retain the existing manual path and all approval/validation. No UI, handler or operation removed. Refine CI scope using an AST comparison that masks only the bodies of the three existing typed-preparation functions, preserving signatures, imports and all other code; isolated changes require the existing router/continuity/capability/acceptance suites rather than unrelated real video rendering and FFmpeg provisioning. Unknown/shared changes and changes to the video production path still require their established checks. Selector regression verifies exact scope, fallback and genuine video change behavior. CI pending; real installed semantic acceptance remains outstanding. Next N04 review: short natural follow-ups and specialist contract/attachment handling, actual invocation receipts.

## N04 C — green and merged

Run 46255052886 passed scope, source and native Windows. PR #409 squash merged at 8cfa80ea0706a971275a87ba72bebb816264d6da. Scope selected nine relevant regression suites and excluded video render/FFmpeg provisioning.

## N04 D — contextual conversational operation discovery candidate

N03 B provided scoped completed history to JANUS selection/preparation, but the candidate shortlist was still derived solely from current request keywords. A natural follow-up such as "Now edit it" could miss the spreadsheet editing operation even immediately after spreadsheet production. Pass the existing scoped completed exchanges into candidate discovery. Recognize ordinary temporal connectives, and only use the latest complete exchange for referential requests with an explicit current action verb; historical overlap is bounded and requires the current verb to match the existing operation. No previous action is replayed by "continue", no automatic authority, no invented artifact or new operation. Preserve exact request, installed registry and model-selected action approval. Tests cover contextual ranking, non-action/negation refusal, actual desktop history wiring and selector packet. CI pending. Existing chat-routing verification applies; no unrelated full gate unless exact-diff policy requires it. Remaining N04: specialist input/attachment handling and actual receipts; live semantic acceptance remains outstanding.

## N04 D — green and merged

Run 46255415981 passed scope, source and native Windows. PR #410 squash merged at a4e703e67fe06246bc81ad76f7de8c7b3cd0a0fe. All existing registered operations retained. Native semantic acceptance remains outstanding.

## Model-specific reasoning assessment and handover — approved queue refinement

The Necessary Register now has a detailed Model-specific correction and compatibility programme, subdividing existing work rather than adding competing architectures. Exact configured model profiles: JANUS SmolLM3-3B INT4, Sentinel Qwen3-4B INT4, Granite 4.1 3B code-calibrated INT4, Gemma 4 E2B Instruct INT4 VLM, Memory Qwen2.5-1.5B Instruct INT4. Runtime `2026.4.1.0` per triad_profiles.py. Configured models are not confirmation of installed health. Source evidence: native JANUS appends /no_think; Sentinel thinking uses token threshold >=512; Gemma creative parser already handles thought channels; Memory latent reranking already exists. Preserve pinned profiles and all role boundaries. Queue N04-F/G after E, N05-A, N06-A, N07-A, N08-A/B, then N09 and R01a/R02a/R03a/R04a/R06a as subdivisions of respective advanced reasoning gates, N10-A comparative acceptance, N11. Existing R05/R07/R08/R09 requirements remain. Use selective native thinking only when measured useful; deterministic constraints/validation first; optional Z3 or OR-Tools only if necessary and verified. No generic framework, arbitrary LoRA, model download or replacement. Upstream documentation references, exact motivations and acceptance in register; no reasoning changes implemented yet.

## N04 E — typed attachment evidence candidate

Source inspection confirmed that non-image attachment contents were composed only after the early chat-action route, so typed preparation could select a tool and generate content without reading the user-supplied document. Pass saved text/document attachment paths into the existing typed preparation call; reuse local composed_prompt validation and bounded extraction, label content as evidence not authority, retain exact original brief, reject overflow without inference/truncation, and preserve existing review and no-write preparation. Tests assert actual attachment content reaches the local model packet, oversized evidence does not invoke inference, no input modified or output created, and actual desktop wiring. CI pending. This repair is restricted to existing supported text/document attachments in model-authored typed operation preparation; direct/manual actions, media/project bindings, broader supported formats and final receipts still require audit under N04-F/G. No new features or installer.

## N04 E — green and merged

Run 46256359603 passed scope, source and native Windows. PR #411 squash merged at a9aee44081f6147abd85c3c964c1e1eda2a013db. Model-specific reasoning assessment and compatibility programme is now authoritative on main; native reasoning changes remain queued.

## N04 F pass 1 — typed project and input binding candidate

Confirmed a general-chat typed request previously ran inference before trying to resolve the artificial (general) workspace, producing a misleading specification/path error. Exact typed requests now use the existing project chooser before saving a turn, with cancellation retaining the unsent draft and attachments. Model-selected typed requests already saved in general chat return the concrete missing project prerequisite before inference rather than silently reassigning the saved turn. For actual project preparation, verify the directory exists first, recheck visible path candidates against actual regular project files, existing linked-path protection and inspection exclusions, and validate the output against those same exclusions before any candidate can be saved. Preserve the later existing review's fresh guards and approvals. Regression tests cover general/missing project without inference, chooser cancellation, observed existing input versus excluded/stale/outside paths, output exclusion, and no write. CI pending. Remaining N04 F: audit variable output contracts and exact source input schemas/attachment handling across existing specialist operations; N04 G receipt continuity after that. No new features, permissions, models or installer.

## N04 F pass 1 — green and merged

Run 46256759615 passed scope, source and native Windows. PR #412 squash merged at 66eafdde53a553d8fe69c2f1959492e79fb40042. Native semantic acceptance remains outstanding.

## N04 F pass 2 — direction-specific existing specialist validation candidate

Audited the 188 typed registry entries' names/default extensions and a selected set of existing module contracts. Confirmed two current conversational preparation failures: model_format_conversion.checked requires a second target parameter, and model_format_export exposes review/execute through the same conversion core but no checked function. Generic preparation required a one-argument checked function and refused both existing operations. Bind the exact existing conversion.validation_args for the target determined by the trusted registered module; include the original checked schema and fixed direction in the local model packet, validate actual source format/path/exclusions and fixed output contract before candidate publication. No actual conversion, production model modification, additional model download or authority change; the later reviewed native execution remains unchanged. Tests cover both directions, wrong input format, missing/excluded input, no writes and exact target evidence. CI pending; exact typed-preparation-only diff should use focused conversational suites. Further audit other specialist validator contracts and N04 G receipt continuity before moving to N05. No new feature or installer.

## N04 F pass 2 — green and merged

Run 46258615506 passed scope, source and native Windows. PR #413 squash merged at a4bce51574e5e7ba634130abc9406c7c245cd2d5. Native conversational semantic acceptance remains outstanding.

## N04 F pass 3 — reuse audited specialist source contracts

Inspected actual review/validate functions in existing specialist modules; the conversational preparer checked JSON shape but not mandatory source file contracts, leaving basic input failure until the later review. Reuse the existing common EXTRA declarations for audio conversion, chart creation, SQL query, presentation edit, image upscaling, audio-to-MIDI, OCR, code refactoring, mesh conversion, video interpretation and model quantisation; reuse the explicitly inline workbook input contract for spreadsheet edit/formula. The two weight-conversion directions retain their previously verified contracts. Describe required key and supported suffixes in the local model packet and validate file existence, project scope, exclusions, link protection and existing MAX_INPUT byte bound before preparation completes. Keep later exact-byte and content review, permissions, runtime tool checks and execution unchanged. Tests cover inline workbook contract, multiple SQLite suffixes, audio, missing/excluded/wrong-format/oversized inputs and no writes; update the older audio fixture to supply a real existing input rather than a fictional filename. No actual specialist execution or model modification in preparation. This is limited to inspected contracts, not a claim of complete audit of all 188 typed tools; inspect remaining custom/multiple-source and wrapper contracts, then N04 G actual receipts. CI pending. No new features or installer.

### N04 F pass 3 — corrective verification

Run 46259065084: scope green; source and native Windows failed on the same new real spreadsheet validator fixture because spreadsheet_edit.coordinate imports openpyxl, which the focused jobs did not provision. Secondary leftover fixture assertion was a consequence of that early exception. Move the already pinned spreadsheet requirements (openpyxl 3.1.5 and et-xmlfile 2.0.0) to before the component regression step on both platforms; install only for full scope or focused scope actually selecting test_chat_action_router.py. Remove the later duplicate full-scope install, preserving all full-suite spreadsheet tests and the existing pinned requirements. No new production dependency, no change to production validation, no mocked validator or skipped regression. Fresh exact-head verification required before merge or next dependent implementation.

## N04 F pass 3 — green and merged

Corrected run 46259574457 passed scope, source and native Windows. PR #414 squash merged at 4de186b814a9b9121a418645383202f9e2dc4d2b. Native semantic acceptance remains outstanding.

## N04 F pass 4 — audited additional specialist and multi-source preparation candidate

Reviewed the source of image_composition, scene_composition and video_trimming. Each has a read-only path resolver already used by its reviewed operation; reuse exactly that resolver after checked validation in conversational preparation. Tell JANUS the existing ordered layer/object/clip source contract. Preserve existing aggregate input limits, duplicate handling, exclusions and path protection; do not call review/execute or codecs during preparation. Also verified existing EXTRA contracts for audio source isolation, PDF layout/diagrams/visual quality, database migration, presentation templates, reference music and image motion, plus inline CSV processing/data cleaning contracts. Apply the common existing source guard for those operations. Regression tests exercise the three actual multi-source path resolvers, missing/excluded/wrong-suffix inputs and no writes; previous single-source regressions retained. This is a further scoped contract audit, not proof of all 188 typed operations or installed inference. CI pending. Next prioritize remaining validator-wrapper blockers and N04 G durable actual receipts, avoiding repetitive low-value per-tool scaffolding. No new features or installer.

## N04 F pass 4 — green and merged

Run 46260336131 passed scope, source and native Windows. PR #415 squash merged at 0324df23ba055ac0badf10e05e89442575d730a1. Remaining specialist contract coverage and native semantic acceptance remain open; subsequent spot checks of video_timeline, video_highlights, cinematic_assembly, background_replacement, layered_image, automated_audio_mixing, album_production and multilingual_dubbing found callable checked definitions, not evidence of complete execution. Prioritize actual execution feedback rather than indefinitely delaying N04 G with per-tool scaffolding.

## N04 G pass 1 — durable typed operation action-state continuity candidate

Existing chat invocation returned only a queue acknowledgement; subsequent JANUS chat history never looked up the approved process state. Extend the existing conversation_requests schema with one nullable approved_action_id, no new database or executor. Save the host-returned typed action ID with the existing final command reply, never parse model-generated IDs. On later same-project/same-chat completed-history retrieval, read the exact existing JanusStore action, require matching ID/cwd/kind, report actual status/return code/bounded detail as observed process evidence, never conflate successful exit with artifact quality. Retain original stored conversation, approvals, queue, cancellation and restart handling; unavailable/mismatched records fail closed. Tests use actual durable JanusStore state and ConversationStore reopen, demonstrate pending/failure/success, isolation, no spoofed text binding or repeat dispatch. They simulate process state transitions, not actual production execution. CI pending; shared conversation schema/transition change retains conservative full integration gate. Follow with verified artifact/receipt feedback and crash-gap reconciliation: this pass does not atomically link the action creation and chat update across two existing databases, does not retrofit historical IDs, and covers typed reviewed actions only. Native model/real completed artifact acceptance still pending. No new feature or installer.

## N04 G pass 1 — green and merged

Run 46261045633 passed scope, source and native Windows. PR #416 squash merged at ac69f3471da665e20fdb37b2982e8dd1e0ec4086. Shared schema and transition integration passed. Real native model acceptance still outstanding.

## N04 G pass 2 — bounded typed artifact receipt feedback candidate

Use the existing host-bound action ID and existing process log, not a new executor or database. For up to two newest succeeded linked actions per chat request, require exact typed CLI shape, registered module/script, saved project/plan, approved absent output guard and expected action log under state/janus-process-logs. Read bounded final JSON (no raw log instructions), match exact approved output and reported digest, reuse existing guarded path resolution and stable SHA256 snapshot to distinguish current bytes matching the reported receipt from changed/missing/unsafe outputs and unavailable receipts. Surface bounded reported status/schema and selected existing boolean quality limitations, not a new independent quality certification. Older actions retain observed process states. Regression uses actual existing Word tool review and execution to produce a document, records the result into the expected fixture process log, reopens conversation store and verifies matching, changed/missing, wrong log and mismatched output behavior, no replay. Does not establish production process log immutability, broader arbitrary/non-typed receipt formats, current inspection-exclusion changes beyond approved exclusions, or atomic cross-DB crash reconciliation; continue under N04 G/N09 and live acceptance. Conservative shared conversation integration gate retained. CI pending. No new feature, model or installer.

## N04 G pass 2 — green and merged

Run 46262985868 passed scope, source and native Windows. PR #417 squash merged at 2aa9f250e06cf0db4e17f123b9f3caa49194fe15; main had advanced by two unrelated Scratch Chat commits, verified compare contained only Scratch Chat files/workflow. Native model and actual production process acceptance still outstanding.

## N04 G pass 3 — recover approved typed action origin after interruption

Previously approval transaction could commit an action before its ID was saved into the conversation row. Bind request ID and chat ID on the existing JANUS action insertion itself; optional nullable migration leaves old/manual actions intact, unique request origin prevents a second action for the same saved request. Desktop passes host-owned origin for both prepared and explicit typed routes and checks exact saved responded chat/project before approval insertion. Read-only recovery in later same-chat/project history uses the stored origin if the command reply was interrupted before its action ID was stored, never parses action IDs from prose or repeats execution. Preserve actual state, original user approval, queue, artifact evidence and interrupted-action handling. Tests cover durable stores reopening with deliberately missing conversation linkage, observed interruption, wrong project/chat, uniqueness and approval checks, plus explicit handler argument. Does not retrofit historical origins or guarantee a fresh user request cannot intentionally repeat work; no automatic recovery execution. Full shared storage/integration verification required. CI pending. Next N05 adaptive planning after green and remaining N04 breadth validation tracked for N10. No new features or installer.

## N04 G pass 3 — green and merged

Run 46269979744: scope, source and native Windows completed successfully. PR #418 exact head 4732852ad2bafec76d1393d25582bb15346cda53 squash-merged at 4e11f7297d1aa15c9aca674eb1b00fb576d85dcc; verified main. Real installed model and actual production acceptance remain outstanding.

## N05 A — ordinary planning correction context handoff candidate

Reviewed current workflow doctrine, role bindings, native profiles, eleven-core deliberation, recovery councils, scoped Memory duties, project queues, task/workflow graphs, conversation router, action ledger, specification index, ordinary and indexed planners, and desktop callsites. Ordinary planning already transfers overlong initial prompts or >24 file candidates to the existing indexed planner, but an overlong mandatory revision packet raised a generic PlanError even when indexed handoff was permitted. Retrying could reproduce the same failure. Give that specific context overflow a typed PlanError subclass and route only that exception through the existing IndexedPlanRequired handoff, preserving accepted unapproved candidates and the exact original source. The desktop already catches the handoff and invokes indexed milestone review; preserve its attachment exclusions and independent review. Tests cover accepted partial candidates retained in continuation state, empty handoff, disabled handoff and no extra inference. Changes: agent_plan.py and test_planning_attempts_v15.py. Candidate base 4e11f7297d1aa15c9aca674eb1b00fb576d85dcc. CI pending; use existing scope policy. Next N05 B: audit ordinary planning's fixed small output budgets and evidence-directed role/strategy change, without adding models or increasing the 40-call batch minimum/limit. N06–N09 and reasoning passes remain queued. Native installed intelligence acceptance still outstanding. No new capabilities, UI, authority or installer.

## N05 A — green and merged

PR #419, exact candidate 3df7085800c8023d75c58d03122532083aa49f19, run 46307737695: scope, source and native Windows passed. Squash-merged at b972629da8b57818f2b0796ca1c0eff8900feb58; confirmed main. Installed model acceptance remains outstanding.

## N05 B — adaptive ordinary planning candidate

The ordinary planner's old 384/640/768-token output limit and JANUS-only proposals diverged from the already implemented indexed recovery path. Reuse its progressive 1024-token starting allowance with structural-failure escalation within the native context/transport bounds, and alternate Granite proposals after two consecutive passes closing no validator gap, returning to JANUS on progress or after the alternative pair. Use a role-specific session suffix and do not reuse legacy historical JANUS replies in Granite's alternate session. Existing review, immutable full brief, continuation, cancellation, validator, 40-pass attempt budget, indexed handoff and approval remain unchanged. Add role and objective no-progress count to existing numeric diagnostic evidence. Tests exercise malformed replies switching actual role routing, budget escalation, reviewed output and reset after a requirement closes. Scripted model tests are not evidence of improved native model competence; N10 compares real behavior and resource cost. Changes: agent_plan.py and test_planning_attempts_v15.py. Candidate base b972629da8b57818f2b0796ca1c0eff8900feb58. CI pending.

## Owner-directed accelerated development queue — 30 November 2026

User requests preparation of remaining work and automatic merging after GitHub acceptance to reduce waiting. Queue all remaining investigation/implementation batches in dependency order; prepare independent changes in parallel only if their exact source, acceptance and merge dependencies permit it. Do not treat queued work as implemented, merge on an obsolete base, bypass checks, or merge later dependent changes before their predecessors. GitHub repository metadata currently reports allow_auto_merge=false; native auto-merge cannot be assumed. When automation is available, have it check actual exact candidate head and tested base, all required scope/source/native-Windows jobs, and predecessor state, then squash-merge with expected head and record the merge. Failed/cancelled checks need actual diagnosis and fresh verification. No unrelated repository projects or PRs may be merged by the queue. If base changes, inspect integration and obtain fresh applicable verification before merge. User's request supersedes the earlier manual-only continuation preference, not the green gate or architecture invariants.

| Ordered work | Intended production focus and gate | State |
|---|---|---|
| N05 B | Adaptive ordinary output budget and evidence-directed Granite alternative | Green and merged |
| N05 C | Stable indexed recovery identity across rotating X4 correction targets | Green and merged |
| N06 | A: exact independent council evidence and prompt identity; further review of recovery and execution checkpoints follows | A candidate; CI pending |
| N07 | Trace conversation and job memory duty, scoped recall, cross-project transfer, ranking and checkpoint application; repair observed retrieval or nonblocking handoff faults | Queued after N06 |
| N08 | Audit Granite and Gemma independent preparation, tool contracts, dependency notices and actual task/artifact handoffs; repair existing roles, not add tools/models | Queued after N07 |
| N09 | Trace existing job/task graphs, action authority, actual output/test evidence, failure isolation, self-development and update packaging; repair end-to-end production gaps | Queued after N08 |
| N09-R01–R09 | Follow exact register model-specific reasoning priorities, audit existing implementations first; measure benefit, no duplicate architecture | Queued after repaired baseline |
| N10 | Actual installed five-role reasoning, resource/game-present continuation and genuine artifact acceptance; record evidence, not CI-only claims | Queued; owner PC evidence required |
| N11 | Consolidation, regression review and verified updater only after relevant gates | Queued |

Each section may need multiple scoped PRs; determine exact remaining fixes from its production path rather than inventing a fixed number of tasks. Do not schedule duplicate tests or change CI protections to accelerate merges.

## N05 B — green and merged

PR #420, exact head cf2c2340a712b2e08d7f4ffe8b95d018586ff1da, run 46308190748: scope, source and native Windows all passed; tested base matched main. Squash-merged at f848b1da3c45eebab91348a7479484ea528a070e. Native installed-model effectiveness still requires N10 evidence.

## N05 C — stable indexed recovery identity candidate

The X4 indexed section prompt rotates its target using the persisted attempt count. The recovery identity previously hashed this rotating prompt, so the same section, source, evidence and proposals could acquire a new recovery epoch on every retry. That defeated durable failure counting and Granite alternative selection. Preserve the rotating actual prompt but reconstruct the identity packet with target rotation normalized to zero; retain exact project, inspected evidence, source, prior proposals and amendments. Non-X4 and variant paths retain their existing identity rules. Real SQLite regression drives the production indexed planner through two failed rotating targets, reopens the store, checks Granite on the next attempt, then confirms changed inspection evidence resets the strategy without approving or writing any project file. Changes: specification_library.py, test_source_backed_planning_v57.py. Candidate base f848b1da3c45eebab91348a7479484ea528a070e. CI pending. After green, audit remaining N05 evidence and advance to N06 Sentinel recovery; do not claim native intelligence acceptance from scripted responses.

## N05 C — green and merged

PR #421, exact head 568fb8e80926a298537db4cfdf1816d970de5bf9, run 46308602236: scope, source and native Windows all passed; base matched main. Squash-merged at 311c28cdb9685e7a1b4b7638f804e2f14b6a02c2. N05 source repairs A–C verified; native model effectiveness and real multi-section project acceptance remain outstanding under N10.

## N06 A — exact independent council evidence and prompt identity candidate

Existing council caching keyed the evidence envelope, role/model/runtime/doctrine and token budget, but not the exact review prompt. When callers supplied a changed prompt under the same evidence identity, the cache rejected fresh review indefinitely instead of obtaining a distinct verdict. Bind the exact prompt SHA to the new cache key and durable exchange ID; retain old stored records without reusing obsolete cache identities. Also hash full gaps, saved intentions and inspection evidence in the legacy deliberation path rather than prefix previews; a changed source digest outside the preview must invalidate advice. Concurrent identical requests now return the durable stored verdict, not a losing unpersisted answer. This is a cache/evidence integrity repair, not proof of Sentinel's reasoning quality; input previews remain bounded and advice is not verification or permission. Tests exercise fresh distinct Sentinel verdicts under a shared caller identity, persistent cache reuse after reopening, and changes beyond an inspection preview. Changes: reasoning_council.py and test_neural_council_and_x4_refs_v50.py. Base 311c28cdb9685e7a1b4b7638f804e2f14b6a02c2. CI pending; shared review path retains applicable integration gates. Next audit independent verdict completeness, actual failure-driven recovery and native Qwen3 reasoning-mode selection per N06. No new model, tool, feature or installer.

### N06 A — verification infrastructure repair

Run 46309047029: scope and source passed, Windows provisioning failed three times before any application tests (jobs 141491055480, 141492838698 and 141493966144; Chocolatey package-feed HTTP 504, 503, 504). Repeated retry alone is not resolving it. Preserve full shared-integration verification and actual FFmpeg/ffprobe render acceptance. Use the pinned portable Gyan.FFmpeg 8.1.2 x64 ZIP from its publisher's GitHub release when runner executables are absent; check the exact SHA-256 from the Microsoft WinGet installer manifest before extraction and executable checks. Bounded download retries; fail on a bad digest, absent executable or tool failure. CI only; no changes to user installation, app tool discovery, or tests' behavioral requirements. The full workflow had omitted the actual neural council and recovery suites; explicitly add test_neural_council_and_x4_refs_v50.py and test_recovery_council_v61.py to both source and Windows full integration. Add WORKFLOW_DOCTRINE.md to the documentation allowlist and regression-test it, so genuine documentation-only PRs do not require runtime dependencies. Shared council changes still select full integration. Candidate head changed; obtain fresh exact-head verification, do not reuse the prior source success. Independent documentation PR #423 records the owner's Sentinel plan guardianship clarification; merge after #422, reverify against current main as needed. Next N06 B audits existing durable original prompt, amendment and accepted-decision lineage at actual Sentinel checkpoints. No installer.

Run 46310500233: scope and source passed, pinned FFmpeg provisioning succeeded and the Windows job progressed through application regressions, including the new council suites. Windows job 141495647984 then failed at Tesseract OCR provisioning (Chocolatey feed HTTP 504). Replace the affected CI-only OCR installer path with the upstream Tesseract 5.5.3 x64 NSIS release, pinned SHA-256 from Microsoft WinGet, bounded download retries, silent installation with checked exit status, executable/version and English language-data checks. Retain actual OCR tests and all subsequent native Windows verification. Fresh exact-head verification required. Documentation PR #423 run 46309293368 all jobs passed; retain predecessor ordering. No application change beyond the existing N06 A candidate, no installer for the user.

### N06 B1 — Sentinel live instruction guardianship

N06 A #422 merged f5030d880bdcae4eef47f3aa4fb60ef2060f8d2d after all three checks in run 46311329278 passed; FFmpeg and OCR pinned provisioning passed. Sentinel owner doctrine #424 merged 92cca4a129805f233b8d5b1555c1c5c1cb2011b7 after documentation-only run 46313362458 passed (#423 superseded). Owner wants descriptive updates rather than register IDs alone.

Repair existing workflow_attention: reconstruct original request and append-only amendments from the existing conversation database, validate exact root/current and intermediate request project/chat, parent chain, ordinal, hashes and rendered effective text. Live oversight and recursive core receipts bind the verified lineage; stale or corrupt chains cannot publish an advisory finding. For long revised specifications, prioritize actual newest user amendment and relevant older amendment excerpts ahead of root intent and optional progress/memory; preserve unaffected requirements and distinguish advisory findings from authority. Both JANUS and Sentinel share the authoritative source; Sentinel's independent initiative explicitly checks drift, contradictions and omissions. Regression reopens actual durable conversation/job databases, exercises long multi-amendment input and invalidated intermediate chain. No new database, permissions, model or interface changes. Candidate not yet verified. Subsequent B2 must audit actual accepted implementation-decision and checkpoint lineage (this pass does not solve that), including historical versus active authority, correction routing, and native acceptance. Preserve all existing capabilities and ordered green-before-merge discipline. No installer.

### N06 B2 — Persistent reviewed corrective decisions in live supervision

N06 B1 #425 merged 781ee942dbe381a838767ccda17b4286e7caf0dc after scope, source and native Windows run 46313673870 all passed. This pass reads accepted corrective assignments from the existing authoritative job ledger, checks exact proposal and independently accepted verdict hashes and binds each decision to its job and affected file stage. JANUS reason, guidance, Sentinel review reason, dispatch state and observed step state are available to live review; the complete decision history and current outcome digests bind review identity. A change in reviewed decision or task outcome invalidates stale attention. Consumed is dispatch only, not success, no new authority or user amendment. Invalid receipts cannot produce valid findings. Existing stores, approval and worker dispatch remain unchanged. Regression exercises actual corrective proposal, independent review, reopen, requeue, consumption and tamper rejection. Candidate requires green verification. Remaining work: persist actual worker selection reasons, inspect result/checkpoint linkage to verify effectiveness, role doctrine and correction delivery; native acceptance still required. No installer.

### N06 B2 verification and owner architectural clarification

PR #426 exact head 1be8fc388a3e79b3a93ee9d4f197c9cfa423a3de, run 46315538771: scope, source and native Windows all passed; merged 0487581a8c67c212983355feea3e4427f1917012. Owner clarified fully autonomous collaborative development team and original GPT API reasoning now handled by local SmolLM3/Qwen3 within preserved JANUS/Sentinel cognitive societies. Documented in register and doctrine; no runtime changes in this documentation pass. Next code: durable worker task-selection reasoning, then verified correction efficacy and delivery. Native acceptance outstanding.

### N06 B3 — Worker task selection continuity

Owner doctrine #427 passed run 46317955815 and merged 20a1c51dbe2bdae6882a9904a69bd64a3784c213. Found real desktop selection path (desktop_app.py in application root): previously a live log only. Persist admitted choice atomically with exact Granite assignment in existing task graph database; validated reason, origin (actual model or host fallback), exact attempt/contract, approved scope and file identity. Read by both live cognitive societies; bind supervision identity to changes in choice and observed assignment/step state. No new grant, scheduling path, inference, database file, or false claim of successful output. Old stores/no choices remain valid. Test real admission, restart, stale review, invalid target and corrupted receipt. Verification pending; corrective efficacy and native acceptance remain outstanding.

### N06 B4 — Exact corrective attempt outcome attribution

#428 first run 46318755285 failed restart fixture (JobStore pauses interrupted running jobs); corrected fixture asserted pause then existing resume, exact head 56f520b1e52b16288e442db549f516500d0a177d passed run 46319023805 scope/source/Windows and merged 25122733513847de568e0ffa6c013dd85f2a341b. B4 records a hash-bound link to the actual admitted Granite production attempt in the existing corrective consumption transaction. Desktop supplies exact attempt; scope checks include contract, job, step and assigned state. Historical unlinked consumption is explicitly unknown. Live supervision reads exact attempt state and matching graph artifact receipt, never interprets unrelated later attempts, dispatch or a saved source receipt as verified runtime success. Changes invalidate stale supervision. Regression tests wrong attempt, dispatch and subsequent abandoned retry despite another same-contract attempt. Remaining: explicit verified behavioral outcome attribution, correction delivery and native acceptance; no installer.

### N06 B5 — Stable test observations for exact corrective artifact

#429 verified all checks in run 46321330135 and merged d192faaeaae88c3db4eb12bab10e853a69fbeeb5. Main also contains unrelated Scratch Chat updates; branch from current main f093760fe1770d6b2257428221fe5219b7effe1a. Bind actual autonomous test completion to existing graph lease, stable before/after inputs, approved file hashes, graph identity, command/output fingerprints, exit code and assurance. Retain in existing graph DB; expose latest matching historical test to both societies only when exact corrective attempt's saved artifact receipt still matches. Do not infer correction-specific causal success from suite outcome or static audit; no extra test invocations or new execution authority. Missing/changed baselines produce no new observation. Regression uses actual assignment, existing graph lease and recorded failed test, then changes approved artifact receipt and rejects stale attribution. Further work: correction-specific requirement/test linkage, terminal recall and delivery of precise corrective guidance, native acceptance. No installer.

### N06 B6 — Named requirement evidence reaches live supervision

#430 all checks passed run 46346671067, merged 4f4a4b4cc92284e9a3aac065b624f44f4de2f54a. B6 binds the already-persisted named test trace to its exact graph test observation by fingerprint after checking job, source baseline, command/output digests and exit code. Live JANUS/Sentinel scope observes the newest matching receipt, exact specification and trace, checks current protected source hashes, and exposes declared requirement test states (failed, linked_tests_passed, written_not_confirmed, no_linked_test), counts and unlabelled candidates; failures prioritized. Stale/unmatched/invalid evidence is explicitly unknown, not an interruption of production. No semantic or causal correction proof, no new test executions, no parallel store. Regression uses actual graph/lease and trace, named failure and missing test, changed sources and mismatched trace/specification. Remaining: deliver actionable scoped findings to next existing production/recovery decision, then Memory and specialist intelligence. Real native acceptance still outstanding; no installer.

### N06 B7 — Deliver supervisory findings to existing repair reasoning

#431 passed scope, source and native Windows run 46350654256 and merged bd2fa3a10b935c4d4cd4f83ce225dce561bef655. Found exact phase-key loss when existing scheduler claims waiting_repair -> running. Reconstruct previous phase key only from current identical specification, progress, lineage, decision and named-test evidence; recent independent Sentinel/JANUS advice is advisory, never authority. Read current named failure/coverage evidence even without completed independent inference; prioritize it and Sentinel guidance ahead of optional memory/repository context. Wire existing repair worker, JANUS retranslation and independent Sentinel reframe to exact same bounded supervisory context, bind reframe receipt identity to it, retain existing final Sentinel review and source validators. No new inference or execution paths; existing candidate and prompt limits retained. Regression verifies actual job phase transition, both neural prompts (scripted council), wrong spec and changed progress rejection. Native acceptance and any further delivery gaps remain outstanding; next audit production focus (explicit graph selection can differ from first planned step) and independently persistent Memory. No installer.

### N06 B8 — Supervise the actual admitted production stage

#432 all checks passed run 46357548300 and merged 2dc07a75ba1e13b71871a4e94f90b4e575a6559f. Existing attention inferred first planned file even when independent dependency-ready Granite selection admitted another. Read exact active assignment contract from existing graph ledger, validate job, project, chat, approval, graph, target and original/description digests; prioritize that stage and bind attention identity to actual attempt. Reject stale or different-stage advice. Separate governed memory from independent role/peer advisory lines, preserving whole bounded context even when memory returns no records; use in existing file production, staged decomposition and Sentinel review. No additional role, inference cycle or authorization. Regression creates two independently ready approved steps, admits second, checks correct focus and delivery without memory, abandons attempt and rejects old advice. Remaining: ensure pre-admission observations can be carried safely into a matching admitted contract without weakening freshness, inspect specialist/Memory retrieval and native acceptance. No installer.

### N06 B9 — Preserve relevant pre-admission reasoning

#433 exact run 46360378215 scope, source and native Windows all green; merged 5c4692c09f1661f9b13ccf42bd62d3d7ac05abf4. Admission binds actual attempt and selection, invalidating previous attention/preparation receipts even for identical first planned target. Recover only matching prior identity for first admitted attempt of previously focused stage; only admission/own selection fields differ, preserve all plan, progress, lineage, correction and named-test hashes. Prior advice labeled advisory, current role findings supersede it. Integrated core advice requires complete prior Interface turn; Granite preparation additionally rechecks existing approved source observations and exact stored receipt. No carry to a different selected stage or later retry, no new execution or inference path. Regression uses real graph, grants, selection and attempt, demonstrates delivery then rejects changed preparation bytes and retry. Prior society findings remain advisory, not actual runtime or source proof. Next: audit role doctrine runtime and Memory duty delivery; native acceptance pending. No installer.

### N06 C — Runtime role doctrine reflects owner instructions

#434 passed all scope, source and Windows checks in run 46363421334; merged 564521f11a5a6c65a96ab1e6427e520829b50080. Existing host-owned agent_doctrine.py v3 aligns all five native role prompts with owner clarifications of 30 November: autonomous useful output from conversation, preserved independent eleven-core societies, Sentinel persistent original/amendment/decision guardian, independent Granite/Gemma investigations and tool choice, mandatory nonblocking Memory to both societies. Compact replacement rather than appended large prompts; existing binding and inference paths, role names, capabilities and grants unchanged. Fingerprints change by design; stale review caches must not be reused, outstanding old contracts may require existing reconciliation/re-admission. Existing structural doctrine test checks all actual role bindings, preserved caller messages and bounded policy. Native comprehension, performance and end-to-end acceptance unproven. Next N07 independent Memory intelligence and cross-project transferable evidence. No installer.

### N07 A — Scoped independent Memory delivery

#435 passed scope, source and native Windows run 46365126206; merged 7166663cbea177099146603c78d04f688d91b6cc. Found global report cap applied before filtering active job in workflow attention: unrelated recent projects could hide valid memory. Query exact job/request before bounded report selection; preserve existing global observation for diagnostics; read-only revalidate durable receipt and underlying evidence, isolate malformed individual reports. Bind actual scoped reports into live attention identity and use captured packet reports, so relevant newly arrived/removed findings reopen or invalidate stale reasoning. No new neural requests directly, independent memory queue and resource controls unchanged; ordinary role attention can reconsider on changed evidence. Regression populates four other valid reports and confirms scoped delivery and evidence removal invalidates older decision. Remaining: actual selected-stage lookahead, cross-project transferable verified observations without leaking original requirements, ranking and native acceptance. No installer.

### N07 A corrective check and owner clarification

Run 46367927234 failed source and Windows coordinator imports due to an accidental residual comprehension line after replacing the old global Memory filter in workflow_attention.py. Removed that exact line; do not bypass tests or merge before the corrected head is green. Owner clarified that N09 must investigate real reasoning and conversational plugins/extensions for the exact installed AI models, to improve understanding both human and peer communications. Added N09-R10 and explicit compatibility/evaluation requirements to Necessary Register, with upstream OpenVINO structured-output and DSPy reference candidates, not installations. Preserve existing five-model native architecture, no model weights changed. Continue N07 in sequence; N09 research/benchmark and N10 native acceptance remain outstanding.

### N07 B1 — Assignment-aware anticipatory Memory lookahead

#436 corrected head 34d2b7f95fb3f2ab67740bbedda36b167c9d1d55 passed scope/source/Windows run 46368421311, merged 08adda57b6a1b9ff8f47c4a3240f4e1314e8521e. Existing Memory discovers first two planned stages by sequence, which can miss selected independent production or its prerequisites. Share existing exact graph validation and ready ranking via read-only connection; actual validated active assignment first, dependency-ready ranked work next, remaining approved stages only as anticipatory research. Existing durable duty identity, fair replay and late scope-bound recall preserved; no graph writes, new scheduler, permissions or foreground inference. Unreadable graph falls back to approved sequence for research only. Regression uses actual explicit graph, dependency order, independent assignment, restart and abandonment. Existing pending duties remain fair rather than evicted; later audit queued priorities, report relevance and watermark updates. Native acceptance pending. No installer.

### N07 B2 — Fair priority dispatch for Memory duties

#437 verified scope/source/native Windows run 46371242049, merged 5bb121776fbdc471c5d6e7cd677710b513d3a330. Assignment-aware discovery alone left older durable offers and observer FIFO ahead of urgent recall. Reserve one priority offer for freshly discovered first stage of running/blocked/recovery/verification work when batch has room for fair offers; remaining offers rotate as before. Single-slot operation stays fair. Refresh priority on re-offer without changing identity, retry or admission; alternate urgent versus oldest eligible recall at real observer dispatch, preserve backoff and durable records, no interruption of active inference. Bounded scan coverage and a full in-memory queue can still delay an urgent duty; no eviction or new resource limits added. Regression covers live running job against older offers, fair rotation and cancellation plus dispatch/backoff. Native quality and cross-project transfer pending. No installer.

### N07 D — Owner-authorized dual Memory instances (queued)

#438 exact head e40948628dcd5cef7d051b3d45dcb3434c68b2ac passed scope, source and native Windows run 46378362023; merged 5c061eb8a21601eaf36a4e2d9ddf0f97f28148b2. Owner explicitly requested adding independent autonomous long-term Memory and on-demand short-term/requested Memory as two instances if viable. Registered N07 D1 feasibility, D2 actual routing/role split, D3 acceptance after N07 cross-project transfer, before N08. Five unique pinned artifacts, up to six processes; shared model files and knowledge store, independent locks/contexts/queues, existing caps and no gaming block. Existing estimate 850 MB files and 3 GiB per-worker cap; second instance actual working set and native fit unknown. Earlier no-sixth-model instruction superseded only for this exact instance. Native acceptance now includes six-instance target if feasible; no runtime modifications or installer in this documentation pass. Continue N07 C after green.

### N07 D4 — Conditional Memory scaling investigation (queued)

#439 documentation-only head adc26901a586723bf12ee5a17bd008c85ac1eae1 passed scope/source/native-Windows run 46379136554, merged c4356b6b378c6337e12aa2297c7034fee347ba16. Owner considering eight workers if duplicate Memory instances are viable. Registered staged feasibility for four Qwen Memory faculties: requested/working, anticipatory, consolidation, associative transfer. Shared knowledge/model files, independent contexts, no additional unique model artifact; benchmark 2→3→4 instances for actual benefit and capacity before permanent expansion; 12 GiB aggregate Memory caps, not actual measured usage. Preserve dual-instance D1–D3 sequence, investigate D4 conditionally, confirm final deployment. No runtime changes; N07 C remains next after documentation gate.

### N07 D2–D4 — Owner clarification: shared Memory governance (queued)

Owner confirmed all additional Memory faculties should follow the current recall route, with administrative relevance assessment before findings influence work. Existing Sentinel relevance review and JANUS coordination retained; independent retrieval, shared evidence and scoped advisory delivery, no new gate or foreground wait. Add explicit D2/D3/D4 and N10 acceptance of useful/irrelevant/conflicting findings. Documentation only; no runtime changes. N07 D1 candidate remains predecessor.

### N07 C1 — Cross-project historical named test observations

#440 documentation head b27b51ca7534d7761d587c1d8d9ae5b8d2b710bf passed scope/source/native-Windows run 46379624327; merged ab5496d6eef885477fb4f50296f664a2014bfd9d. Owner agreed four-faculty conditional scaling entry; D1–D4 remain after C. Cross-project recall previously offered historical user statements only, not observed technical outcomes. Extend existing conversation Memory selection with up to two historical named-test observations from bounded completed approved foreign project jobs, exact prior draft identity, independent workspace, completed verification and trace fingerprint, current source check at independent discovery, technical test identifier overlap, no raw foreign prompt or source code. Existing receiver labels separate historical observation from requirement or current proof. Foreground only rechecks selected exact stored completion/trace, not foreign file tree, so changed files invalidate fresh selection at next independent scan; old observation remains historical until reselection, not proof of present correctness. No new authority, inference call, database or model. Real local unittest fixture with graph/trace/completion, candidate selection and stale/tampered proof tests. Scope initially recent completed Python named test receipts in ordinary drafts only; broader transfer and actual production usefulness still outstanding. Native acceptance pending. No installer.

### N07 C1 — corrective verification

Run 46380237410 failed both source and Windows Required component regressions because the newly authored fixture compared identical constants, correctly rejected by existing behavioral test validation. Replace fixture with two approved source files: actual JSON vessel ownership serialization/restoration function and unittest importing and asserting its output. Record both source hashes in the existing graph and verification baseline. No validator weakened, no production code changed in this correction. Corrected head must pass before merge. N07 D still queued.

Run 46383727374: real ownership serialization test and named receipt now pass, but the new fixture omitted the mandatory source_evidence argument to TaskGraphStore.test_finished, causing both required component regressions to fail. Pass the already constructed exact snap (attach_verification result), matching the production graph contract. No production or gate changes. Corrected candidate requires all green before merge.

### N07 C2 — Consume refreshed Memory findings at production checkpoints

#441 corrected head 2de8345b55f9ecd27d748e3789161a2040f721cb passed scope/source/native Windows run 46384323711; merged a025fa8806f1dc29a7905ba3fc627a776e3c7a9e. Actual source generation queued independent recall but used empty implementation return from _governed_memory; guard only detected later Memory findings, then passed old context. Refresh current read-only Memory, scoped supervisory and peer advice at actual production/review callsites, use same bounded review snapshot to decide prior-intention reuse and to invoke Sentinel, avoid double append exceeding 600. Permit actual Granite recipient, retain Sentinel independent review. Reserve one complete fitting Memory record before allocating residual advisory space; supervision first among remaining lines. No new inference, store, grant, model or scheduler. Real-store regression covers newly arrived and removed evidence, scope cancellation, complete bounded record and competing long peer line. A very small budget or large required source can still omit optional advice; no truncation of authoritative input. Cross-project named-test observation currently delivered through conversation planning; broader verified production transfer still pending. Native intelligence pending. No installer.


### N07 C3 — Cross-project named-test evidence in active production (candidate)

#442 exact head 21ab37f64fa565a895851c6c2449fded2e643f8f passed scope/source/native Windows run 46386483953; merged 35fd304368944098a7acd7bbc61427da0b81d803. Extend existing C1 named-test verifier to exact approved production scopes, independent discovery and selected durable reports; foreground revalidates selected record identity and topical overlap only, no foreign source tree validation or new inference. Both societies and actual Granite/Sentinel advice checkpoints consume historical observations, never current proof or authority. Regression extends actual executed ownership test fixture to approved target, durable report, no foreground foreign source scan, both recipients, irrelevant focus and invalidation. Scope is recent named Python tests, not broad analogical proof; model usefulness/native acceptance still unverified. Candidate requires green source/Windows before merge. Next review any remaining C integration gap then N07 D1. No installer.

Pre-verification fixture review: corrected production duty resolver to return the actual (request ID, original prompt) pair required by MemoryDuty._current. No production or validation changes. Only the corrected candidate is eligible for merge.


### N07 D1 A — Native Memory instance feasibility measurement (candidate)

#443 corrected head d2280197e74f7cc64deb2e5639f437189b8f7905 passed scope/source/native Windows run 46389495783; merged 01fc3b183c27fb928a9f477cb977351f45c4762e. Reviewed triad_server, triad_job, native worker, profile, cache and resource policy: broker currently has one memory_child and one memory role inbox; fixed worker command already supports distinct capped processes using same pinned read-only artifact. Introduce explicit isolated Windows probe (memory_instance_probe.py CLI, desktop stopped) using existing automatic root cap, model group, per-worker 3 GiB nested cap, exact same model files and 4096 context. Measure actual process private commit/working set, startup, fixed recall correctness/latency, sampled aggregate and admission-aware one vs two instances. Concurrent dispatch is not proof of overlapping generation; sum working sets can double-count shared pages; isolated result is not full-team capacity. No production broker change, extra model, permission or installer. Native owner execution and D1 full-team admission assessment remain outstanding. Source regression checks serial admission and fail-closed root. D2 production split requires measured feasibility; no eight-worker deployment claim.


### N07 D1 B — Full-team native feasibility diagnostic (candidate)

#444 exact head 1a782ea1c584e0cf8477bbb16c1bda6c579f9c16 passed run 46394798269 and merged 7bc29f3c0fbb088da687683b81612d1b596cb509. #445 docs passed run 46397472244 and merged c81ce2dfdc967d30c28e09774403a8ca75d9203b; owner requires shared Sentinel relevance governance for every Memory faculty. Add optional --full-team to existing isolated probe: reuse native protected worker startup, cache allocation, Memory and Gemma admission; measure three baseline language workers and two distinct Memory processes sharing model artifact, actual exact Gemma MIDI with all five text workers resident; sample private/working set, aggregate root historical peak, CPU/admission, recall and language before/after. No additional text generation during Gemma task, no production scheduler change, no claim of simultaneous six-way inference, full desktop or role-governance acceptance. Run on actual Windows installation with desktop closed using memory_instance_probe.py --desktop-stopped --full-team; state/memory-full-team-feasibility.json is evidence, not CI proof. Existing isolated diagnostic still available. D2/D3 remain contingent on native measurements; do not assume fit or alter production caps. No installer.


### N07 D1 C — Collect native feasibility evidence through ordinary diagnostics (candidate)

#446 exact head 2ee5420c7085f1f3dccdbc9747ae24e458159ea8 passed run 46399571902, merged 8abd1bd89cbdaa9b3cbe2f32d0ec888ffa5dbb28. D1 hardware evidence remains outstanding; no D2 activation based on CI alone. Extend existing Export diagnostics to include fixed, bounded, exact pinned-revision/runtime feasibility receipts, retaining numeric observations and fixed statuses/identities but excluding model paths, free-form errors and arbitrary text. Regression exercises normal ZIP export, useful measurements, private-field exclusion and rejection of wrong revision. Owner-device commands from updated installation with desktop stopped: `python memory_instance_probe.py --desktop-stopped` and `python memory_instance_probe.py --desktop-stopped --full-team` using the application's installed Python; then reopen and Export diagnostics or share the two state JSON receipts. No new workflow scheduler or model deployment. Actual receipt inspection is the remaining prerequisite. No installer.


### N07 D1 D — Conditional scale measurement preparation (candidate)

#447 head 459620ac665e377efa8c3ff406b25613d770751e passed run 46402910827; merged 6f5a1b4ef7e462893b08019a0de767f323546262. Owner reiterated four Memory instances remain the target. Prepare D4 diagnostic only, not D2/D3 bypass or permanent deployment. Explicit --desktop-stopped --scale-memory option runs full-team native diagnostic in fresh capped roots for 2, then 3, then 4 Memory workers, stopping on first nonpassing result; old later-stage receipts cleared. Same four fixed synthetic recall cases per count before/after actual Gemma task; all resident PIDs distinct, shared exact weights, existing caps/admission, actual root peak and per-process metrics. Export fixed stage receipts. Does not demonstrate role-specific production benefit or six/eight-way concurrent inference; full D2/D3/D4 role-specific acceptance remains. Actual device measurements still required. No installer or production role split.


### N07 D2 — Four production Memory workers for owner hardware test (candidate, 1 December)

Owner superseded the staged deployment prerequisite: configure four Memory processes now, fresh installer, no unrelated repairs. Same Qwen2.5 pinned artifact and existing MEMORY_SELECT / MemoryObserver / Sentinel governance path, independent protected native processes with round-robin selection of available workers, distinct logs and process receipts. Existing shared resource cap and each 3 GiB Memory child cap retained; measured admission can block individual starts and degraded residency is reported. Existing role/authority and Memory stores unchanged; no separate specialist queues or databases. Run latest test now checks all four actual production PIDs and a correct recall per process through the original route. Regressions cover four starts, real broker dispatch to four fixture ports, and partial-residency rejection. Candidate requires scope/source/Windows checks; installed hardware test outstanding. Four specialized duty assignments and benefits are not asserted by this shared-pool deployment. Next: inspect owner's diagnostics before continuing Necessary work.


### Owner installed four-Memory receipts and correction A — 1 December 2026 (candidate)

Owner archives DeepThorT-LatestTest-20261201-140026.zip and DeepThorT-Diagnostics-20261201-140056.zip: 607.71s; 13 passed, 1 failed, 3 blocked. Four native Memory PIDs 61596, 63796, 41544, 63288 resident; counts 1/1/0/0; third native RuntimeError, fourth not reached. Live recall incorrect/invalid selection, production review TimeoutError after 180.31s, Gemma measured headroom blocker. All 26 DBs intact. JANUS replies 151.4s/133.6s, one CPU thread, negligible broker admission; asynchronous Memory overlapped second reply. Owner requests real capabilities, persistent authorized account connections, removal of unnecessary restrictions and moralizing, PC-wide background operation during gaming. Explicitly preserve output budgets and continuation. Candidate A adds source/registry-grounded account facts, role instruction, explicit service access routes and GitHub connection initiation. B–E queued in register; existing provider-token persistence and native failures remain unresolved. No model weights, output limits, Memory routing, resource caps or installer changes. Native/provider acceptance pending.
