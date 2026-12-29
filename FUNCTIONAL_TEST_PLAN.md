# Cobble functionality acceptance

Run the installed **Run latest test** while Cobble is idle and the AI is ready. Do not install a missing component just to make a test green: report it as blocked until deliberately provisioned. Project work is not stopped. A check marked inconclusive, blocked or cancelled is not a pass.

## Inventory and evidence

Run `python functional_test_inventory.py > functional-test-inventory.json` in the source checkout. It produces one test-design record for each registered chat action (including independently listed typed tools) and a record for each desktop tab. Candidate suite references identify where to look for evidence. They are **not** proof that every operation executed or even that a suite's scenario uses a native backend. For each result record the exact revision, mode below, positive outcome, and negative/stop scenario. Treat a new or unbound route as a coverage gap, not as a verified capability.

- **Wiring:** command and GUI binding, scope acquisition and request admission. Never count this as execution.
- **Scripted integration:** use a fixture model or transport, then prove exact state transitions, scoped authorization/refusal, cancellation and restart. Never count this as model intelligence or a live service.
- **Native local:** invoke the real model, process or file producer and independently observe the response, process identity, exit status, or reopened artifact contents.
- **Live optional:** an installed compiler, device, engine, browser or independently authorised external test account may be needed. Do not touch the owner's accounts, publish, edit live projects, operate the live desktop, download tools or run unsafe workflows as an acceptance side effect.

## Core scenarios and required oracles

| Area | Exercise | Proof |
|---|---|---|
| Chat and work queue | Natural-language request; type a follow-up while working; correct, cancel, pause, resume or restart | Correct reply route, retained original prompt, durable independent visible status and no stale or duplicate writes |
| Development team | JANUS proposal, Sentinel review, Granite assignment, Memory recall, Receptionist, Gemma | Real scoped model replies and worker IDs; five rejected proposals stop; accepted work has execution evidence rather than an audit-only file |
| Projects and tools | Read/edit/test/build benign disposable projects; include installed language adapters, Git, and game or app tooling | Changed content only in exact project scope, actual test/exit receipt, expected failure when the fixture is deliberately broken |
| Windows delivery | Build a separate app with C#, Python or Go; exercise setup and update independently | Run the resulting EXE and observe known output, plus install/update/rollback and compare preserved state. Use `cobble-windows-build.yml` independently of source CI |
| Files and documents | Create, read, edit and convert DOCX, PDF, XLSX and PPTX; fixtures for import/export and other formats | Reopen with an independent reader and compare text, structure, types and unchanged inputs; visual parity is separate |
| Studio and media | Transcribe/TTS, image/3D/music and audio/video production as available | Decode or inspect actual media and compare structural expectations; a storyboard, plan or model receipt is not a completed render |
| Time/event automation | Schedule, cancel, pause, reopen and run due items; validate event and condition input in fixtures | Exactly-once scoped admission, no pre-due or cancelled work, no real account side effects |
| Integrations | GitHub, Drive, Gmail, account restore, browser, desktop, connectors and provider boundaries | Simulated ok/expired/wrong-account and denied-scope cases in disposable adapters; any separately authorised live check must report its boundary and actual result |
| Memory, resources and safety | Memory workers, relevance handoff, state health, admission, portability and restart | Scoped persisted records, original brief protected, distinct roles, observed limits, safe cancellation and no cross-project leakage |
| Updater and diagnostic export | Apply checksum-bound update and simulate a failed transaction; export diagnostic fixtures | Verified source revision, rollback, data preserved, archive validated, history retained and secrets not included |

The installed suite runs fixed probes, including actual document round trips, scheduler recovery and diagnostics ZIP validation. The release suite and isolated optional scenarios remain necessary. In particular, a live chat-to-compiled-app workflow, every optional media engine, and external read/write behaviour are not certified by the installed report alone.
