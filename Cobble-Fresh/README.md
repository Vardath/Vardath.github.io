# Cobble fresh Windows candidate

This is a separate, clean candidate. The old Cobble source and the default branch are unchanged.
It does not import the old runtime, its data, or its retired role orchestration.

The local receptionist uses plain Qwen3-4B. Technical work uses Qwen2.5-Coder-7B, and the
image-inspection path uses Gemma 4 E2B. Model revisions are pinned in cobble/model_profiles.py.
The active and long-term recall stores are scoped to the current project; the optional recall-model
profile is not wired in this candidate. Model weights, logs, private commissioning inputs,
credentials, and machine-specific paths are not checked into this branch.

This is source for the fresh installer candidate, not evidence of a verified Windows
install or of full commissioning acceptance.
