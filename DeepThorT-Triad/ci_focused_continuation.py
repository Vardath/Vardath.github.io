"""Contract for deriving a scoped retry from the unchanged full continuation.

Never remove a test or receipt check from the final workflow. A focused retry
conditions complete original steps; exact source/audio prerequisites remain
mandatory where a selected test consumes them. This helper is used for source
parity verification, not for editing workflow files at runtime.
"""
from __future__ import annotations
import re
from ci_focused_scope import NEW_CASES

# Map exact original steps to their independent case. Values include prerequisite
# setup and diagnostic/receipt uploads, so a skipped case never tries to upload a
# non-existent success receipt. Existing common setup remains unconditional.
CASE_STEPS={
 'scene': (6,7,8,9,10), 'packaging': (11,12,13,14), 'desktop': (15,16),
 'mobile_chat': (17,), 'vision': (18,19,57), 'audio': (20,21,22),
 'tool': (23,24,45), 'grid': (25,26,44), 'instrument': (27,28,43),
 'acoustic': (29,30,42), 'quest': (31,32,41), 'series': (33,34,35,36,40),
 'translation': (37,38,39), 'search': (46,47,48), 'forms': (49,),
 'owned_audio': (50,51,52), 'self': (54,55,56), 'planner_scenarios': (58,59,60), 'promotion': (61,62,63), 'gallery': (64,65,66),
}
# These identities detect ordering changes before reassigning an original step.
CASE_MARKERS={
 'scene': 'Verify contrasting scene drafts', 'packaging':'Verify native planner packages existing Windows programs',
 'desktop':'Install and exercise original desktop document', 'mobile_chat':'Verify mobile chat on the same exact original setup',
 'vision':'Verify actual installed offline multi-image', 'audio':'Verify installed native creative instrument',
 'tool':'Verify installed native unfamiliar tool learning', 'grid':'Verify installed native planner creates playable Godot grid',
 'instrument':'Verify installed native instrument design', 'acoustic':'Verify installed native acoustic bank',
 'quest':'Verify installed native canon quest', 'series':'Verify installed native writer drafts',
 'translation':'Verify installed native model selects and uses two local translation', 'search':'Verify native Planner selects real installed embedded public search',
 'forms':'Verify installed form safety', 'owned_audio':'Verify native Planner operates the owned audio service',
 'self':'Verify installed native self-investigation',
 'planner_scenarios':'Verify native Planner uses original Bayesian',
 'promotion':'Verify native Planner drafts a reviewed book promotion',
 'gallery':'Verify native Planner builds and revises an assistant library',
}

DESKTOP_PREREQ='''      - name: Install original desktop prerequisites without repeating unrelated artifact tests
        id: focused_desktop_prereq
        if: ${{ always() && !cancelled() && steps.focused_03.outcome == 'success' && steps.focused_04.outcome == 'success' && needs.build-focused-installer.outputs.desktop_deps_only == 'true' }}
        timeout-minutes: 35
        run: |
          $ErrorActionPreference = 'Stop'
          $env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'
          $env:PYTHONIOENCODING = 'utf-8'
          $python = Join-Path $env:COBBLE_NATIVE_INSTALL 'runtime\\desktop-python\\python.exe'
          $fixture = Join-Path $env:COBBLE_NATIVE_INSTALL 'ci_native_desktop_capabilities.py'
          $out = Join-Path $env:RUNNER_TEMP 'cobble-original-setup-files'
          $build = Join-Path $out 'Build-receipt.json'
          $proof = Join-Path $out 'Native-desktop-prerequisites-only.json'
          & $python -E $fixture $build $proof --dependencies-only
          if ($LASTEXITCODE -ne 0) { throw 'Installed desktop prerequisite verification failed' }
          $p = Get-Content -LiteralPath $proof -Raw | ConvertFrom-Json
          $b = Get-Content -LiteralPath $build -Raw | ConvertFrom-Json
          $installedHash = (Get-FileHash -LiteralPath (Join-Path $env:COBBLE_NATIVE_INSTALL 'install_desktop_dependencies.py') -Algorithm SHA256).Hash.ToLowerInvariant()
          if ($p.platform -ne 'win32' -or $p.scope -ne 'installed-desktop-dependencies-only' -or
              $p.source_commit -ne $env:GITHUB_SHA -or $p.source_tree -ne $b.source_tree -or $p.setup_sha256 -ne $b.setup_sha256 -or
              $p.installer_source_sha256 -ne $installedHash -or $p.regression_tests -ne 0 -or
              $p.artifact_verification_performed -ne $false -or $p.whole_release_verified -ne $false) {
            throw 'Desktop prerequisite receipt does not match exact setup'
          }
      - uses: actions/upload-artifact@v4
        id: focused_desktop_prereq_receipt
        if: ${{ always() && !cancelled() && steps.focused_desktop_prereq.outcome == 'success' && needs.build-focused-installer.outputs.desktop_deps_only == 'true' }}
        with:
          name: Cobble-original-desktop-prerequisites-only-evidence
          path: ${{ runner.temp }}/cobble-original-setup-files/Native-desktop-prerequisites-only.json
          if-no-files-found: error
'''
GODOT_PREREQ='''      - name: Verify pinned Godot archive without repeating the grid game
        id: focused_godot_prereq
        if: ${{ always() && !cancelled() && steps.focused_03.outcome == 'success' && steps.focused_04.outcome == 'success' && needs.build-focused-installer.outputs.godot_only == 'true' }}
        timeout-minutes: 10
        run: |
          $ErrorActionPreference = 'Stop'
          $archive = Join-Path $env:RUNNER_TEMP 'Godot_v4.8-stable_win64.exe.zip'
          Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/godotengine/godot-builds/releases/download/4.8-stable/Godot_v4.8-stable_win64.exe.zip' -OutFile $archive
          $hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
          if ($hash -ne 'a7e86c1dcbf8a1846f5f26c3d35a2bdd222459b5fc74c52f13f4422941e38001') { throw 'Official Godot archive hash mismatch' }
'''

TEXT_PROVISION_ORIGINAL="      - name: Provision exact continuation roles under the existing resource caps\n        run: |\n          $ErrorActionPreference = 'Stop'\n          $env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'\n          $env:PYTHONIOENCODING = 'utf-8'\n          $python = Join-Path $env:COBBLE_NATIVE_INSTALL 'runtime\\desktop-python\\python.exe'\n          $fixture = Join-Path $env:COBBLE_NATIVE_INSTALL 'ci_secondary_provision.py'\n          $out = Join-Path $env:RUNNER_TEMP 'cobble-original-setup-files'\n          $build = Join-Path $out 'Build-receipt.json'\n          $proof = Join-Path $out 'Native-continuation-prerequisites.json'\n          & $python -E $fixture $build $proof\n          if ($LASTEXITCODE -ne 0) { throw 'Continuation model prerequisite verification failed' }\n          $p = Get-Content -LiteralPath $proof -Raw | ConvertFrom-Json\n          $b = Get-Content -LiteralPath $build -Raw | ConvertFrom-Json\n          if ($p.platform -ne 'win32' -or $p.scope -ne 'same-installer-independent-continuation-prerequisites' -or\n              $p.source_commit -ne $env:GITHUB_SHA -or $p.source_tree -ne $b.source_tree -or $p.setup_sha256 -ne $b.setup_sha256 -or\n              -not $p.original_libraries_verified -or $p.runtime -ne '2026.4.1.0' -or\n              @($p.roles.PSObject.Properties).Count -ne 3 -or\n              $p.roles.janus.revision -ne '2fa313c463ddcaac532d0ddfc6daa76b08991573' -or\n              $p.roles.implementation.revision -ne '25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4' -or\n              $p.roles.sentinel.revision -ne '0e0f06a3823a72ab3755ecf9715050b5125cf5a4' -or\n              -not $p.roles.janus.smoke_verified -or -not $p.roles.implementation.smoke_verified -or\n              -not $p.roles.sentinel.smoke_verified -or $p.whole_release_verified -ne $false) {\n            throw 'Continuation exact role prerequisite receipt mismatch'\n          }\n"
TEXT_PROVISION_FOCUSED="      - name: Provision exact continuation roles under the existing resource caps\n        run: |\n          $ErrorActionPreference = 'Stop'\n          $env:HF_HUB_DISABLE_IMPLICIT_TOKEN = '1'\n          $env:PYTHONIOENCODING = 'utf-8'\n          $python = Join-Path $env:COBBLE_NATIVE_INSTALL 'runtime\\desktop-python\\python.exe'\n          $fixture = Join-Path $env:COBBLE_NATIVE_INSTALL 'ci_secondary_provision.py'\n          $out = Join-Path $env:RUNNER_TEMP 'cobble-original-setup-files'\n          $build = Join-Path $out 'Build-receipt.json'\n          $proof = Join-Path $out 'Native-continuation-prerequisites.json'\n          $provision = '${{ needs.build-focused-installer.outputs.continuation_provision }}'\n          if ($provision -eq 'planner-only') { & $python -E $fixture $build $proof --planner-only }\n          elseif ($provision -eq 'writer-planner') { & $python -E $fixture $build $proof --writer-planner-only }\n          elseif ($provision -eq 'all') { & $python -E $fixture $build $proof }\n          else { throw 'Unknown exact continuation provision scope' }\n          if ($LASTEXITCODE -ne 0) { throw 'Continuation model prerequisite verification failed' }\n          $p = Get-Content -LiteralPath $proof -Raw | ConvertFrom-Json\n          $b = Get-Content -LiteralPath $build -Raw | ConvertFrom-Json\n          if ($p.platform -ne 'win32' -or\n              $p.source_commit -ne $env:GITHUB_SHA -or $p.source_tree -ne $b.source_tree -or $p.setup_sha256 -ne $b.setup_sha256 -or\n              -not $p.original_libraries_verified -or $p.runtime -ne '2026.4.1.0' -or\n              $p.roles.janus.revision -ne '2fa313c463ddcaac532d0ddfc6daa76b08991573' -or\n              -not $p.roles.janus.smoke_verified -or $p.whole_release_verified -ne $false) {\n            throw 'Continuation exact prerequisite receipt mismatch'\n          }\n          if ($provision -eq 'planner-only') {\n            if ($p.scope -ne 'same-installer-planner-only-prerequisites' -or @($p.roles.PSObject.Properties).Count -ne 1) {\n              throw 'Planner-only scope must provision exactly the pinned Planner'\n            }\n          } elseif ($provision -eq 'writer-planner') {\n            if ($p.scope -ne 'same-installer-writer-planner-prerequisites' -or @($p.roles.PSObject.Properties).Count -ne 2 -or\n                $p.roles.implementation.revision -ne '25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4' -or -not $p.roles.implementation.smoke_verified) {\n              throw 'Writer/Planner scope must provision exactly the two pinned roles'\n            }\n          } elseif ($p.scope -ne 'same-installer-independent-continuation-prerequisites' -or\n              @($p.roles.PSObject.Properties).Count -ne 3 -or\n              $p.roles.implementation.revision -ne '25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4' -or\n              $p.roles.sentinel.revision -ne '0e0f06a3823a72ab3755ecf9715050b5125cf5a4' -or\n              -not $p.roles.implementation.smoke_verified -or -not $p.roles.sentinel.smoke_verified) {\n            throw 'Continuation exact role prerequisite receipt mismatch'\n          }\n"

def cache_steps(prefix, *, planner_only_allowed=False):
    """Insert optional public downloads, not acceptance proof or runtime state."""
    condition = "needs.build-focused-installer.outputs.continuation_provision != 'planner-only'" if planner_only_allowed else "true"
    restore = f"""      - name: Restore pinned public implementation model candidate
        id: {prefix}_cache_restore
        if: ${{{{ {condition} }}}}
        uses: actions/cache/restore@v4
        with:
          path: ${{{{ runner.temp }}}}/cobble-public-qwen-coder-v1
          key: cobble-public-qwen-coder-v1-25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4
"""
    save = f"""      - name: Check current-run verified public model cache eligibility
        id: {prefix}_cache_ready
        if: ${{{{ always() && !cancelled() && steps.{prefix}_cache_restore.outputs.cache-hit != 'true' && {condition} }}}}
        run: |
          $marker = Join-Path $env:RUNNER_TEMP 'cobble-public-qwen-coder-v1.ready'
          if (Test-Path -LiteralPath $marker -PathType Leaf) {{
            "ready=true" >> $env:GITHUB_OUTPUT
          }}
      - name: Save only verified immutable public model download
        id: {prefix}_cache_save
        if: ${{{{ always() && !cancelled() && steps.{prefix}_cache_ready.outputs.ready == 'true' }}}}
        uses: actions/cache/save@v4
        with:
          path: ${{{{ runner.temp }}}}/cobble-public-qwen-coder-v1
          key: cobble-public-qwen-coder-v1-25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4
"""
    return restore,save


def expected_continuation(original):
    """Add only precise scope conditions and explicit prerequisite steps."""
    final_restore,_=cache_steps('final')
    if original.count(final_restore)!=1:
        raise ValueError('Exact final public model restore changed')
    original=original.replace(final_restore,'',1)
    if original.count(TEXT_PROVISION_ORIGINAL)!=1:
        raise ValueError('Exact continuation prerequisite inventory changed')
    original=original.replace(TEXT_PROVISION_ORIGINAL,TEXT_PROVISION_FOCUSED,1)
    header,*steps=re.split(r'(?=^      - (?:name:|uses:))',original,flags=re.M)
    if len(steps)!=66 or set(CASE_STEPS)!=set(NEW_CASES):
        raise ValueError('Full continuation inventory changed: review scope mapping')
    mapping={i:case for case,indices in CASE_STEPS.items() for i in indices}
    if len(mapping)!=60 or set(mapping)!=(set(range(1,67))-{1,2,3,4,5,53}):
        raise ValueError('Continuation scope mapping incomplete or duplicate')
    for case,marker in CASE_MARKERS.items():
        if not any(marker in steps[i-1].splitlines()[0] for i in CASE_STEPS[case]):
            raise ValueError('Original continuation order changed for '+case)
    header=header.replace('needs: clean-setup-and-boot','needs: build-focused-installer',1)
    header=header.replace('    runs-on: windows-2022\n',"    if: ${{ needs.build-focused-installer.outputs.new_capabilities == 'true' }}\n    runs-on: windows-2022\n",1)
    result=[header]
    normals={case:[i for i in indexes if '\n        if: failure()\n' not in steps[i-1]]
             for case,indexes in CASE_STEPS.items()}
    def success(i):
        return f"steps.focused_{i:02}.outcome == 'success'"
    common=' && '.join(success(i) for i in (1,2,3,4,5))
    def selected(case):
        return "contains(fromJSON(needs.build-focused-installer.outputs.new_cases), '"+case+"')"
    for i,block in enumerate(steps,1):
        # Original run bodies and receipts are unchanged. Do not allow a
        # failed unrelated test to skip every later independent focus case.
        # GitHub still marks any failing step/job red (no continue-on-error).
        first,sep,tail=block.partition('\n')
        block=first+sep+f'        id: focused_{i:02}\n'+tail
        case=mapping.get(i)
        if case:
            predicate=selected(case)
            if '\n        if: failure()\n' in block:
                own_failure=' || '.join(f"steps.focused_{k:02}.outcome == 'failure'" for k in normals[case])
                block=block.replace('\n        if: failure()\n','\n        if: '+chr(36)+'{{ failure() && '+predicate+' && ('+own_failure+') }}\n',1)
            else:
                gates=['always()','!cancelled()',common,predicate]
                # The reviewed desktop dependency install or already selected
                # desktop test must have succeeded before desktop consumers.
                # Scene/packaging do not require it.
                if case not in ('scene','packaging','desktop','planner_scenarios','promotion'):
                    gates.append("("+success(15)+" || steps.focused_desktop_prereq.outcome == 'success')")
                # These tests consume actual preceding exact-install artifacts.
                if case in ('instrument','acoustic'):gates.extend([success(20),success(21)])
                if case in ('instrument','acoustic','quest'):
                    gates.append("("+success(25)+" || steps.focused_godot_prereq.outcome == 'success')")
                # In-case sequencing is strict, including artifact uploads.
                gates.extend(success(k) for k in normals[case] if k<i)
                first,sep,tail=block.partition('\n')
                block=first+sep+'        if: '+chr(36)+'{{ '+' && '.join(gates)+' }}\n'+tail
        if i==25:result.append(GODOT_PREREQ)
        restore,save=cache_steps('focused',planner_only_allowed=True)
        if i==4:
            result.append(restore)
            block=block.replace('        run: |\n',"        env:\n          COBBLE_CI_MODEL_CACHE: '1'\n        run: |\n",1)
        result.append(block)
        if i==4:result.append(save)
        if i==16:result.append(DESKTOP_PREREQ)
    return ''.join(result)


def scope_broker_steps(original):
    """Preserve the memory and audiovisual original steps as separate retries."""
    header,*steps=re.split(r'(?=^      - (?:name:|uses:))',original,flags=re.M)
    if (len(steps)!=17 or 'Verify both recall scopes' not in steps[5].splitlines()[0]
            or 'Verify actual native storyboard' not in steps[9].splitlines()[0]
            or 'Render actual model-generated video' not in steps[15].splitlines()[0]):
        raise ValueError('Focused broker inventory changed; review scope before retry')
    result=[header]
    normal={'memory':(6,7,8),'video':(10,12,13,14,15,16,17)}
    def success(i):return f"steps.broker_{i:02}.outcome == 'success'"
    for i,block in enumerate(steps,1):
        first,sep,tail=block.partition('\n')
        block=first+sep+f'        id: broker_{i:02}\n'+tail
        if i>5:
            case='memory' if i<=9 else 'video'
            predicate="contains(fromJSON(needs.build-focused-installer.outputs.broker_cases), '"+case+"')"
            if '\n        if: failure()\n' in block:
                own_failure=' || '.join(f"steps.broker_{k:02}.outcome == 'failure'" for k in normal[case])
                block=block.replace('\n        if: failure()\n','\n        if: '+chr(36)+'{{ failure() && '+predicate+' && ('+own_failure+') }}\n',1)
            else:
                gates=['always()','!cancelled()',*(success(k) for k in range(1,6)),predicate]
                gates.extend(success(k) for k in normal[case] if k<i)
                first,sep,tail=block.partition('\n')
                block=first+sep+'        if: '+chr(36)+'{{ '+' && '.join(gates)+' }}\n'+tail
        restore,save=cache_steps('broker')
        if i==4:
            result.append(restore)
            block=block.replace('        run: |\n',"        env:\n          COBBLE_CI_MODEL_CACHE: '1'\n        run: |\n",1)
        result.append(block)
        if i==4:result.append(save)
    return ''.join(result)
