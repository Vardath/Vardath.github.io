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

To change which queued bundle runs next, say **Hold new project bundles**, then
**Move job #5 to the front** and **Release project bundles**. The same controls are in
**Work Queue**: hold, select a queued bundle, choose **Move bundle first**, and release.
Cobble records the position across restarts. This applies only to queued bundles in the
selected project and conversation. It doesn't interrupt already-running jobs or change
the order of projects.

On fresh Windows installs, the launcher chooses its own clean workspace and built-in compiler
unless the owner has explicitly chosen different paths. Under **Project Settings**, choose
**Install local video tools** if you want the optional pinned FFmpeg tools. The download writes
only to the app's local data and does not upload project files.

## Build trusted C or C++ source offline

Point Cobble at a local project containing a conventional top-level **main.c** or
**main.cpp** and say **Build this project as meter.exe.** If the folder contains more
than one language, name the language, for example **Build this C++ project as meter.exe.**
The Windows build uses the installed Zig compiler. It compiles top-level source files and
local headers (including a flat `include` folder), without running a Makefile, installing
dependencies, overwriting an existing program or launching compiled project code.
The result is checked for the executable format and remains pending runtime verification.
Complex project-specific build systems are not inferred by this route. To run one checked
test with no arguments, explicitly ask **Verify native job #1 returns "42".** Only use this
with code you trust. Cobble runs a separate byte-verified copy in a temporary folder, not a
security sandbox, and checks exact output, empty errors and a successful exit. A mismatch
or changed binary does not mark the job complete.

## Build a fresh installer for an authored Windows app

For a Cobble-authored records app or matching game, add **And make an installer**
to the build request. For example: **Build a Windows records app called
"Workshop Stock" with text Item, integer Quantity (0 to 999), and choice Shelf
(Main|Overflow). And make an installer.** You can name an existing empty
project folder or say **in a new project folder "D:\Projects\Workshop"**.
For a new folder, only its last directory may be missing. Cobble checks the
request and tools first, and does not reopen or overwrite an existing project.

Cobble verifies the authored app, creates a user-level setup executable with
the local NSIS compiler, and tests a clean installation and the installed app.
It blocks nonempty install folders and leaves existing files untouched. Ask
**Where is my installer?** to find the verified setup for the current project.
This route does not package arbitrary source or upgrade an existing app.

## Start independent deliverables from one brief

In a multi-section build request, end the first line with **Run the marked independent
deliverables now.** Each section to start must contain only one **Deliverable:** line.
Name existing project files and a distinct new ZIP for each section. For example:

> Deliverable: Build an integer calculator from capacity.json and package as calculator.zip.

The same brief can name a separate CSV report in another section. Cobble checks every
marked section and rejects conflicting output paths before dispatch. It links each job and
artifact to the exact source section. Fenced examples and acceptance scenarios don't start
work. Any unmarked requirement or scenario still needs to be completed and verified; a
finished ZIP does not make the whole brief complete. Stop the brief job to cancel its
unfinished linked jobs without deleting saved outputs.

## Name a different project in chat

An established local project folder can be named at the end of a request without switching the default
workspace. For example, say `Build a local web report from sales.csv in D:\Quarterly Reports` or
`Check the progress in folder "D:\Quarterly Reports"`. Cobble keeps each folder's work and conversation
records separate, and the filename is resolved inside the named project. An omitted folder keeps the
current project. A missing folder, drive root, or network path does not start a job.

### Automatic gaming mode

On Windows, choose **Gaming → Add a game for automatic gaming mode…** and select
the game's actual executable. Cobble lowers its aggregate CPU cap to 12% while
that program's window is open, including when minimized. It restores the normal
40% cap after the last selected game window closes. Cobble does not stop the game
or its own jobs. Games without an accessible desktop window may require the
manual **Limit Cobble to 12% CPU** option. Nothing is sent off the computer.

### Optional Gmail subject-line access

On Windows, Project Settings can connect Gmail for unread inbox subjects. Choose a
[Google Desktop OAuth client JSON](https://developers.google.com/identity/protocols/oauth2/native-app)
from a project that has enabled the Gmail API and configured the consent screen.
Authorize in your browser. For an app in Google testing mode, the account must be
an allowed test user. Cobble requests the restricted
[Gmail metadata scope](https://developers.google.com/workspace/gmail/api/auth/scopes),
which may require Google review before external distribution.

Ask **Show unread Gmail subjects** to display up to five subject lines in this
project's local chat. This feature does not fetch bodies or attachments, send
mail, or change read status. The protected local sign-in can be removed in
Project Settings. Provider grants can separately be revoked in the Google
Account. The bundled verification uses a synthetic Google response and is not
a live-account authorization or Google verification.

### Test a trusted release in a separate folder

The packaged command can inspect a local portable release without executing it, then stage and smoke-test an explicitly approved version in a separate directory. It does not update a regular Cobble installation or its settings. A matching SHA-256 checks identity, not publisher trust; use only a bundle from a publisher you trust and obtain the digest independently. A trial uses fresh state, not a security sandbox. It must not be used for untrusted Python code.

To prepare a trial from a trusted local checkout, run the following from a
packaged Windows installation. This checks syntax and records which runtime
files changed, without running the candidate or touching the active install.

```powershell
.\python\python.exe -I .\Cobble.pyz --release-trial prepare-source --source C:\TrustedCheckout\Cobble-Fresh --output C:\Releases\Cobble-portable.zip --version 2.1.2
```

Use the emitted archive hash for that local build, or obtain the exact
publisher SHA-256 independently for a downloaded bundle. Set `$digest`
to that value in PowerShell and review before approving:

```powershell
.\python\python.exe -I .\Cobble.pyz --release-trial review C:\Releases\Cobble-portable.zip --sha256 $digest
.\python\python.exe -I .\Cobble.pyz --release-trial install C:\Releases\Cobble-portable.zip --sha256 $digest --approve-sha256 $digest --trial-folder C:\CobbleTrial
.\python\python.exe -I .\Cobble.pyz --release-trial open --trial-folder C:\CobbleTrial
.\python\python.exe -I .\Cobble.pyz --release-trial rollback --trial-folder C:\CobbleTrial --approve-rollback
```

Installation verifies a status reply from a separate SQLite file before changing the trial's active version. Open rechecks the active version and uses only the trial's data. Rollback rechecks the previous version and preserves the trial's `user-data` directory. This command does not replace the regular Windows installer.

For one controlled self-repair, ask the packaged app **Prepare a separate trial to fix
Cobble's dark lattice contrast as contrast.zip at version 0.2.0.** Cobble measures the current
dark palette and, if it fails the check, prepares a separate portable candidate with only the
startup and restored dark lattice colors changed. The source archive and regular installation
are not changed. The trial command can then review, approve, open, and roll back that candidate
separately. This is a bounded repair, not authorization to generate or run arbitrary source changes.
