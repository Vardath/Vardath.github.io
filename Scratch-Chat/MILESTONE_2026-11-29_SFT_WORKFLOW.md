# Assistant-only pilot — 2026-11-29

Workflow commit `951a5e508ab04b1cbe452ebf3670b5a51cf2bffa` connects the existing assistant-only trainer and span serializer to audited original CC0 splits. Pilot: 220 steps, width 96, 3 layers, 4 heads, context 512, random initialization. The legacy dialogue baseline is retained for comparison; independent probes now target the SFT checkpoint. Artifacts include labels and training report. No result claimed until CI finishes.

Prior run 46215639910 completed its job, but recorded conversational acceptance was 0/4. This change does not expand the corpus or establish real DeepThorT consumer integration. External Dolly/OpenAssistant admission remains blocked pending provenance and licensing review. Free GPU access remains unverified. The four public probes are development diagnostics, not private acceptance tests. Next: inspect SFT results and termination behavior, expand approved corpus, and test actual consumer tool round trips.
