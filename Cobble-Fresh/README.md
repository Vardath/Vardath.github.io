# Cobble fresh Windows candidate

This is a separate, clean candidate. The old Cobble source and the default branch are unchanged.
It does not import the old runtime, its data, or its retired role orchestration.

The local receptionist uses plain Qwen3-4B. Technical work uses Qwen2.5-Coder-7B, and the
image-inspection path uses Gemma 4 E2B. Model revisions are pinned in cobble/model_profiles.py.
The active and long-term recall stores are scoped to the current project. Their optional shared
Qwen2.5-1.5B checkpoint can suggest a retrieval order without inventing, hiding, or modifying saved notes.
Model weights, logs, private commissioning inputs,
credentials, and machine-specific paths are not checked into this branch.

This is source for the fresh installer candidate, not evidence of a verified Windows
install or of full commissioning acceptance.

## Build a local project bundle

In a project folder, a short JSON work plan can coordinate supported local workers. For example,
save this manifest to `launch.json` alongside a checked integer formula `capacity.json`
and a data table `usage.csv`:

```json
{
  "bundle": "submission.zip",
  "tasks": [
    {"id": "calculator", "kind": "formula", "input": "capacity.json", "after": []},
    {"id": "report", "kind": "report", "input": "usage.csv", "after": ["calculator"]}
  ]
}
```

Say **“Build a local project bundle from launch.json.”** Cobble checks the dependency graph,
queues independent workers as they become ready, and publishes a new local ZIP only after all
declared worker outputs have been verified and reopened. A `video` task uses a local narration
storyboard JSON. The worker verifies artifact bytes, not the suitability of a report or video
for every possible purpose. A failed dependency blocks downstream tasks. This is a scoped
project runner, not an arbitrary code executor or a guarantee of resume for every worker.

On fresh Windows installs, the launcher chooses its own clean workspace and built-in compiler
unless the owner has explicitly chosen different paths. Under **Project Settings**, choose
**Install local video tools** if you want the optional pinned FFmpeg tools. The download writes
only to the app's local data and does not upload project files.

## Name a different project in chat

An established local project folder can be named at the end of a request without switching the default
workspace. For example, say `Build a local web report from sales.csv in D:\Quarterly Reports` or
`Check the progress in folder "D:\Quarterly Reports"`. Cobble keeps each folder's work and conversation
records separate, and the filename is resolved inside the named project. An omitted folder keeps the
current project. A missing folder, drive root, or network path does not start a job.
