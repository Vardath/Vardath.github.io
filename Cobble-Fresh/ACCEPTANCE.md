# Acceptance checkpoints

A successful Windows installer is not the full product. The build lane verifies a clean user-level installation, does not use old program files or old user state, measures the Windows job policy, opens the native GUI, gets a response from the pinned local chat model, and exercises a small executable build. It does not declare the wider commissioning brief passed.

The focused regression lane covers working pieces: honest progress/status routing and scheduling, workspace isolation, local reports, bounded native software generation, document analysis, typed storage and release operations, diagnostics, visual file scoping, and audio/video pipelines. These are distinct from evidence for general software delivery or an autonomous production run.

Still required before calling this a finished release: end-to-end Windows scenario results for the full commissioning scope; real cross-worker execution of general projects; native long-duration workflow and governed tool/account authorizations; historically required controls and compatibility mapped and re-tested; resource-consumption measurements with active models; and product-grade release acceptance. The original private commissioning input, personal files, private traces, and model weights are not kept in this public repo.

## Verified native checkpoints (not whole-release acceptance)

| Check | Observed result |
| --- | --- |
| Clean baseline install and local chat | [Windows run 48893493235](https://github.com/Vardath/Vardath.github.io/actions/runs/48893493235) installed into a clean folder, opened the native window, and got a reply from the pinned local chat model. |
| Real local coding | [Windows run 48897827589](https://github.com/Vardath/Vardath.github.io/actions/runs/48897827589) used the pinned 7B coder and Zig to create a saved Windows program. Two launches returned the checked expected values. |
| Cold native compiler | [Windows run 48898086285](https://github.com/Vardath/Vardath.github.io/actions/runs/48898086285) passed eight checks of a Windows executable built from a separate calculator specification. |
| Mixed project work | [Windows run 48898925017](https://github.com/Vardath/Vardath.github.io/actions/runs/48898925017) ran independent native software and report stages, then reopened and ran the executable from the deliverable ZIP. |
| Local image understanding | [Windows run 48896071250](https://github.com/Vardath/Vardath.github.io/actions/runs/48896071250) installed the baseline and correctly interpreted both sides of a synthetic image through the local Gemma model. |
| Narrated video and schedule | [Windows run 48899264499](https://github.com/Vardath/Vardath.github.io/actions/runs/48899264499) reopened six seconds of synthesized narration and video, checked 144 frames, and separately confirmed one actual reminder delivery across a process restart. |
| Ten-hour narrated native render | [Exact fresh Windows run 48990738054](https://github.com/Vardath/Vardath.github.io/actions/runs/48990738054) independently reopened the full 36,000-second video with 864,000 frames, a complete audio stream and 19,015.260 seconds of measured audible narration. This synthetic fixture tested rendering mechanics, not creative quality. |
| Gaming resource policy | [Windows run 48898512303](https://github.com/Vardath/Vardath.github.io/actions/runs/48898512303) changed the native job CPU cap from 40% to 12% and back, without changing its memory cap. No actual game was part of that check. |
| Portable rollback | [Windows run 48899264433](https://github.com/Vardath/Vardath.github.io/actions/runs/48899264433) reopened the staged app, rejected a designated failed version, switched versions, and rolled back without changing the test database. This was not the installed app’s updater. |

These runs cover their named fixtures and platform only. In particular, they do not verify
the owner's accounts, every historical tool, or an arbitrary requested
application beyond the tested typed software and project paths. Check the exact installer receipt
separately; do not combine native test results from different packages into a finished release.
