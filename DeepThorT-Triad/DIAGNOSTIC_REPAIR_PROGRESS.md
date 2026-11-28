# Windows diagnostic remediation — 29 November 2026

Source: owner export DeepThorT-Diagnostics-20261129-085642.zip; acceptance janus-pass193-native-benchmark completed 2026-11-28 14:12:03 UTC. Evidence: 21 passed, three failed, one blocked. Native outputs excluded from export; do not infer whether failed arithmetic was malformed or numerically incorrect.

| Item | Evidence | Repair status |
|---|---|---|
| Planning limits and domain | Indexed requests repeatedly exhausted 224 tokens; standalone game misrouted to X4 | Candidate in PR 383; green pending |
| CPU | All four resident text workers log one CPU thread | Hardware-scaled startup thread count, Gemma allocation, shared OS hard cap unchanged; Windows retest required |
| Memory | Ownership selection invalid; independent memory acceptance blocked | Complete council responses (remove 1800-character truncation); larger specialist budget and changed-prompt format recovery; strict relevance/ID/provenance oracles unchanged; native retest required |
| Granite | Five-role stage implementation invalid structured reply | Explicit complete score schema; independently decoded artifact oracle unchanged; native retest required |
| Benchmark | All arithmetic trials failed; JANUS selection also failed | Clarify JSON contract; log malformed vs valid-but-wrong outputs, preserve exact expected values and 24 trials; native retest required |
| Native context | 4096-token configured window | Independent role cache targets, metadata/headroom-based admission and bounded startup fallback implemented; actual larger native context must be tested on Windows. |
| Background cognition | Recorded cycles not proof of useful reasoning | Correct 180-second timeout versus broker admission/inference budget; renewable crash-expiring per-role lease; preserve full replies; retry invalid core JSON with unchanged evidence; native retest required. |
| CI routing | Repeated unrelated checks | Conservative documentation and presentation-only routing; all mixed/shared/unknown changes run existing full matrix. Push-only verification and manual full verification; no pull-request event runs; cancel superseded same-ref runs; source/native job names retained. Branch-protection settings inaccessible; confirm merge gates. |
| Acceptance | Native tests failed on owner PC | Must repeat on actual installation after green and update; fixture passes alone do not demonstrate model correctness |

OpenVINO threads are set at pipeline construction; this change is not per-call thread resizing. Existing dynamic admission and Windows CPU ceiling continue to respond to gaming. No benchmark expected answer or acceptance condition weakened; no inference result fabricated. No new installer until verified.

CI classification deliberately treats desktop_app.py and lattice_ui.py as shared/mixed code, not pure presentation. No existing regression steps deleted. On unclassifiable diffs or manual dispatch run the complete suite. Background counts remain distinct from valid neural turns; no claim of increased cognition quality until native acceptance.

## Per-model cache candidate
- JANUS and Granite target 32768 tokens, Sentinel 16384, Memory 32768 subject to its existing dedicated 3 GiB limit; Gemma has a separate VLM-managed cache, not the text scheduler. No incompatible VLM scheduler override. Gemma 16384 remains a target, not implemented or verified.
- Actual resident text profile chosen at broker startup from installed model geometry, root CPU/commit and physical availability, reserve for all weights/runtime/Gemma, and per-role expansion estimates. Missing geometry or Medium/insufficient headroom selects established 4096-token/256-block profile. Expanded startup failure retries only the affected worker at baseline; does not evict or swap other models. Live profile visible in broker health and native logs.
- Estimates use conservative 2-byte element allowance for u8 KV plus separate runtime reserves; not measured native cache consumption. Prefix caching remains disabled pending actual repeat-request tests; OpenVINO retains blocks when enabled. Existing OS hard caps and Memory dedicated cap unchanged; reconfiguration requires restart. Current indexed input packets remain bounded; output requests may expand to 32768 subject to actual per-role window. Native startup and long-context quality unverified.

## Owner self-update pilot — 29 November
The diagnostic archive confirms missing sqlite3 import in review/rollback callbacks (queue was enabled). Fixed callback and pause handling. Added owner-initiated staged interface project, exact source diff approval, retained baseline and rollback for six presentation/documentation files. Live desktop shell and supervision files excluded. No generated code executed during staging or review; compilation is not a security sandbox or runtime certification. User must review executable Python and restart. Manual verification only; no application tests triggered. Actual resident cache configuration in owner's export was 4096 tokens for all four text roles; no expansion claimed.
