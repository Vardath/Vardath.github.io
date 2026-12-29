"""Read-only inventory of the original-engine Windows final run.

This is a prerequisite audit, not a release certificate. It checks the actual
GitHub run/job/artifact metadata before separately auditing receipt contents,
matching installer bytes and checking physical Windows/Android acceptance.
It never launches a workflow or executes generated artefacts.
"""
from __future__ import annotations

import re

WORKFLOW = '.github/workflows/cobble-original-setup.yml'
REQUIRED = {
    'clean-setup-and-boot': (
        'Build installer from the exact checked-out original engine',
        'Exercise empty-folder install and the exact installed native application',
        'Verify the built-in browser through the same fresh installed app',
        'Verify native model tool choice against the installed original library suite',
        'Verify native planning model uses the installed original constraint solver',
        'Verify native coding model uses the installed structural source library',
        'Verify independent review model uses the installed concrete-syntax verifier',
        'Verify each memory role uses only its scoped records',
        'Verify both recall scopes through the installed single capped worker',
        'Verify independent shared-memory repeats in both orders',
        'Verify installed Windows composer reaches capped Gemma and displays exact MIDI',
        'Verify two synthetic translations through the installed Windows chat',
        'Verify the website phonetics benchmark from installed Windows chat',
        'Verify installed native team composes exact model-designed MIDI',
        'Verify actual native storyboard and measured speech timing revision',
        'Synthesize actual speech from the exact accepted native storyboard',
        'Render actual model-generated video using the pinned native image engine',
    ),
    'continue-installed-capability-tests': (
        'Verify contrasting scene drafts with the installed capped model',
        'Independently audit the actual scene drafts against game timeline canon',
        'Verify native planner packages existing Windows programs without running them',
        'Install and exercise original desktop document and project dependencies',
        'Verify mobile chat on the same exact original setup',
        'Verify actual installed offline multi-image and document analysis',
        'Verify installed native creative instrument, acoustic and promotion tools',
        'Verify installed native unfamiliar tool learning and approved execution',
        'Verify installed native planner creates playable Godot grid',
        'Verify installed native instrument design with real Godot animation and audio',
        'Verify installed native acoustic bank in real Godot runtime',
        'Verify installed native canon quest across two eras with real Godot save and reload',
        'Verify installed native writer drafts and reopens two canon-bound chapters',
        'Validate actual installed EPUB export with pinned external EPUBCheck',
        'Verify installed native model selects and uses two local translation specialists',
        'Verify native Planner selects real installed embedded public search fixture',
        'Verify installed form safety and real Edge loopback behavior',
        'Verify native Planner operates the owned audio service in real Edge',
        'Verify installed native self-investigation and inert regression',
        'Verify native Planner uses original Bayesian, simulation and optimization libraries',
        'Verify native Planner drafts a reviewed book promotion and isolated publisher receipt',
        'Verify native Planner builds and revises an assistant library with animated gallery',
    ),
    'native-browser-player-authoring': (
        'Author, independently review and exercise real generated browser and player apps',
    ),
    'installed-recurring-scheduler': (
        'Exercise exact installed recurring chat scheduler',
    ),
    'actual-installed-codec-exports': (
        'Verify actual installed media format and synthetic lyric contracts without model provisioning',
    ),
}
for seconds in (180,480,1200):
    REQUIRED[f'exact-duration-local-song ({seconds})'] = (
        'Compose and independently review actual exact-duration instrumental music',
    )

ARTIFACTS = frozenset({
    'Cobble-original-setup-boot-evidence',
    'Cobble-original-test-only-exact-setup-handoff',
    'Cobble-native-video-plan-evidence',
    'Cobble-native-video-narration-evidence',
    'Cobble-native-generated-video-evidence',
    'Cobble-original-installed-native-team-midi-evidence',
    'Cobble-original-continuation-prerequisites-evidence',
    'Cobble-original-native-scene-author-evidence',
    'Cobble-original-native-scene-evidence',
    'Cobble-native-windows-packaging-evidence',
    'Cobble-original-installed-desktop-capability-evidence',
    'Cobble-original-installed-native-attachment-vision-evidence',
    'Cobble-original-installed-native-audio-tools-evidence',
    'Cobble-original-installed-unfamiliar-tool-evidence',
    'Cobble-original-installed-native-grid-game-evidence',
    'Cobble-original-installed-native-instrument-stage-evidence',
    'Cobble-original-installed-native-acoustic-bank-evidence',
    'Cobble-original-installed-native-canon-quest-evidence',
    'Cobble-original-installed-native-canon-series-evidence',
    'Cobble-original-installed-book-specialist-evidence',
    'Cobble-original-installed-native-webview-search-evidence',
    'Cobble-original-installed-owned-audio-browser-evidence',
    'Cobble-original-installed-native-self-regression-evidence',
    'Cobble-original-native-planner-scenarios-evidence',
    'Cobble-original-native-promotion-evidence',
    'Cobble-original-native-assistant-gallery-evidence',
    'Cobble-native-browser-player-authoring-evidence',
    'Cobble-native-installed-codec-exports-evidence',
    'Cobble-original-installed-scheduler-evidence',
    'Cobble-native-exact-song-180-evidence',
    'Cobble-native-exact-song-480-evidence',
    'Cobble-native-exact-song-1200-evidence',
})

def audit(run, jobs, artifacts, expected_commit):
    if not isinstance(expected_commit, str) or not re.fullmatch('[0-9a-f]{40}',expected_commit):
        raise ValueError('Expected exact commit')
    issues = []
    run_id = run.get('id')
    if type(run_id) is not int or run_id <= 0:
        raise ValueError('Expected exact run ID')
    if run.get('path') != WORKFLOW or run.get('head_sha') != expected_commit:
        issues.append('wrong workflow or source commit')
    if (run.get('status'),run.get('conclusion')) != ('completed','success'):
        issues.append('full run has not succeeded')
    for name, required_steps in REQUIRED.items():
        matching=[j for j in jobs if j.get('name')==name]
        if len(matching)!=1:
            issues.append(f'{name}: missing or duplicate job')
            continue
        job=matching[0]
        if job.get('run_id') != run_id or job.get('head_sha',expected_commit) != expected_commit:
            issues.append(f'{name}: wrong run or source')
        if (job.get('status'),job.get('conclusion')) != ('completed','success'):
            issues.append(f'{name}: not successful')
        for step in required_steps:
            found=[s for s in job.get('steps') or [] if s.get('name')==step]
            if len(found)!=1 or (found[0].get('status'),found[0].get('conclusion'))!=('completed','success'):
                issues.append(f'{name}: required step not successful: {step}')
    # Unknown jobs cannot be ignored if they are not successful.
    for job in jobs:
        if (job.get('status'),job.get('conclusion')) != ('completed','success'):
            issues.append(f'unsuccessful supplied job: {job.get("name")}')
    for name in sorted(ARTIFACTS):
        found=[a for a in artifacts if a.get('name')==name]
        if len(found)!=1 or found[0].get('expired') is not False or not isinstance(found[0].get('size_in_bytes'),int) or found[0]['size_in_bytes']<=0:
            issues.append(f'{name}: absent, expired, empty or duplicate artifact')
        elif (found[0].get('workflow_run',{}).get('id') != run_id or
              found[0].get('workflow_run',{}).get('head_sha') != expected_commit):
            issues.append(f'{name}: no matching run and source identity')
    return {'run_id':run_id,'source_commit':expected_commit,'metadata_inventory_passed':not issues,
            'problems':issues,'receipt_contents_verified':False,'whole_release_verified':False}
