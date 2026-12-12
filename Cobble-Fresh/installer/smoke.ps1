param(
 [Parameter(Mandatory=$true)][string]$Payload,
 [Parameter(Mandatory=$true)][string]$Model,
 [Parameter(Mandatory=$true)][string]$Receipt
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$root = (Resolve-Path -LiteralPath $Payload).Path
$py = Join-Path $root 'python\python.exe'
$app = Join-Path $root 'Cobble.pyz'
$modelDir = (Resolve-Path -LiteralPath $Model).Path
if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 is required.' }
if (-not (Test-Path -LiteralPath $py -PathType Leaf) -or -not (Test-Path -LiteralPath $app -PathType Leaf)) { throw 'The fresh Cobble payload is incomplete.' }
if (Test-Path -LiteralPath $Receipt) { throw 'Use a new receipt path.' }
$probe = Join-Path ([IO.Path]::GetTempPath()) ('cobble-fresh-test-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $probe | Out-Null
function Invoke-Probe {
 param([string]$Tag,[string[]]$Tail)
 $log = Join-Path $probe ($Tag + '.stderr')
 $text = & $py -I -X faulthandler $app @Tail 2>$log
 $code = $LASTEXITCODE
 if ($code -ne 0) {
     Write-Host ($text | Out-String)
     if (Test-Path $log) { Get-Content -LiteralPath $log | Write-Host }
     throw "$Tag failed with native process exit $code. Logs: $probe"
 }
 return ($text | Out-String | ConvertFrom-Json)
}
$modules = & $py -I -c 'import sys,sqlite3,tkinter,openvino_genai; print(sys.version.split()[0]); print(tkinter.TkVersion)'
if ($LASTEXITCODE -ne 0) { throw "Bundled runtime could not import Tk and OpenVINO. Logs: $probe" }
$limits = Invoke-Probe -Tag 'resource-policy' -Tail @('--check-windows-resource-policy')
if (-not $limits.native_windows_policy_verified -or -not $limits.limits.cpu_hard_cap -or $limits.limits.cpu_percent -ne 40 -or -not $limits.limits.job_commit_cap) { throw 'Native CPU and committed-memory policy were not confirmed.' }
$window = Invoke-Probe -Tag 'gui' -Tail @('--state',(Join-Path $probe 'gui.sqlite'),'--gui-smoke')
if (-not $window.gui_verified -or $window.receipt.platform -ne 'win32') { throw 'The native GUI smoke test did not pass.' }
$prompt = 'In one sentence, tell me what a square with four equal sides and four right angles is called.'
$chat = Invoke-Probe -Tag 'local-chat' -Tail @('--state',(Join-Path $probe 'chat.sqlite'),'--model-dir',$modelDir,'--ask',$prompt)
if ($chat.response -notmatch '\bsquare\b') { throw 'The real local receptionist did not answer the simple chat test.' }
$build = Invoke-Probe -Tag 'build-info' -Tail @('--build-info')
if ($build.app_source_sha256 -notmatch '^[0-9a-f]{64}$' -or
    ($env:GITHUB_SHA -and $build.source_commit -ne $env:GITHUB_SHA)) { throw 'The packaged app identity did not match this build.' }
$report = [ordered]@{build=$build;native_windows_smoke_passed=$true;runtime=$modules;caps=$limits;gui=$window;local_chat=$chat;app_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $app).Hash;probe_path=$probe;whole_commissioning_brief_passed=$false}
$report | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Receipt -Encoding UTF8
